"""Case -> compact structured state.

A state carries only what the questions need: the engine's score, its suggested action and reason codes, the size of
the deviation from the farmer's usual, and two context flags. It never contains farmer names, phone numbers, society
names, vehicle numbers or even the pseudonymous IDs (those travel separately as ``DecisionRequest.case_ref`` for audit).
"""

from __future__ import annotations

import hashlib
import hmac
import math
import os
import re
import secrets
from typing import Any, Mapping

from decision_layer.core import DecisionRequest
from decision_layer.questions import CASE_QUESTIONS, TEXT_QUESTIONS

SALT_ENV = "DCS_DECISION_SALT"  # documented name (also used by the API); DECISION_LAYER_SALT is accepted as an alias
SALT_ENV_ALIAS = "DECISION_LAYER_SALT"

_ACTION_ALIASES = {
    "re-test": "re_test",
    "re_test": "re_test",
    "retest": "re_test",
    "send lab sample": "lab_sample",
    "send_lab_sample": "lab_sample",
    "lab sample": "lab_sample",
    "lab_sample": "lab_sample",
    "monitor": "monitor",
}
_SEVERITY_ACTION = {"info": "monitor", "watch": "re_test", "review": "lab_sample"}
_SOCIETY_PRIORITY_ACTION = {"MONITOR": "monitor", "REVIEW": "re_test", "RESAMPLE": "lab_sample"}


def normalise_action(value: Any) -> str | None:
    return _ACTION_ALIASES.get(str(value).strip().lower()) if value is not None else None


class Pseudonymiser:
    """Keyed hash (HMAC-SHA256) of identifiers -> short opaque references.

    Set ``DCS_DECISION_SALT`` (alias ``DECISION_LAYER_SALT``) or pass ``salt`` to a secret that stays on the union's servers so references are
    stable across runs and cannot be reversed by hashing a list of farmer codes. Without one, a random per-process
    salt is used: references are then only comparable within the process (fine for tests and synthetic evaluation).
    """

    def __init__(self, salt: str | bytes | None = None):
        if salt is None:
            salt = os.environ.get(SALT_ENV) or os.environ.get(SALT_ENV_ALIAS) or None
        self.stable = salt is not None
        self._key = salt.encode() if isinstance(salt, str) else (salt or secrets.token_bytes(32))

    def ref(self, kind: str, *parts: Any) -> str:
        msg = "\x1f".join([kind, *map(str, parts)]).encode("utf-8")
        return f"{kind[0].upper()}-{hmac.new(self._key, msg, hashlib.sha256).hexdigest()[:12]}"


# --------------------------------------------------------------------------- state construction
def _num(value: Any, default: float | None = None) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    return default if math.isnan(f) or math.isinf(f) else f


def _pct(value: Any) -> float | None:
    """Fractional deviation (-0.09) -> percent (-9.0), rounded to whole-ish precision a secretary would read."""
    f = _num(value)
    return None if f is None else round(100.0 * f, 1)


