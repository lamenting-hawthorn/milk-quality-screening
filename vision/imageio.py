"""Image loading shared by every backend: bytes/path/PIL/ndarray in, bounded RGB PIL image out."""
from __future__ import annotations

import io
import os
from typing import Any

MAX_PIXELS = 50_000_000  # refuse decompression bombs; a 12 MP phone photo is ~12 M


def load_image(image: Any, max_side: int | None = None):
    """Return an RGB ``PIL.Image`` with EXIF rotation applied, optionally downscaled so max(w, h) <= max_side."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover - exercised only without Pillow
        raise ImportError('Image input needs Pillow: pip install "milk-quality-screening[vision]"') from exc

    if isinstance(image, Image.Image):
        img = image
    elif isinstance(image, (bytes, bytearray, memoryview)):
        img = Image.open(io.BytesIO(bytes(image)))
    elif hasattr(image, "shape") and hasattr(image, "dtype"):
        img = Image.fromarray(image)
    else:
        img = Image.open(os.fspath(image))
    if img.width * img.height > MAX_PIXELS:
        raise ValueError(f"image too large ({img.width}x{img.height}); limit is {MAX_PIXELS} pixels")
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max_side and max(img.size) > max_side:
        k = max_side / max(img.size)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    return img
