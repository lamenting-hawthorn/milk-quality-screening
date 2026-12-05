"""Sample tube / bag label: sample ID from a barcode or QR (preferred, self-checking) and/or the printed text."""
from __future__ import annotations

import re

from ..barcode import CodeHit
from ..config import VisionConfig
from ..fields import ExtractionResult, Field, missing, recheck
from ..types import OCRResult

_LOOSE = re.compile(r"\b([A-Z]{1,3}\s?-\s?\d{3,8})\b")


def extract_label(ocr: OCRResult | None, codes: list[CodeHit], cfg: VisionConfig) -> ExtractionResult:
    res = ExtractionResult("label", backend=ocr.backend if ocr else "barcode",
                           ocr_latency_ms=ocr.latency_ms if ocr else 0.0)
    pat = re.compile(cfg.sample_id_pattern)
    barcode_val = None
    for c in codes:
        text = c.text.strip()
        if pat.match(text):
            barcode_val = Field("sample_id", text, text, 0.99, bbox=c.bbox)
            res.meta["code_format"] = c.format
            break
    if barcode_val is None and codes:
        res.warnings.append("a code was decoded but its text does not match the sample-ID pattern: "
                            + ", ".join(repr(c.text[:40]) for c in codes[:3]))
    text_val = None
    if ocr:
        for line in ocr.lines:
            m = _LOOSE.search(line.text.upper())
            if m:
                cand = re.sub(r"\s", "", m.group(1))
                if pat.match(cand):
                    text_val = Field("sample_id", cand, line.text, line.confidence, bbox=line.bbox)
                    break
    chosen = barcode_val or text_val
    if chosen is None:
        res.fields["sample_id"] = missing("sample_id")
        if codes:
            res.fields["sample_id"].issues.append("code_text_not_a_sample_id")
        return res
    if barcode_val and text_val and barcode_val.value != text_val.value:
        chosen.issues.append(f"barcode_text_mismatch: printed text reads {text_val.value}")
        res.warnings.append("barcode and printed label disagree; check the physical label")
    elif barcode_val and text_val:
        res.meta["barcode_and_text_agree"] = True
    if chosen is text_val and not barcode_val:
        chosen.issues.append("read_from_printed_text_only")  # no self-checking code: always a person's call
    res.fields["sample_id"] = recheck(chosen, cfg)
    return res