def _codes(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    items = value.split(";") if isinstance(value, str) else list(value)
    return sorted({str(c).strip().upper() for c in items if str(c).strip()})


def _bool(value: Any) -> bool:
    return False if value is None or (isinstance(value, float) and math.isnan(value)) else bool(value)


def farmer_state(
    *,
    score: float,
    action: str | None,
    reason_codes: Any = (),
    severity: str | None = None,
    rank: int | None = None,
    deviation: Mapping[str, Any] | None = None,
    cold_start: bool = False,
    society_shift_day: bool = False,
    score_scale: str = "ratio",
) -> dict[str, Any]:
    """State dict for one farmer-level screening alert. ``deviation`` values are fractions vs the farmer's usual."""
    act = normalise_action(action) or _SEVERITY_ACTION.get(str(severity or "").lower(), "re_test")
    dev = {k: _pct(v) for k, v in (deviation or {}).items()}
    return {
        "case_type": "farmer_alert",
        "engine": {
            "score": round(float(score), 3),
            "score_scale": score_scale,
            "action": act,
            "reason_codes": _codes(reason_codes),
            "rank_in_society_day": None if rank is None else int(rank),
        },
        "deviation_pct": {k: v for k, v in dev.items() if v is not None},
        "flags": {"cold_start": bool(cold_start), "society_shift_day": bool(society_shift_day)},
    }


def farmer_alert_request(
    alert: Mapping[str, Any], pseudonymiser: Pseudonymiser, questions=None
) -> DecisionRequest:
    """From one row of ``farmer_screening`` alerts (``ScreeningResult.alerts``) as a dict / pandas Series."""
    state = farmer_state(
        score=float(alert["score"]),
        action=alert.get("action"),
        reason_codes=alert.get("reason_codes"),
        rank=_num(alert.get("rank")),
        deviation={
            "fat": alert.get("fat_vs_usual"),
            "snf": alert.get("snf_vs_usual"),
            "clr": alert.get("clr_vs_usual"),
            "volume": alert.get("volume_vs_usual"),
        },
        cold_start=_bool(alert.get("cold_start")),
        society_shift_day=_bool(alert.get("society_shift_day")),
    )
    ref = pseudonymiser.ref("farmer", alert.get("society_id", ""), alert.get("farmer_id", ""), str(alert.get("date", "")))
    return DecisionRequest(state, questions or CASE_QUESTIONS, kind="case", case_ref=ref)


#: Robust-z threshold at which the API's stub deviation scorer starts to alert ("watch").
STUB_Z_WATCH = 3.5


def signal_request(
    *,
    scorer: str,
    severity: str,
    score: float,
    details: Mapping[str, Any] | None,
    society_id: str,
    farmer_code: str,
    day: Any,
    pseudonymiser: Pseudonymiser,
    questions=None,
) -> DecisionRequest:
    """From an API ``Alert`` (``scorer``, ``severity``, ``score``, ``details``) of either shipped scorer."""
    d = dict(details or {})
    ref = pseudonymiser.ref("farmer", society_id, farmer_code, str(day))
    if "reason_codes" in d or "fat_vs_usual" in d:  # farmer_screening adapter
        state = farmer_state(
            score=float(score),
            action=d.get("action"),
            severity=severity,
            reason_codes=d.get("reason_codes"),
            rank=d.get("rank_in_society_day"),
            deviation={k: d.get(f"{k}_vs_usual") for k in ("fat", "snf", "clr", "volume")},
            cold_start=_bool(d.get("cold_start")),
            society_shift_day=_bool(d.get("society_shift_day")),
        )
    else:  # per-farmer deviation stub: robust z per metric, normalised so 1.0 = the alert threshold
        metrics = d.get("metrics") or []
        state = farmer_state(
            score=float(score) / STUB_Z_WATCH,
            action=None,
            severity=severity,
            reason_codes=[f"DEVIATION_{str(m.get('metric', '')).upper()}" for m in metrics],
            deviation={
                str(m["metric"]).replace("_pct", ""): (m["value"] - m["median"]) / m["median"]
                for m in metrics
                if m.get("median")
            },
            score_scale="robust_z/3.5",
        )
    return DecisionRequest(state, questions or CASE_QUESTIONS, kind="case", case_ref=ref)


def society_case_request(case: Mapping[str, Any], pseudonymiser: Pseudonymiser, questions=None) -> DecisionRequest:
    """From a society-engine review case (``review_cases`` row) or shared-event case.

    Society names, DCS codes, facility and vehicle names are replaced by one pseudonymous ``case_ref``.
    """
    priority = str(case.get("priority") or "REVIEW").upper()
    scope = str(case.get("case_scope") or "SOCIETY").upper()
    state: dict[str, Any] = {
        "case_type": "society_case",
        "scope": scope,
        "engine": {
            "category": str(case.get("screening_category") or "UNCLASSIFIED_SCREENING_SIGNAL"),
            "priority_label": priority,
            "action": _SOCIETY_PRIORITY_ACTION.get(priority, "re_test"),
            "pattern_type": str(case.get("pattern_type") or ""),
        },
        "societies_affected": int(_num(case.get("societies_affected"), 1) or 1),
    }
    pct = _num(case.get("pct_flagged"))
    if pct is not None:
        state["pct_flagged"] = round(pct, 1)
    ref = pseudonymiser.ref(
        "case", case.get("case_id") or "", case.get("facility", ""), case.get("dcs", ""), str(case.get("screening_date", ""))
    )
    return DecisionRequest(state, questions or CASE_QUESTIONS, kind="case", case_ref=ref)


# --------------------------------------------------------------------------- rendering for models
def _signed(v: float) -> str:
    return f"{v:+.0f}%" if abs(v) >= 1 else f"{v:+.1f}%"


def render_state(state: Mapping[str, Any]) -> str:
    """Deterministic, compact English text of a state dict (what a language-model backend reads)."""
    eng = state.get("engine", {})
    if state.get("case_type") == "society_case":
        parts = [
            f"Milk screening case at {state.get('scope', 'SOCIETY').lower()} level "
            f"({state.get('societies_affected', 1)} societies involved).",
            f"Category: {str(eng.get('category', '')).lower().replace('_', ' ')}.",
            f"Engine priority: {str(eng.get('priority_label', '')).lower()}; engine suggests: {eng.get('action')}.",
        ]
        if state.get("pct_flagged") is not None:
            parts.append(f"Share of societies flagged: {state['pct_flagged']}%.")
        if eng.get("pattern_type"):
            parts.append(f"Pattern: {str(eng['pattern_type']).lower().replace('_', ' ')}.")
        return " ".join(parts)
    dev = state.get("deviation_pct", {})
    names = {"fat": "fat", "snf": "SNF", "clr": "CLR", "volume": "volume"}
    moves = ", ".join(f"{names.get(k, k)} {_signed(v)}" for k, v in dev.items())
    flags = state.get("flags", {})
    codes = ", ".join(eng.get("reason_codes", [])) or "none"
    return (
        "Milk screening alert for one farmer's collection (a statistical signal, not proof of adulteration). "
        f"Engine score {eng.get('score')} where 1.0 is the alert threshold; engine suggests: {eng.get('action')}. "
        f"Change versus this farmer's usual: {moves or 'not available'}. "
        f"Reason codes: {codes}. "
        f"Limited history: {'yes' if flags.get('cold_start') else 'no'}. "
        f"Society-wide shift today: {'yes' if flags.get('society_shift_day') else 'no'}."
    )


# --------------------------------------------------------------------------- free text
_PHONE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){10,13}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{6,}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Devanagari (U+0966-096F) and Gujarati (U+0AE6-0AEF) digits are folded to ASCII so the patterns above see them.
_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")} | {ord(c): str(i) for i, c in enumerate("૦૧૨૩૪૫૬૭૮૯")}


def redact_text(text: str, max_chars: int = 1000) -> str:
    """Remove phone numbers, e-mail addresses and long ID-like numbers from free text, then truncate.

    Names cannot be reliably redacted by pattern; the text is still sensitive and only a backend that stays on the
    union's servers should read it (see docs/decision-layer.md).
    """
    out = _EMAIL.sub("[email]", text.translate(_DIGITS))
    out = _PHONE.sub("[phone]", out)
    out = _LONG_NUMBER.sub("[number]", out)
    return " ".join(out.split())[:max_chars]


def text_request(text: str, source_ref: str = "", questions=None) -> DecisionRequest:
    return DecisionRequest(redact_text(text), questions or TEXT_QUESTIONS, kind="text", case_ref=source_ref)
