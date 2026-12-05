"""Image loading shared by every backend: bytes/path/PIL/ndarray in, bounded RGB PIL image out."""
from __future__ import annotations

import io
import os
from typing import Any

# Refuse decompression bombs: the header size is checked BEFORE the pixels are decoded. A 12 MP phone photo is ~12 M; 24 MP is
# the default ceiling (set VISION_MAX_PIXELS to change it). JPEGs are also decoded at reduced size when ``max_side`` is given.
MAX_PIXELS = int(os.environ.get("VISION_MAX_PIXELS", "24000000"))


def load_image(image: Any, max_side: int | None = None):
    """Return an RGB ``PIL.Image`` with EXIF rotation applied, optionally downscaled so max(w, h) <= max_side."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover - exercised only without Pillow
        raise ImportError('Image input needs Pillow: pip install "milk-quality-screening[vision]"') from exc

    if isinstance(image, Image.Image):
        img = image
    elif isinstance(image, (bytes, bytearray, memoryview)):
        img = _open(Image, io.BytesIO(bytes(image)))
    elif hasattr(image, "shape") and hasattr(image, "dtype"):
        img = Image.fromarray(image)
    else:
        img = _open(Image, os.fspath(image))
    if img.width * img.height > MAX_PIXELS:
        raise ValueError(f"image too large ({img.width}x{img.height}); limit is {MAX_PIXELS} pixels")
    if max_side and getattr(img, "format", None) == "JPEG":
        img.draft("RGB", (max_side, max_side))  # libjpeg decodes at 1/2, 1/4 or 1/8 size: far less memory and time
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max_side and max(img.size) > max_side:
        k = max_side / max(img.size)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    return img


def _open(Image, source):
    try:
        return Image.open(source)
    except Image.DecompressionBombError as exc:  # PIL's own guard (about 2x its default 89 MP) -> same error as ours
        raise ValueError(f"image too large; limit is {MAX_PIXELS} pixels") from exc
