"""Fact extraction (code, not LLM).

Every number, date, count, ID and rate (and society/facility/vehicle label) that may appear in a report is a :class:`Fact` with a stable ID,
a value, a unit, a display string and a source reference (record / case / sample ID). The model only ever sees fact
IDs and writes ``{{fact:ID}}`` placeholders; the renderer substitutes ``Fact.display``. Fact IDs are derived from
content (case IDs, dates, farmer IDs), never from list position, so they are stable between runs.

Inputs are plain dicts (JSON bundle, ``review_cases`` rows, ``farmer_screening`` alert rows, lab-result rows,
``experiments.drift`` results) so this module needs no pandas and the API can reuse it on ORM rows.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from reports import lang as L
from reports import sanitize

FACT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.\-]*$")
PRIORITY_ORDER = {"RESAMPLE": 0, "REVIEW": 1, "MONITOR": 2}
OPEN_STATUSES = ("OPEN", "UNDER_REVIEW", "RESAMPLE_REQUESTED", "LAB_PENDING")
ALL_STATUSES = ("OPEN", "UNDER_REVIEW", "RESAMPLE_REQUESTED", "LAB_PENDING", "CONFIRMED", "DISMISSED")
PATTERN_TYPES = ("ROUTE_CLUSTER", "COMMON_MODE_SHIFT", "FACILITY_CLUSTER")
SCOPES = ("SOCIETY", "FACILITY", "ROUTE")
LAB_OUTCOMES = ("within_limits", "outside_limits", "inconclusive")
API_STATUSES = ("open", "acknowledged", "retest_pending", "lab_pending", "resolved")
API_SEVERITIES = ("review", "watch", "info")


def slug(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")
    return text or "x"


@dataclass(frozen=True)
class Fact:
    id: str
    label: str
    value: Any
    unit: str
    source: str
    display: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "value": self.value, "unit": self.unit, "source": self.source,
                "display": self.display}


@dataclass
class FactTable:
    """Ordered collection of facts plus light structure (``cases``/``alerts``/``links``) for report assembly."""

    facts: dict[str, Fact] = field(default_factory=dict)
    cases: list[str] = field(default_factory=list)  # fact prefixes, highest priority first
    alerts: list[str] = field(default_factory=list)
    links: dict[str, list[str]] = field(default_factory=dict)  # case/alert prefix -> lab-result prefixes
    meta: dict[str, Any] = field(default_factory=dict)

    def add(self, fid: str, label: str, value: Any, unit: str, source: str, display: str | None = None,
            *, sentence: bool = False) -> Fact:
        if not FACT_ID_RE.match(fid):
            raise ValueError(f"invalid fact id {fid!r}")
        if value is None:
            raise ValueError(f"fact {fid} has no value")
        if isinstance(value, str) and unit in ("text", "id"):
            why = sanitize.screen_text(value, unit="sentence" if sentence else unit)
            if why:  # defence in depth: free text never reaches a report or prompt; only the reason is recorded
                self.meta.setdefault("withheld_facts", {})[fid] = why
                value, display = sanitize.WITHHELD, sanitize.WITHHELD
        fact = Fact(fid, label, value, unit, source, _display(value, unit) if display is None else display)
        old = self.facts.get(fid)
        if old is not None:
            if old.value != fact.value or old.display != fact.display:
                raise ValueError(f"fact id collision for {fid!r}: {old.value!r} vs {fact.value!r}")
            return old
        self.facts[fid] = fact
        return fact

    def add_opt(self, fid: str, label: str, value: Any, unit: str, source: str, display: str | None = None, *,
                sentence: bool = False):
        """Add only when the value is present (None / NaN / empty string are skipped)."""
        if value is None or value == "" or (isinstance(value, float) and value != value):
            return None
        return self.add(fid, label, value, unit, source, display, sentence=sentence)

    def __contains__(self, fid: object) -> bool:
        return fid in self.facts

    def __getitem__(self, fid: str) -> Fact:
        return self.facts[fid]

    def __len__(self) -> int:
        return len(self.facts)

    def get(self, fid: str) -> Fact | None:
        return self.facts.get(fid)

    def value(self, fid: str, default: Any = None) -> Any:
        fact = self.facts.get(fid)
        return default if fact is None else fact.value

    def has_prefix(self, prefix: str) -> bool:
        return any(k.startswith(prefix) for k in self.facts)

    def subset(self, predicate) -> "FactTable":
        view = FactTable(cases=list(self.cases), alerts=list(self.alerts), links=dict(self.links), meta=dict(self.meta))
        view.facts = {k: f for k, f in self.facts.items() if predicate(k)}
        return view

    def with_prefixes(self, prefixes: Iterable[str], exact: Iterable[str] = ()) -> "FactTable":
        pre, ex = tuple(prefixes), set(exact)
        return self.subset(lambda k: k in ex or k.startswith(pre))

    def to_list(self) -> list[dict[str, Any]]:
        return [f.to_dict() for f in self.facts.values()]


# ----------------------------------------------------------------------------------------------- formatting
def parse_date(value: Any) -> _dt.date | None:
    if value is None or value == "":
        return None
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return _dt.datetime.strptime(text[:19] if "T" in text or " " in text else text, fmt).date()
        except ValueError:
            continue
    try:
        return _dt.datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def fmt_date(value: _dt.date) -> str:
    return value.strftime("%d-%m-%Y")


def _display(value: Any, unit: str) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if unit == "date" and isinstance(value, _dt.date):
        return fmt_date(value)
    if unit == "pct":
        return f"{float(value):.1f}"
    if unit in ("pp", "z", "score", "ratio"):
        out = f"{float(value):.2f}"
        return out[1:] if out in ("-0.00",) else out
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return str(value)


def _num(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return None if out != out else out


def _flag(value: Any) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes", "y")


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in ("", "nan", "none", "nat") else text


# ----------------------------------------------------------------------------------------------- cases
def case_prefix(case_id: str) -> str:
    return f"case_{slug(case_id)[:10]}"


def alert_prefix(ref: str) -> str:
    """Prefix of a DCS API alert (``alert_<first 8 of its id>``); already-prefixed values pass through."""
    return ref if ref.startswith("alert_") else f"alert_{slug(ref)[:8]}"


def _record_case_id(row: Mapping[str, Any]) -> str:
    """Same identity hash as ``pipeline._review_case_rows`` (a test keeps the two in step)."""
    identity = "|".join(
        str(row.get(key, "")) for key in ("facility", "serial_no", "dcs", "date", "shift", "file_year", "file_month", "diagnosis")
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


def cases_from_bundle(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Derive OPEN review cases from a bundle (used when no ``review_cases`` rows are supplied)."""
    cases = []
    for row in bundle.get("report_records") or []:
        cases.append({
            "case_id": _record_case_id(row), "facility": row.get("facility"), "dcs": row.get("dcs"),
            "society_name": row.get("society_name"), "file_year": row.get("file_year"),
            "file_month": row.get("file_month"), "screening_date": row.get("date"), "shift": row.get("shift"),
            "screening_category": row.get("diagnosis"), "priority": row.get("confidence"), "status": "OPEN",
            "recommended_next_step": "Review source integrity and collect a controlled resample before confirmation.",
            "case_scope": "SOCIETY", "vehicle": row.get("vehicle"), "societies_affected": 1,
        })
    for row in bundle.get("shared_event_cases") or []:
        cases.append({**row, "status": row.get("status", "OPEN"), "dcs": None})
    return cases


