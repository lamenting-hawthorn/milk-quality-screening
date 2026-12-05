"""Cactus Compute Mirage: ~51 M-parameter on-device vision model (2-bit ``mirage.cact``, ~22 MB).

How it is really run (verified, see docs/vision.md): ``pip install cactus-compute`` gives ``cactus.Mirage``, a ctypes
binding over the Cactus C engine (``libcactus.so``, downloaded and SHA-256 pinned on first use). ``Mirage.describe(image,
sections=["text"], fields=["bbox", "score"])`` returns ``{"text": [{"string", "bbox", "score"}, ...], ...}`` with boxes
on a 0..1000 scale relative to the image. ``Mirage.extract(image, form)`` fills choice / bounded-integer / string fields.

Honest limits: the reader covers Latin script only (ASCII + Latin-1/Extended-A), so Hindi/Gujarati text is not read;
``score`` is a *detection* score, not a per-character recognition confidence; Mirage returns line-level strings.
"""
from __future__ import annotations

import os
import time
from typing import Any

from ..imageio import load_image
from ..types import OCRLine, OCRResult

SCALE = 1000.0  # Mirage boxes: 0..1000 relative to image width/height


class MirageBackend:
    name = "mirage"

    # Mirage decodes at most ~32 text regions per pass (config.json "regions": 32). Dense pages (registers) are
    # therefore re-read in overlapping horizontal bands when a pass comes back full.
    FULL_PASS = 28

    def __init__(self, weights: str | os.PathLike | None = None, *, model: Any | None = None, text_conf: float | None = None,
                 max_text_lines: int = 64, max_side: int = 1600, telemetry: bool = False, band: bool = True):
        """``weights``: local ``mirage.cact`` (else the pinned HF download, or env CACTUS_MIRAGE_WEIGHTS).
        ``model``: inject a ``cactus.Mirage``-like object (tests). ``telemetry=False`` sets CACTUS_TELEMETRY=0."""
        self.weights = weights
        self._model = model
        self.text_conf = text_conf
        self.max_text_lines = max_text_lines
        self.max_side = max_side
        self.band = band
        if not telemetry:
            os.environ.setdefault("CACTUS_TELEMETRY", "0")  # field data must not phone home

    def _get(self):
        if self._model is None:
            try:
                import cactus
            except ImportError as exc:
                raise ImportError('Mirage backend needs: pip install "milk-quality-screening[vision-mirage]"') from exc
            self._model = cactus.Mirage(weights=self.weights)
        return self._model

    def _describe(self, img) -> list[OCRLine]:
        opts: dict[str, Any] = {"sections": ["text"], "fields": ["bbox", "score"], "max_text_lines": self.max_text_lines}
        if self.text_conf is not None:
            opts["text_conf"] = self.text_conf
        return self._lines(self._get().describe(img, **opts), img.width, img.height)

    def read(self, image: Any) -> OCRResult:
        img = load_image(image, self.max_side)
        t0 = time.perf_counter()
        lines = self._describe(img)
        banded = False
        if self.band and len(lines) >= self.FULL_PASS:
            lines, banded = self._read_bands(img), True
        ms = (time.perf_counter() - t0) * 1000
        return OCRResult(sorted(lines, key=lambda line: (line.cy, line.cx)), img.width, img.height, self.name, ms,
                         {"model": "Cactus-Compute/mirage (2-bit .cact)", "confidence": "text detection score",
                          "scripts": "Latin only", "banded": banded})

    def _read_bands(self, img) -> list[OCRLine]:
        w, h = img.size
        band_h = max(int(0.3 * w), 200)
        overlap = min(80, band_h // 3)
        lines: list[OCRLine] = []
        y = 0
        while y < h:
            y1 = min(h, y + band_h)
            crop = img.crop((0, y, w, y1))
            for line in self._describe(crop):
                x0, ly0, x1, ly1 = line.bbox
                cut_top = y > 0 and ly0 < 3
                cut_bottom = y1 < h and ly1 > (y1 - y) - 3
                if cut_top or cut_bottom:  # clipped by the band edge; the neighbouring band sees it whole
                    continue
                lines.append(OCRLine(line.text, (x0, ly0 + y, x1, ly1 + y), line.confidence))
            if y1 >= h:
                break
            y = y1 - overlap
        return _dedupe(lines)

    @staticmethod
    def _lines(out: dict, w: int, h: int) -> list[OCRLine]:
        lines = []
        for t in out.get("text") or []:
            s = str(t.get("string", "")).strip()
            bb = t.get("bbox")
            if not s or not bb or len(bb) != 4:
                continue
            x0, y0, x1, y1 = bb
            lines.append(OCRLine(s, (x0 / SCALE * w, y0 / SCALE * h, x1 / SCALE * w, y1 / SCALE * h),
                                 float(t.get("score", 0.0))))
        lines.sort(key=lambda line: (line.cy, line.cx))
        return lines

    def classify(self, image: Any, labels: list[str]) -> dict:
        """Pick one of ``labels`` with Mirage's form head (e.g. which document type is this). Returns the raw form dict."""
        img = load_image(image, self.max_side)
        return self._get().extract(img, {"document": {"enum": labels}})["form"]


def _iou(a, b) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _dedupe(lines: list[OCRLine]) -> list[OCRLine]:
    kept: list[OCRLine] = []
    for line in sorted(lines, key=lambda x: -x.confidence):
        if all(_iou(line.bbox, k.bbox) < 0.4 for k in kept):
            kept.append(line)
    return kept
