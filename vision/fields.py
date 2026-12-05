"""Field-level result model. A Field is a PROPOSAL: value + raw OCR text + confidence + status + reasons.

status
  ok       parsed, plausible, confidence >= threshold. Still shown to the secretary for confirmation.
  review   a person must look: low confidence, implausible value, letter-for-digit correction, cross-check failed.
  missing  nothing found. value is None; never filled with a guess.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import VisionConfig
from .parsing import parse_numeric
from .types import Box

DISCLAIMER = ("Proposed values read from a photo. A person must confirm or correct every value before it is saved. "
              "Readings are screening aids; confirm any concern with an accredited laboratory.")


@dataclass
class Field:
    name: str
    value: Any = None
    raw_text: str | None = None
    confidence: float = 0.0
    status: str = "missing"
    issues: list[str] = field(default_factory=list)
    bbox: Box | None = None

    def to_dict(self) -> dict:
        return {"value": self.value, "raw_text": self.raw_text, "confidence": round(self.confidence, 3),
                "status": self.status, "issues": list(self.issues),
                "bbox": [round(v, 1) for v in self.bbox] if self.bbox else None}


def missing(name: str) -> Field:
    return Field(name=name, issues=["not_found"])


def _finish(f: Field, cfg: VisionConfig) -> Field:
    if f.value is None:
        f.status = "missing"
    elif f.issues or f.confidence < cfg.min_confidence:
        f.status = "review"
        if f.confidence < cfg.min_confidence and "low_confidence" not in f.issues:
            f.issues.append("low_confidence")
    else:
        f.status = "ok"
    return f


def numeric_field(name: str, raw: str | None, conf: float, cfg: VisionConfig, range_key: str | None = None,
                  bbox: Box | None = None) -> Field:
    """Parse ``raw`` as a number, range-check against cfg.ranges[range_key], and set status. Never rounds or 'fixes'."""
    if raw is None:
        return missing(name)
    f = Field(name=name, raw_text=raw, confidence=float(conf), bbox=bbox)
    value, subs, notes = parse_numeric(raw)
    f.issues.extend(notes)
    if raw.strip().endswith((".", ",")):
        f.issues.append("truncated_number: ends with a decimal point, digits may be missing")
    if value is None:
        f.issues.append("unparseable_number")
        return _finish(f, cfg)
    if subs:
        f.confidence *= cfg.confusable_penalty ** min(subs, 3)
        f.issues.append("letters_read_as_digits")
    f.value = value
    rng = cfg.rng(range_key or name)
    if rng and not rng[0] <= value <= rng[1]:
        f.issues.append(f"implausible: outside {rng[0]:g}..{rng[1]:g}")
        for k in (10, 100):  # hint only; the value is NOT changed
            if rng[0] <= value / k <= rng[1]:
                f.issues.append("possible_missing_decimal_point")
                break
    return _finish(f, cfg)


def text_field(name: str, raw: str | None, conf: float, cfg: VisionConfig, pattern: str | None = None,
               bbox: Box | None = None, value: Any = None) -> Field:
    import re

    if raw is None or raw == "":
        return missing(name)
    f = Field(name=name, value=raw if value is None else value, raw_text=raw, confidence=float(conf), bbox=bbox)
    if pattern and not re.match(pattern, str(f.value)):
        f.issues.append("format_mismatch")
    return _finish(f, cfg)


def recheck(f: Field, cfg: VisionConfig) -> Field:
    return _finish(f, cfg)


@dataclass
class ExtractionResult:
    doc_type: str
    fields: dict[str, Field] = field(default_factory=dict)
    rows: list[dict[str, Field]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    backend: str = ""
    ocr_latency_ms: float = 0.0
    meta: dict = field(default_factory=dict)

    @property
    def requires_confirmation(self) -> bool:
        return True  # by design, always

    def _all(self):
        for f in self.fields.values():
            yield None, f
        for i, row in enumerate(self.rows):
            for f in row.values():
                yield i, f

    def review_fields(self) -> list[str]:
        out = []
        for i, f in self._all():
            if f.status in ("review", "missing"):
                out.append(f.name if i is None else f"rows[{i}].{f.name}")
        return out

    def summary(self) -> dict:
        counts = {"ok": 0, "review": 0, "missing": 0}
        for _, f in self._all():
            counts[f.status] += 1
        return {**counts, "rows": len(self.rows), "needs_review": bool(counts["review"] or counts["missing"]
                                                                       or self.warnings)}

    def proposed(self) -> dict:
        """Plain values only (None where missing): what a form would be pre-filled with."""
        d: dict = {k: f.value for k, f in self.fields.items()}
        if self.rows:
            d["rows"] = [{k: f.value for k, f in row.items()} for row in self.rows]
        return d

    def to_dict(self) -> dict:
        from . import SCHEMA_VERSION

        d = {"schema_version": SCHEMA_VERSION, "doc_type": self.doc_type, "status": "proposed",
             "requires_confirmation": True, "disclaimer": DISCLAIMER, "backend": self.backend,
             "ocr_latency_ms": round(self.ocr_latency_ms, 1), "proposed": self.proposed(),
             "fields": {k: f.to_dict() for k, f in self.fields.items()},
             "summary": self.summary(), "review_fields": self.review_fields(), "warnings": list(self.warnings),
             "meta": self.meta}
        if self.rows:
            d["rows"] = [{k: f.to_dict() for k, f in row.items()} for row in self.rows]
        return d