def _sort_key(case: Mapping[str, Any]):
    d = parse_date(case.get("screening_date")) or _dt.date.max
    return (PRIORITY_ORDER.get(str(case.get("priority")).upper(), 9), d, str(case.get("case_id")))


def add_case(table: FactTable, case: Mapping[str, Any], record: Mapping[str, Any] | None = None,
             shared: Mapping[str, Any] | None = None) -> str:
    cid = str(case["case_id"])
    p = case_prefix(cid)
    src = f"case:{cid}"
    if p in table.cases:
        return p
    add = table.add_opt
    add(f"{p}_case_id", "Case ID", cid, "id", src)
    add(f"{p}_facility", "Facility", _text(case.get("facility")), "text", src)
    dcs = case.get("dcs")
    if dcs is not None and _num(dcs) is not None:
        add(f"{p}_society_code", "Society (DCS) code", int(_num(dcs)), "id", src, str(int(_num(dcs))))
    add(f"{p}_society_name", "Society name", _text(case.get("society_name")), "text", src)
    d = parse_date(case.get("screening_date"))
    if d:
        add(f"{p}_date", "Screening date", d, "date", src)
    add(f"{p}_shift", "Collection shift (M morning, E evening)", _text(case.get("shift")), "text", src)
    add(f"{p}_category", "Neutral screening category", _text(case.get("screening_category")), "text", src)
    add(f"{p}_priority", "Screening priority (RESAMPLE, REVIEW or MONITOR)", _text(case.get("priority")), "text", src)
    add(f"{p}_status", "Review status", _text(case.get("status")), "text", src)
    add(f"{p}_scope", "Case scope (SOCIETY, FACILITY, ROUTE)", _text(case.get("case_scope")), "text", src)
    add(f"{p}_vehicle", "Vehicle / route", _text(case.get("vehicle")), "id", src)
    add(f"{p}_next_step", "Recommended next step (code-written)", _text(case.get("recommended_next_step")), "text", src,
        sentence=True)  # code-written sentence from the pipeline: still screened for accusations/PII, not for length
    if _text(case.get("disposition")):  # free text typed by staff: only its controlled category is reported
        cat = sanitize.controlled_resolution(case.get("disposition"))
        table.add(f"{p}_disposition", "Recorded disposition (controlled category)", cat, "text", src,
                  sanitize.RESOLUTION_CODES[cat])
    add(f"{p}_confirmation_reference", "Confirmation / chain-of-custody reference",
        _text(case.get("confirmation_reference")), "id", src)
    sa = _num(case.get("societies_affected"))
    if sa is not None and str(case.get("case_scope")).upper() != "SOCIETY":
        add(f"{p}_societies_affected", "Societies affected", int(sa), "count", src)
    pf = _num(case.get("pct_flagged"))
    if pf is not None and str(case.get("case_scope")).upper() != "SOCIETY":
        add(f"{p}_pct_flagged", "Share of active societies flagged (%)", pf, "pct", src)
    sh = {**(shared or {}), **{k: v for k, v in case.items() if k in (
        "pattern_type", "route_active", "total_active", "channel", "common_mode_shift_pct", "event_direction", "statistic")
        and v is not None}}
    add(f"{p}_pattern_type", "Shared pattern type", _text(sh.get("pattern_type")), "text", src)
    ra, ta = _num(sh.get("route_active")), _num(sh.get("total_active"))
    if ra is not None:
        add(f"{p}_route_active", "Active societies on the vehicle", int(ra), "count", src)
    if ta is not None and str(case.get("case_scope")).upper() != "SOCIETY":
        add(f"{p}_total_active", "Active societies on the facility shift", int(ta), "count", src)
    add(f"{p}_direction", "Direction of the shift", _text(sh.get("event_direction")), "text", src)
    add(f"{p}_channel", "Measurement channel(s)", _text(sh.get("channel")), "text", src)
    cm = _num(sh.get("common_mode_shift_pct"))
    if cm is not None:
        add(f"{p}_common_mode_shift_pct", "Common-mode shift (%)", cm, "pct", src)
    if record:
        rsrc = f"{src};bundle:report_records;serial_no={record.get('serial_no')}"
        for key, label, unit in (("qty", "Quantity (L)", "l"), ("fat_pct", "Fat (%)", "pct"), ("snf_pct", "SNF (%)", "pct"),
                                 ("clr", "CLR", "clr"), ("b_fat", "Baseline fat (%)", "pct"),
                                 ("b_snf", "Baseline SNF (%)", "pct"), ("b_clr", "Baseline CLR", "clr"),
                                 ("b_qty", "Baseline quantity (L)", "l"), ("z_fat", "Fat z-score vs baseline", "z"),
                                 ("z_snf", "SNF z-score vs baseline", "z"), ("z_clr", "CLR z-score vs baseline", "z"),
                                 ("z_qty", "Quantity z-score vs baseline", "z")):
            v = _num(record.get(key))
            if v is not None:
                add(f"{p}_{key}", label, v, unit, rsrc,
                    f"{v:.2f}" if unit == "pct" else (f"{v:.1f}" if unit in ("l", "clr") else None))
        add(f"{p}_evidence_basis", "Evidence basis", _text(record.get("evidence_basis")), "text", rsrc)
        prov = _text(record.get("solids_provenance"))
        add(f"{p}_solids_provenance", "SNF/CLR provenance (one piece of evidence)", prov, "text", rsrc)
        add(f"{p}_solids_provenance_source", "Provenance supplied or assumed",
            _text(record.get("solids_provenance_source")), "text", rsrc)
        add(f"{p}_milk_class", "Milk class", _text(record.get("milk_class")), "text", rsrc)
    table.cases.append(p)
    return p


