"""Barcode / QR decoding with zxing-cpp (pip: zxing-cpp). Decoders validate their own check digits and error correction."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .imageio import load_image


@dataclass(frozen=True)
class CodeHit:
    text: str
    format: str
    bbox: tuple[float, float, float, float]

    def to_dict(self) -> dict:
        return {"text": self.text, "format": self.format, "bbox": [round(v, 1) for v in self.bbox]}


def decode_codes(image: Any, max_side: int = 2000) -> list[CodeHit]:
    try:
        import numpy as np
        import zxingcpp
    except ImportError as exc:
        raise ImportError('Barcode reading needs: pip install "milk-quality-screening[vision]"') from exc
    img = load_image(image, max_side)
    arr = np.asarray(img)
    hits: list[CodeHit] = []
    # zxing handles rotation; retry on a grayscale upscaled copy for small labels.
    for candidate in (arr, np.asarray(img.convert("L").resize((img.width * 2, img.height * 2)))):
        scale = candidate.shape[1] / img.width
        for r in zxingcpp.read_barcodes(candidate):
            p = r.position
            xs = [p.top_left.x, p.top_right.x, p.bottom_right.x, p.bottom_left.x]
            ys = [p.top_left.y, p.top_right.y, p.bottom_right.y, p.bottom_left.y]
            hits.append(CodeHit(r.text, str(r.format).split(".")[-1], (min(xs) / scale, min(ys) / scale,
                                                                        max(xs) / scale, max(ys) / scale)))
        if hits:
            break
    return hits
