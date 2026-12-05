"""AMCU / collection receipt slip or screen: farmer id, date, shift, quantity, fat, SNF, CLR, rate, amount."""
from __future__ import annotations

import re
from datetime import date

from ..config import VisionConfig
from ..fields import ExtractionResult, Field, missing, numeric_field, recheck, text_field
from ..parsing import group_rows, parse_date
from ..types import OCRResult
from .common import NUM, find_first, kv_pattern, prep

NUMERIC_FIELDS = {
    "quantity_l": (kv_pattern("qty|quantity|milk\\s*qty|milk|weight|wt|vol|volume|ltrs?|litres?|liters?"), "quantity_l"),
    "fat_pct": (kv_pattern("fat"), "fat_pct"),
    "snf_pct": (kv_pattern("snf"), "snf_pct"),
    "clr": (kv_pattern("clr|lr"), "clr"),
    "rate_inr_per_l": (kv_pattern("rate|rt"), "rate_inr_per_l"),
    "amount_inr": (kv_pattern("amount|amt|total|value"), "amount_inr"),
}
_FARMER_A = kv_pattern("farmer|member|supplier|producer|mem|fmr", r"(?:id|no|code|number)?[\s:=\-.#]*([A-Za-z0-9-]{1,10})")
_FARMER_B = kv_pattern("code|id|no", r"([A-Za-z0-9-]{1,10})")
_SHIFT = re.compile(r"\bshift\b\W*(m|e|am|pm|morning|evening|mor|eve)\b", re.I)
_SHIFT_WORD = re.compile(r"\b(morning|evening)\b", re.I)
_SHIFT_MAP = {"m": "AM", "am": "AM", "morning": "AM", "mor": "AM", "e": "PM", "pm": "PM", "evening": "PM", "eve": "PM"}
FIELD_ORDER = ["farmer_id", "date", "shift", "quantity_l", "fat_pct", "snf_pct", "clr", "rate_inr_per_l", "amount_inr"]


def _farmer(rows, cfg) -> Field:
    for pat in (_FARMER_A, _FARMER_B):
        for row in rows:
            for m in pat.finditer(prep(row.text)):
                v = m.group(1)
                if any(c.isdigit() for c in v) and not v.isalpha():
                    f = text_field("farmer_id", v, row.confidence, cfg, cfg.farmer_id_pattern, row.bbox)
                    return f
    return missing("farmer_id")


def _date(rows, cfg, today: date | None) -> Field:
    for row in rows:
        m = re.search(r"\d{1,4}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{1,4}|\d{1,2}[\s/.\-]+[A-Za-z]{3}[a-z]*[\s/.\-,]+\d{2,4}", row.text)
        if not m:
            continue
        dt, issues = parse_date(m.group(0), cfg.date_order, today, cfg.max_future_days)
        f = Field("date", dt.isoformat() if dt else None, m.group(0), row.confidence, bbox=row.bbox, issues=list(issues))
        if dt is None:
            f.issues.append("unparseable_date")
        return recheck(f, cfg)
    return missing("date")


def _shift(rows, cfg) -> Field:
    for pat in (_SHIFT, _SHIFT_WORD):
        for row in rows:
            m = pat.search(row.text)
            if m:
                raw = m.group(1)
                return recheck(Field("shift", _SHIFT_MAP[raw.lower()], raw, row.confidence, bbox=row.bbox), cfg)
    return missing("shift")


def extract_receipt(ocr: OCRResult, cfg: VisionConfig, today: date | None = None) -> ExtractionResult:
    skew: dict = {}
    rows = group_rows(ocr.lines, info=skew)
    res = ExtractionResult("receipt", backend=ocr.backend, ocr_latency_ms=ocr.latency_ms)
    res.meta["skew_deg"] = skew["skew_deg"]
    res.fields["farmer_id"] = _farmer(rows, cfg)
    res.fields["date"] = _date(rows, cfg, today)
    res.fields["shift"] = _shift(rows, cfg)
    for name, (pat, rng) in NUMERIC_FIELDS.items():
        hit = find_first(rows, pat)
        res.fields[name] = (numeric_field(name, hit[0], hit[1].confidence, cfg, rng, hit[1].bbox) if hit
                            else missing(name))
    _cross_check_amount(res, cfg)
    res.fields = {k: res.fields[k] for k in FIELD_ORDER}
    return res


def _cross_check_amount(res: ExtractionResult, cfg: VisionConfig) -> None:
    q, r, a = (res.fields.get(k) for k in ("quantity_l", "rate_inr_per_l", "amount_inr"))
    if not all(f is not None and f.value is not None for f in (q, r, a)):
        return
    expected = q.value * r.value
    if abs(a.value - expected) > max(cfg.amount_abs_tolerance, cfg.amount_rel_tolerance * expected):
        for f in (q, r, a):
            f.issues.append(f"amount_mismatch: quantity x rate = {expected:.2f}, amount read {a.value:g}")
            recheck(f, cfg)
        res.warnings.append("amount does not equal quantity x rate within tolerance; one of the three is misread "
                            "or the slip includes other terms")


__all__ = ["extract_receipt", "NUM"]