def _add_case_aggregates(table: FactTable, cases: Sequence[Mapping[str, Any]], src: str) -> None:
    add = table.add
    add("cases_total_count", "Review cases in the period", len(cases), "count", src)
    prio = Counter(str(c.get("priority")).upper() for c in cases)
    for name in PRIORITY_ORDER:
        add(f"cases_{name.lower()}_count", f"Cases at {name} priority", prio.get(name, 0), "count", src)
    scope = Counter(str(c.get("case_scope") or "SOCIETY").upper() for c in cases)
    for name in SCOPES:
        add(f"cases_scope_{name.lower()}_count", f"Cases with {name} scope", scope.get(name, 0), "count", src)
    status = Counter(str(c.get("status") or "OPEN").upper() for c in cases)
    for name in ALL_STATUSES:
        add(f"cases_status_{name.lower()}_count", f"Cases with status {name}", status.get(name, 0), "count", src)
    add("cases_open_items_count", "Cases not yet closed (OPEN, UNDER_REVIEW, RESAMPLE_REQUESTED, LAB_PENDING)",
        sum(status.get(s, 0) for s in OPEN_STATUSES), "count", src)
    cat = Counter(str(c.get("screening_category")) for c in cases if c.get("screening_category"))
    for name, n in sorted(cat.items()):
        add(f"category_{slug(name)}_count", f"Cases in category {name}", n, "count", src)
    pat = Counter(str(c.get("pattern_type")) for c in cases if c.get("pattern_type"))
    for name in PATTERN_TYPES:
        add(f"pattern_{name.lower()}_count", f"Shared patterns of type {name}", pat.get(name, 0), "count", src)


