"""Lab result printout: sample ID, test, result, unit, method, date. One row per reported test."""
from __future__ import annotations

import re
from datetime import date

from ..config import VisionConfig
from ..fields import ExtractionResult, Field, missing, numeric_field, recheck, text_field
from ..parsing import group_rows, parse_date
from ..types import OCRResult

UNIT = (r"mg\s*/\s*100\s*ml|g\s*/\s*100\s*ml|mg\s*/\s*kg|mg\s*/\s*l|g\s*/\s*l|ppm|ppb|%\s*(?:m\s*/\s*m|w\s*/\s*w)?|"
        r"°\s*[CH]|degree\s*[CH]|mmol\s*/\s*l|cfu\s*/\s*ml")
QUAL = r"positive|negative|present|absent|detected|not\s*detected|nd|nil|pass|fail|within\s*limits|outside\s*limits"
# OCR sometimes drops the spaces between cells ("Urea36.9mg/100mLColorimetric"), so separators are optional.
_ROW_NUM = re.compile(rf"^(?P<test>[A-Za-z][A-Za-z .()/,\-]*?)\s*(?P<val>[<>]?\s*[0-9][0-9.,]*)\s*(?P<unit>{UNIT})?\s*(?P<rest>.*)$", re.I)
_ROW_QUAL = re.compile(rf"^(?P<test>[A-Za-z][A-Za-z .()/,\-]*?)\s*(?P<val>{QUAL})\b\s*(?P<unit>{UNIT})?\s*(?P<rest>.*)$", re.I)
_SAMPLE = re.compile(r"\b([A-Z]{1,3}-\d{3,8})\b")
_SKIP = re.compile(r"^(sample|date|lab|laboratory|report|page|test\s+(name|parameter)|parameter|nabl|reported|customer|ref)\b", re.I)
_DATE_ANY = r"\d{1,4}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{1,4}|\d{1,2}[\s/.\-]+[A-Za-z]{3}[a-z]*[\s/.\-,]+\d{2,4}"


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower()).replace("1", "l").replace("0", "o")


def _known_test(test: str, cfg: VisionConfig) -> bool:
    t = _squash(test)
    return any(_squash(k) in t for k in cfg.known_tests)


def _norm_unit(u: str | None) -> str | None:
    return re.sub(r"\s+", "", u) if u else None


def extract_lab_result(ocr: OCRResult, cfg: VisionConfig, today: date | None = None) -> ExtractionResult:
    skew: dict = {}
    rows = group_rows(ocr.lines, info=skew)
    res = ExtractionResult("lab_result", backend=ocr.backend, ocr_latency_ms=ocr.latency_ms)
    res.meta["skew_deg"] = skew["skew_deg"]
    header_sample = next(((m.group(1), r) for r in rows if (m := _SAMPLE.search(r.text))
                          and re.search(r"sample|id|code", r.text, re.I)), None)
    header_date = next(((m.group(0), r) for r in rows if (m := re.search(_DATE_ANY, r.text))
                        and re.search(r"date|reported|tested|analy", r.text, re.I)), None)
    res.fields["sample_id"] = (text_field("sample_id", header_sample[0], header_sample[1].confidence, cfg,
                                          cfg.sample_id_pattern, header_sample[1].bbox) if header_sample else missing("sample_id"))
    res.fields["date"] = missing("date")
    if header_date:
        res.fields["date"] = _date_field(header_date[0], header_date[1], cfg, today)
    parsed_rows: set[int] = set()
    for row in rows:
        text = row.text.strip()
        if _SKIP.match(text) and not _ROW_NUM.match(text):
            continue
        row_sample = _SAMPLE.search(text)
        body = text[row_sample.end():].strip(" |:-") if row_sample and row_sample.start() < 3 else text
        row_date = re.search(_DATE_ANY, body)
        if row_date:
            body = (body[:row_date.start()] + " " + body[row_date.end():]).strip()
        m = _ROW_NUM.match(body) or _ROW_QUAL.match(body)
        if not m:
            continue
        test = m.group("test").strip(" :-|")
        if len(test) < 2 or _SKIP.match(test):
            continue
        val = m.group("val").strip()
        out: dict[str, Field] = {}
        sid = row_sample.group(1) if row_sample else None
        out["sample_id"] = (text_field("sample_id", sid, row.confidence, cfg, cfg.sample_id_pattern, row.bbox)
                            if sid else _inherit(res.fields["sample_id"], "sample_id"))
        out["test"] = text_field("test", test, row.confidence, cfg, bbox=row.bbox)
        if not _known_test(test, cfg):
            out["test"].issues.append("unrecognised_test_name")
            recheck(out["test"], cfg)
        if re.match(r"[<>]?\s*[0-9]", val):
            neg = val[:1] if val[:1] in "<>" else ""
            out["result"] = numeric_field("result", val.lstrip("<> "), row.confidence, cfg, "lab_result_value", row.bbox)
            if neg and out["result"].value is not None:
                out["result"].issues.append(f"qualifier_{'less_than' if neg == '<' else 'greater_than'}")
                recheck(out["result"], cfg)
        else:
            out["result"] = text_field("result", val.lower(), row.confidence, cfg, bbox=row.bbox)
        unit = _norm_unit(m.group("unit"))
        out["unit"] = text_field("unit", unit, row.confidence, cfg, bbox=row.bbox) if unit else missing("unit")
        if isinstance(out["result"].value, float) and unit is None:
            out["unit"].issues.append("numeric_result_without_unit")
            recheck(out["unit"], cfg)
        rest = (m.group("rest") or "").strip(" |:-")
        out["method"] = text_field("method", rest, row.confidence, cfg, bbox=row.bbox) if rest else missing("method")
        if rest:  # free text (l/I/1 and O/0 are routinely swapped by OCR): a transcription, never verified
            out["method"].issues.append("free_text_unverified")
            recheck(out["method"], cfg)
        out["date"] = (_date_field(row_date.group(0), row, cfg, today) if row_date
                       else _inherit(res.fields["date"], "date"))
        res.rows.append(out)
        parsed_rows.add(id(row))
    stray = [r.text for r in rows if id(r) not in parsed_rows and any(ch.isdigit() for ch in r.text)
             and not _SAMPLE.search(r.text) and not re.search(_DATE_ANY, r.text)]
    if stray:
        res.warnings.append(f"{len(stray)} line(s) containing numbers were not read as test rows: "
                            + "; ".join(repr(x[:50]) for x in stray[:3]))
    if not res.rows:
        res.warnings.append("no test rows recognised")
    return res


def _date_field(raw: str, row, cfg: VisionConfig, today: date | None) -> Field:
    dt, issues = parse_date(raw, cfg.date_order, today, cfg.max_future_days)
    f = Field("date", dt.isoformat() if dt else None, raw, row.confidence, bbox=row.bbox, issues=list(issues))
    if dt is None:
        f.issues.append("unparseable_date")
    return recheck(f, cfg)


def _inherit(src: Field, name: str) -> Field:
    return Field(name, src.value, src.raw_text, src.confidence, src.status, list(src.issues), src.bbox) if src.value is not None else missing(name)
