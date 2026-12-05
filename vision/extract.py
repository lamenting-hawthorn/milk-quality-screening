"""Entry point: image + document type + OCR backend -> ExtractionResult (a proposal for a person to confirm)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .backends.base import OCRBackend
from .config import VisionConfig
from .documents.lab_result import extract_lab_result
from .documents.label import extract_label
from .documents.receipt import extract_receipt
from .documents.register import extract_register
from .fields import ExtractionResult
from .types import OCRResult

DOC_TYPES = ("receipt", "register", "lab_result", "label")

_HINTS = {
    "lab_result": re.compile(r"\b(result|method|unit|nabl|laborator|test\s*report|parameter|mg\s*/\s*100|ppm|detected)\b", re.I),
    "register": re.compile(r"\b(register|sr\.?\s*no|s\.?\s*no|page)\b", re.I),
    "receipt": re.compile(r"\b(amount|amt|rate|total|receipt|shift|slip)\b", re.I),
}


def classify_document(ocr: OCRResult) -> str:
    """Cheap keyword/structure guess used when the caller does not say what the photo is. Callers should prefer
    to state the document type; a wrong guess is still only a proposal that a person confirms."""
    text = ocr.text()
    scores = {k: len(p.findall(text)) for k, p in _HINTS.items()}
    # register: many rows that each carry >= 3 numbers
    from .parsing import group_rows, number_tokens

    numeric_rows = sum(1 for r in group_rows(ocr.lines) if len(number_tokens(r)) >= 3)
    scores["register"] += 2 * max(0, numeric_rows - 2)
    if re.search(r"\bS-\d{3,}\b", text) and len(ocr.lines) <= 4 and not scores["receipt"]:
        return "label"
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "receipt"


def extract_document(image: Any, doc_type: str = "auto", backend: OCRBackend | None = None,
                     config: VisionConfig | None = None, today: date | None = None) -> ExtractionResult:
    """``doc_type``: receipt | register | lab_result | label | auto. Label reading works without an OCR backend
    (barcode/QR only). Never raises on a bad read: unreadable fields come back as ``missing`` / ``review``."""
    cfg = config or VisionConfig()
    if backend is not None:
        cfg = cfg.for_backend(backend.name)
    if doc_type not in (*DOC_TYPES, "auto"):
        raise ValueError(f"doc_type must be one of {DOC_TYPES + ('auto',)}")
    if doc_type == "label":
        codes = []
        try:
            from .barcode import decode_codes

            codes = decode_codes(image)
        except ImportError:
            if backend is None:
                raise
        ocr = backend.read(image) if backend is not None else None
        res = extract_label(ocr, codes, cfg)
        res.meta["codes"] = [c.to_dict() for c in codes]
        return res
    if backend is None:
        raise ValueError("an OCR backend is required for this document type")
    ocr = backend.read(image)
    if doc_type == "auto":
        doc_type = classify_document(ocr)
        if doc_type == "label":
            return extract_document(image, "label", backend, cfg, today)
    fn = {"receipt": extract_receipt, "register": extract_register, "lab_result": extract_lab_result}[doc_type]
    res = fn(ocr, cfg, today)
    res.meta["image_size"] = [ocr.width, ocr.height]
    res.meta["ocr_lines"] = len(ocr.lines)
    if not ocr.lines:
        res.warnings.append("no text found in the photo: retake it flat, in good light, filling the frame")
    return res