# ----------------------------------------------------------------------------------------------- lab results
def add_lab_results(table: FactTable, lab_results: Sequence[Mapping[str, Any]], src: str = "lab") -> None:
    outcomes = Counter()
    seen: Counter = Counter()
    for row in lab_results:
        sample = _text(row.get("sample_id")) or "unknown"
        base = f"lab_{slug(sample)}_{slug(row.get('test') or 'test')}"
        seen[base] += 1
        p = base if seen[base] == 1 else f"{base}_{seen[base]}"
        s = f"lab:{sample};lab_ref={row.get('lab_ref') or row.get('id') or '-'}"
        outcome = _text(row.get("outcome"))
        outcomes[outcome or "unknown"] += 1
        table.add_opt(f"{p}_sample_id", "Laboratory sample ID", sample, "id", s)
        table.add_opt(f"{p}_test", "Laboratory test", _text(row.get("test")), "text", s)
        table.add_opt(f"{p}_method", "Test method", _text(row.get("method")), "text", s)
        v = _num(row.get("value"))
        if v is not None:
            table.add(f"{p}_value", "Measured value", v, _text(row.get("unit")) or "value", s,
                      f"{v:g}" + (f" {row['unit']}" if _text(row.get("unit")) else ""))
        table.add_opt(f"{p}_outcome", "Laboratory outcome (within_limits / outside_limits / inconclusive)", outcome,
                      "text", s)
        d = parse_date(row.get("reported_at"))
        if d:
            table.add(f"{p}_reported", "Result reported on", d, "date", s)
        table.add_opt(f"{p}_lab_ref", "Laboratory reference", _text(row.get("lab_ref")), "id", s)
        for key in ("case_id", "alert_ref"):
            link = _text(row.get(key))
            if link:
                target = case_prefix(link) if key == "case_id" else alert_prefix(link)
                table.links.setdefault(target, []).append(p)
    table.add("lab_results_count", "Laboratory results supplied", len(lab_results), "count", src)
    for name in LAB_OUTCOMES:
        table.add(f"lab_{name}_count", f"Laboratory results: {name}", outcomes.get(name, 0), "count", src)


