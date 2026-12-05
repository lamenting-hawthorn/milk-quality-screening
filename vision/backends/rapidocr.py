"""CPU fallback OCR: RapidOCR = PaddleOCR's PP-OCR detection+recognition models run through ONNX Runtime.

No PaddlePaddle runtime needed; models are bundled in the wheel (no network at run time). Latin/digits are read
well; for Devanagari/Gujarati script pass a different recogniser (see docs/vision.md, limitations).
"""
from __future__ import annotations

import time
from typing import Any

import numpy as np

from ..imageio import load_image
from ..types import OCRLine, OCRResult


class RapidOCRBackend:
    name = "rapidocr"

    def __init__(self, engine: Any | None = None, max_side: int = 1600):
        self._engine = engine
        self.max_side = max_side

    def _get(self):
        if self._engine is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError as exc:
                raise ImportError('RapidOCR backend needs: pip install "milk-quality-screening[vision]"') from exc
            self._engine = RapidOCR()
        return self._engine

    def read(self, image: Any) -> OCRResult:
        img = load_image(image, self.max_side)
        arr = np.asarray(img)[:, :, ::-1]  # RapidOCR expects BGR
        t0 = time.perf_counter()
        result, _ = self._get()(arr)
        ms = (time.perf_counter() - t0) * 1000
        lines = []
        for box, text, conf in result or []:
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            lines.append(OCRLine(str(text), (min(xs), min(ys), max(xs), max(ys)), float(conf)))
        lines.sort(key=lambda line: (line.cy, line.cx))
        return OCRResult(lines, img.width, img.height, self.name, ms,
                         {"model": "PP-OCR (ONNX) via rapidocr-onnxruntime", "confidence": "recognition score"})
