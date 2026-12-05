"""Society collection register page (handwritten or printed): rows of farmer ID, quantity, fat, SNF."""
from __future__ import annotations

import re
from datetime import date

from ..config import VisionConfig
from ..fields import ExtractionResult, Field, missing, numeric_field, text_field
from ..parsing import Row, group_rows, number_tokens
from ..types import OCRResult
from .common import prep
from .receipt import _date, _shift

COLUMNS = ["farmer_id", "quantity_l", "fat_pct", "snf_pct"]
_HEAD = {
    "serial": re.compile(r"\bsr\b|\bs\.?\s?no\b|serial|\bsl\b|#", re.I),
    "farmer_id": re.compile(r"farmer|member|code|\bid\b|supplier|\bno\b", re.I),
    "quantity_l": re.compile(r"qty|quantity|ltr|litre|liter|milk|volume|\bl\b", re.I),
    "fat_pct": re.compile(r"\bfat\b", re.I),
    "snf_pct": re.compile(r"\bsnf\b", re.I),
}


def _header_columns(rows: list[Row]) -> tuple[int, dict[str, float]] | None:
    """Find the header row and the x centre of each column heading."""
    for i, row in enumerate(rows):
        xs: dict[str, float] = {}
        for item in row.items:
            text = prep(item.text)
            n = max(1, len(text))
            for col, pat in _HEAD.items():
                m = pat.search(text)
                if m and col not in xs:
                    xs[col] = item.bbox[0] + (m.start() + m.end()) / 2 / n * (item.bbox[2] - item.bbox[0])
        if sum(c in xs for c in COLUMNS) >= 3:
            return i, xs
    return None


def extract_register(ocr: OCRResult, cfg: VisionConfig, today: date | None = None) -> ExtractionResult:
    skew: dict = {}
    rows = group_rows(ocr.lines, info=skew)
    res = ExtractionResult("register", backend=ocr.backend, ocr_latency_ms=ocr.latency_ms)
    res.meta["skew_deg"] = skew["skew_deg"]
    res.fields["date"] = _date(rows, cfg, today)
    res.fields["shift"] = _shift(rows, cfg)
    head = _header_columns(rows)
    start = head[0] + 1 if head else 0
    seen: dict[str, int] = {}
    for idx, row in enumerate(rows[start:], start):
        toks = number_tokens(row)
        if len(toks) < 3:
            continue
        # Skip the date/shift banner line even if it has digits.
        if re.search(r"date|shift|page|society", row.text, re.I) and len(toks) < 4:
            continue
        cells = _assign(toks, head[1] if head else None)
        out: dict[str, Field] = {}
        for col in COLUMNS:
            tok = cells.get(col)
            if tok is None:
                out[col] = missing(col)
            elif col == "farmer_id":
                out[col] = text_field(col, _clean_id(tok[0]), tok[2], cfg, cfg.farmer_id_pattern, row.bbox)
            else:
                out[col] = numeric_field(col, tok[0], tok[2], cfg, col, row.bbox)
        res.rows.append(out)
        fid = out["farmer_id"].value
        if fid is not None:
            seen[fid] = seen.get(fid, 0) + 1
        res.meta.setdefault("row_ocr_index", []).append(idx)
    for fid, n in seen.items():
        if n > 1:
            res.warnings.append(f"farmer {fid} appears {n} times on this page")
            for r in res.rows:
                if r["farmer_id"].value == fid:
                    r["farmer_id"].issues.append("duplicate_farmer_on_page")
                    r["farmer_id"].status = "review"
    if not res.rows:
        res.warnings.append("no data rows recognised on this page")
    res.meta["header_detected"] = head is not None
    return res


def _clean_id(s: str) -> str:
    return s.strip(".,")


def _assign(toks: list[tuple[str, float, float]], header: dict[str, float] | None) -> dict[str, tuple[str, float, float]]:
    if header:
        cols = {}
        for tok in toks:
            col = min(header, key=lambda c: abs(header[c] - tok[1]))
            gap = sorted(abs(header[c] - tok[1]) for c in header)
            # reject ambiguous placement (token midway between two columns)
            if len(gap) > 1 and gap[0] > 0.7 * gap[1]:
                continue
            cols.setdefault(col, tok)
        if sum(c in cols for c in COLUMNS) >= 3:
            return cols
    toks = sorted(toks, key=lambda t: t[1])
    if len(toks) >= 5 and "." not in toks[0][0] and len(toks[0][0]) <= 3:
        toks = toks[1:]  # leading serial number
    return dict(zip(COLUMNS, toks[:4]))