# ----------------------------------------------------------------------------------------------- drift
def add_drift(table: FactTable, drift: Sequence[Mapping[str, Any]], src: str = "drift") -> None:
    flagged = [r for r in drift if r.get("flagged")]
    table.add("drift_series_count", "Analyser/metric series monitored", len(drift), "count", src)
    table.add("drift_flagged_count", "Series with a confirmed calibration-drift flag", len(flagged), "count", src)
    for r in flagged:
        p = f"drift_{slug(r.get('unit'))}_{slug(r.get('metric'))}"
        s = f"drift:{r.get('unit')}/{r.get('metric')}"
        table.add_opt(f"{p}_unit", "Analyser unit", _text(r.get("unit")), "id", s)
        table.add_opt(f"{p}_metric", "Metric", _text(r.get("metric")), "text", s)
        for key, label, unit in (("bias_estimate", "Estimated bias vs plant reference (percentage points)", "pp"),
                                 ("ci_low", "Bias 95% CI lower", "pp"), ("ci_high", "Bias 95% CI upper", "pp"),
                                 ("threshold", "Drift threshold (percentage points)", "pp"),
                                 ("prob_exceeds_threshold", "Probability bias exceeds threshold", "ratio")):
            v = _num(r.get(key))
            if v is not None:
                table.add(f"{p}_{key}", label, v, unit, s, f"{v:+.2f}" if unit == "pp" and "threshold" not in key else None)
        n = _num(r.get("days_observed"))
        if n is not None:
            table.add(f"{p}_days_observed", "Days observed", int(n), "count", s)
        for key, label in (("detection_date", "Date drift was detected"), ("onset_estimate_date", "Estimated onset date")):
            d = parse_date(r.get(key))
            if d:
                table.add(f"{p}_{key}", label, d, "date", s)
        table.meta.setdefault("drift", []).append(p)


# ----------------------------------------------------------------------------------------------- alerts
_KIND_RE = re.compile(r"^[a-z][a-z_]{1,39}$")


def _engine_action(value: Any) -> str | None:
    key = (_text(value) or "").lower().replace("_", " ").replace("-", "")
    return {"retest": "re-test", "send lab sample": "send lab sample"}.get(key, "other" if key else None)


def _kind(value: Any) -> str | None:
    """Alert kinds are code identifiers (``farmer_screening``); anything else is reported as ``other``."""
    text = _text(value)
    return None if text is None else (text if _KIND_RE.match(text) else "other")


def _codes(value: Any) -> list[str]:
    """Known reason codes only (``;``/``,``-separated string or list). Unknown codes are dropped, never echoed."""
    if value is None:
        return []
    parts = value if isinstance(value, (list, tuple)) else re.split(r"[;,]", str(value))
    out = []
    for c in parts:
        c = str(c).strip().upper()
        if c in L.REASON_CODES and c not in out:
            out.append(c)
    return out


def _norm_engine_alert(a: Mapping[str, Any]) -> dict[str, Any]:
    d = parse_date(a.get("date"))
    key = f"alert_{slug(a.get('society_id'))}_{slug(a.get('farmer_id'))}_{d.strftime('%Y%m%d') if d else 'nodate'}"
    return {"key": key, "src": f"farmer_alert:{a.get('society_id')}/{a.get('farmer_id')}/{d.isoformat() if d else '-'}",
            "society": _text(a.get("society_id")), "farmer": _text(a.get("farmer_id")), "date": d,
            "action": _engine_action(a.get("action")),
            "score": _num(a.get("score")), "rank": _num(a.get("rank")), "reason_codes": _codes(a.get("reason_codes")),
            "usual": {k: _num(a.get(f"{k}_vs_usual")) for k in ("fat", "snf", "clr", "volume")},
            "cold_start": a.get("cold_start"), "society_shift": a.get("society_shift_day"),
            "order": (0, _num(a.get("rank")) or 0.0)}


def _norm_api_alert(a: Mapping[str, Any]) -> dict[str, Any]:
    d = parse_date(a.get("day"))
    aid = str(a.get("id"))
    return {"key": alert_prefix(aid), "src": f"alert:{aid}", "society": _text(a.get("society_code")),
            "farmer": _text(a.get("farmer_code")), "date": d, "shift": _text(a.get("shift")),
            "action": _kind(a.get("kind")),
            "score": _num(a.get("score")), "reason_codes": _codes(a.get("reason_codes")),
            "severity": sanitize.controlled_choice(a.get("severity"), API_SEVERITIES) if a.get("severity") else None,
            "status": sanitize.controlled_choice(a.get("status"), API_STATUSES) if a.get("status") else None,
            "resolution": sanitize.controlled_resolution(a.get("resolution")) if a.get("resolution") else None,
            "sample_id": _text(a.get("sample_id")),
            "ref": aid, "order": (API_SEVERITIES.index(a["severity"]) if a.get("severity") in API_SEVERITIES else 9,
                                  -(_num(a.get("score")) or 0.0))}


def add_alerts(table: FactTable, alerts: Sequence[Mapping[str, Any]], flavor: str = "engine") -> None:
    """``flavor`` is ``engine`` (``farmer_screening`` alerts.csv rows) or ``api`` (DCS API alert rows)."""
    norm = [(_norm_engine_alert if flavor == "engine" else _norm_api_alert)(a) for a in alerts]
    norm.sort(key=lambda a: (a["order"], a["key"]))
    for a in norm:
        p, s = a["key"], a["src"]
        if p in table.alerts:
            continue
        table.add_opt(f"{p}_society_id", "Society ID", a["society"], "id", s)
        table.add_opt(f"{p}_farmer_id", "Farmer ID", a["farmer"], "id", s)
        if a["date"]:
            table.add(f"{p}_date", "Screening date", a["date"], "date", s)
        table.add_opt(f"{p}_shift", "Collection shift", a.get("shift"), "text", s)
        table.add_opt(f"{p}_action", "Recommended action (re-test / send lab sample)" if flavor == "engine"
                      else "Alert kind", a["action"], "text", s)
        if a["score"] is not None:
            table.add(f"{p}_score", "Screening score", a["score"], "score", s)
        if a.get("reason_codes"):  # controlled codes only; the engine's/DB's free-text reason is never used
            table.add(f"{p}_reason_codes", "Screening reasons (controlled codes, fixed wording)", tuple(a["reason_codes"]),
                      "codes", s, "; ".join(L.REASON_TEXT["en"][c] for c in a["reason_codes"]))
        for k, v in (a.get("usual") or {}).items():
            if v is not None:
                table.add(f"{p}_{k}_vs_usual_pct", f"{k} vs this farmer's usual (%, negative is below)", v * 100, "pct", s,
                          f"{v * 100:+.1f}")
        if a.get("resolution"):  # controlled vocabulary; free text stays in the database for audit only
            table.add(f"{p}_resolution", "Resolution (controlled category)", a["resolution"], "text", s,
                      sanitize.RESOLUTION_CODES[a["resolution"]])
        for key, label in (("severity", "Alert severity"), ("status", "Alert status"), ("sample_id", "Lab sample ID")):
            table.add_opt(f"{p}_{key}", label, a.get(key), "id" if key == "sample_id" else "text", s)
        if a.get("cold_start") not in (None, ""):
            table.add(f"{p}_cold_start", "Limited history for this farmer", _flag(a["cold_start"]), "flag", s)
        if a.get("ref"):
            table.meta.setdefault("alert_refs", {})[p] = a["ref"]
        table.alerts.append(p)
    table.add("farmer_alerts_count", "Farmer-level alerts supplied", len(norm), "count", f"alerts:{flavor}")
    if flavor == "engine":
        act = Counter(a["action"] for a in norm)
        table.add("farmer_alerts_retest_count", "Alerts with action re-test", act.get("re-test", 0), "count", "alerts:engine")
        table.add("farmer_alerts_lab_sample_count", "Alerts with action send lab sample", act.get("send lab sample", 0),
                  "count", "alerts:engine")
    else:
        st = Counter(a["status"] for a in norm)
        for name in API_STATUSES:
            table.add(f"alerts_status_{name}_count", f"Alerts with status {name}", st.get(name, 0), "count", "alerts:api")
        sv = Counter(a["severity"] for a in norm)
        for name in API_SEVERITIES:
            table.add(f"alerts_severity_{name}_count", f"Alerts with severity {name}", sv.get(name, 0), "count", "alerts:api")
        table.add("alerts_open_items_count", "Alerts not yet resolved", len(norm) - st.get("resolved", 0), "count", "alerts:api")


# ----------------------------------------------------------------------------------------------- builder
def build_fact_table(
    bundle: Mapping[str, Any] | None = None,
    *,
    review_cases: Sequence[Mapping[str, Any]] | None = None,
    farmer_alerts: Sequence[Mapping[str, Any]] | None = None,
    api_alerts: Sequence[Mapping[str, Any]] | None = None,
    lab_results: Sequence[Mapping[str, Any]] | None = None,
    drift: Sequence[Mapping[str, Any]] | None = None,
    period: tuple[int, int] | None = None,
    union_label: str | None = None,
) -> FactTable:
    """Build the fact table for one period.

    ``review_cases`` (rows of the ``review_cases`` SQLite table) carry the human workflow status; without it the
    cases are derived from the bundle with status OPEN. Cases outside the bundle's period/facility are ignored.
    """
    t = FactTable()
    t.meta["has_bundle"] = bundle is not None
    if bundle is not None:
        ident = bundle.get("file_identity") or {}
        pm = bundle.get("processing_metrics") or {}
        audit = (bundle.get("sections") or {}).get("audit_trail") or {}
        y, m = int(ident.get("file_year", 0) or 0), int(ident.get("file_month", 0) or 0)
        period = (y, m) if y and m else period
        src = "bundle:file_identity"
        if period:
            t.add("period_year", "Period year", period[0], "year", src, str(period[0]))
            t.add("period_month", "Period month", period[1], "month", src, f"{period[1]:02d}")
            t.add("period_label", "Reporting period (YYYY-MM)", f"{period[0]}-{period[1]:02d}", "text", src)
        t.add_opt("period_facility", "Facility (or ALL)", _text(ident.get("facility")), "text", src)
        t.add_opt("methodology_version", "Methodology version", _text(bundle.get("methodology_version")), "text", "bundle")
        t.add_opt("period_mode", "Processing mode (detection or calibration)", _text(pm.get("mode")), "text", "bundle:processing_metrics")
        psrc = "bundle:processing_metrics"
        for key, label in (("records_processed", "Collection records analysed"), ("societies_active", "Active societies"),
                           ("facility_count", "Facilities")):
            v = _num(pm.get(key))
            if v is not None:
                t.add(key, label, int(v), "count", psrc)
        asrc = "bundle:sections.audit_trail"
        for key, fid, label in (("initial_flags", "signals_initial", "Initial screening signals"),
                                ("final_flags", "signals_final", "Final record-level review candidates"),
                                ("shared_event_cases", "shared_event_case_count", "Shared-pattern review cases")):
            v = _num(audit.get(key))
            if v is not None:
                t.add(fid, label, int(v), "count", asrc)
        for fm in ((bundle.get("sections") or {}).get("facility_overview") or {}).get("facility_metrics") or []:
            fp = f"facility_{slug(fm.get('facility'))}"
            fs = f"bundle:sections.facility_overview;facility={fm.get('facility')}"
            t.add_opt(f"{fp}_name", "Facility", _text(fm.get("facility")), "text", fs)
            for key, label, unit in (("records", "Records", "count"), ("societies", "Societies", "count"),
                                     ("avg_fat", "Average fat (%)", "pct"), ("avg_snf", "Average SNF (%)", "pct"),
                                     ("avg_clr", "Average CLR", "clr")):
                v = _num(fm.get(key))
                if v is not None:
                    t.add(f"{fp}_{key}", label, int(v) if unit == "count" else v, unit, fs,
                          f"{v:.2f}" if unit in ("pct", "clr") else None)
            t.meta.setdefault("facilities", []).append(fp)
        cases = list(review_cases) if review_cases is not None else cases_from_bundle(bundle)
        if period:
            cases = [c for c in cases if c.get("file_year") in (None, period[0]) and c.get("file_month") in (None, period[1])]
        fac = ident.get("facility")
        if fac and fac != "ALL":
            cases = [c for c in cases if c.get("facility") in (None, fac)]
        records = {_record_case_id(r): r for r in bundle.get("report_records") or []}
        shared = {str(r.get("case_id")): r for r in bundle.get("shared_event_cases") or []}
        cases.sort(key=_sort_key)
        csrc = "review_cases" if review_cases is not None else "bundle:report_records+shared_event_cases"
        _add_case_aggregates(t, cases, csrc)
        for c in cases:
            add_case(t, c, records.get(str(c["case_id"])), shared.get(str(c["case_id"])))
    elif review_cases is not None:
        cases = sorted(review_cases, key=_sort_key)
        _add_case_aggregates(t, cases, "review_cases")
        for c in cases:
            add_case(t, c)
    if period and "period_label" not in t:
        t.add("period_label", "Reporting period (YYYY-MM)", f"{period[0]}-{period[1]:02d}", "text", "request")
    if union_label:
        t.add("union_label", "Union", union_label, "text", "request")
    if farmer_alerts is not None:
        add_alerts(t, farmer_alerts, "engine")
    if api_alerts is not None:
        add_alerts(t, api_alerts, "api")
    if lab_results is not None:
        add_lab_results(t, lab_results)
    if drift is not None:
        add_drift(t, drift)
    return t
