"""Shared synthetic-image helpers: fonts and phone-photo degradations.

SYNTHETIC DATA DOES NOT VALIDATE REAL-WORLD ACCURACY. These images are clean renders plus simulated blur, noise,
rotation, perspective, lighting and glare. They exercise the pipeline and catch regressions; they do not
reproduce a real thermal printer, a real AMCU screen, real handwriting or real strip chemistry.
"""
from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

CONDITIONS: dict[str, dict] = {
    "clean": {},
    "rotate": {"rotate": 7.0},
    "perspective": {"perspective": 0.07},
    "blur": {"blur": 1.8},
    "noise": {"noise": 16.0},
    "lowlight": {"brightness": 0.42, "noise": 8.0},
    "glare": {"glare": 0.7},
    "blur_heavy": {"blur": 3.6},
    "jpeg": {"jpeg": 22},
    "field": {"rotate": 3.0, "perspective": 0.03, "blur": 1.0, "noise": 8.0, "brightness": 0.75, "jpeg": 50,
              "glare": 0.25, "cast": 0.06},
    "harsh": {"rotate": 9.0, "perspective": 0.07, "blur": 2.4, "noise": 22.0, "brightness": 0.45, "jpeg": 30,
              "glare": 0.55, "cast": 0.12},
}

_FONT_CANDIDATES = {
    "mono": ["DejaVuSansMono.ttf", "LiberationMono-Regular.ttf", "FreeMono.ttf"],
    "monobold": ["DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf", "FreeMonoBold.ttf"],
    "sans": ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "FreeSans.ttf"],
    "sansbold": ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "FreeSansBold.ttf"],
    "italic": ["DejaVuSans-Oblique.ttf", "LiberationSans-Italic.ttf", "FreeSansOblique.ttf"],
}
_SEARCH = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/freefont",
           "/usr/share/fonts/dejavu", "/Library/Fonts", "/System/Library/Fonts/Supplemental", "C:/Windows/Fonts"]


def _dirs() -> list[Path]:
    dirs = [Path(p) for p in _SEARCH]
    try:
        import matplotlib

        dirs.insert(0, Path(matplotlib.get_data_path()) / "fonts" / "ttf")
    except Exception:  # noqa: BLE001 - matplotlib is optional
        pass
    return dirs


def font(kind: str, size: int):
    for d in _dirs():
        for name in _FONT_CANDIDATES[kind]:
            p = d / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


def desk(size: tuple[int, int], rng: np.random.Generator) -> Image.Image:
    base = np.array([rng.integers(70, 140), rng.integers(60, 110), rng.integers(40, 90)], dtype=float)
    noise = rng.normal(0, 6, (size[1], size[0], 1))
    return Image.fromarray(np.clip(base + noise, 0, 255).astype(np.uint8), "RGB")


def place_on_desk(doc: Image.Image, rng: np.random.Generator, margin: float = 0.12) -> Image.Image:
    w, h = doc.size
    canvas = desk((int(w * (1 + margin * 2)), int(h * (1 + margin * 2))), rng)
    canvas.paste(doc, (int(w * margin), int(h * margin)))
    return canvas


def _persp_coeffs(src, dst):
    a = []
    for (x, y), (u, v) in zip(dst, src):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    b = [c for p in src for c in p]
    return np.linalg.solve(np.array(a, dtype=float), np.array(b, dtype=float)).tolist()


def degrade(img: Image.Image, cond: dict, rng: np.random.Generator) -> Image.Image:
    """Apply a phone-photo condition. Returns RGB. Geometry first, then light, then sensor, then JPEG."""
    img = img.convert("RGB")
    w, h = img.size
    fill = tuple(int(x) for x in np.asarray(img.getpixel((2, 2))))
    if cond.get("perspective"):
        j = cond["perspective"]
        dst = [(0, 0), (w, 0), (w, h), (0, h)]
        src = [(x + rng.uniform(-j, j) * w, y + rng.uniform(-j, j) * h) for x, y in dst]
        img = img.transform((w, h), Image.PERSPECTIVE, _persp_coeffs(src, dst), Image.BICUBIC, fillcolor=fill)
    if cond.get("rotate"):
        img = img.rotate(rng.uniform(-1, 1) * cond["rotate"], Image.BICUBIC, expand=False, fillcolor=fill)
    arr = np.asarray(img).astype(np.float32)
    # smooth lighting gradient (side light) for every degraded image
    if cond:
        yy, xx = np.mgrid[0:h, 0:w]
        ang = rng.uniform(0, 2 * math.pi)
        grad = (np.cos(ang) * (xx / w - 0.5) + np.sin(ang) * (yy / h - 0.5))
        arr *= (1 + 0.18 * grad)[..., None]
    if cond.get("cast"):  # warm / cool colour cast
        k = cond["cast"] * rng.choice([-1, 1])
        arr *= np.array([1 + k, 1, 1 - k], dtype=np.float32)
    if cond.get("glare"):
        yy, xx = np.mgrid[0:h, 0:w]
        cx, cy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
        r = rng.uniform(0.12, 0.22) * max(w, h)
        arr += 255 * cond["glare"] * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (r / 2) ** 2)))[..., None]
    if cond.get("brightness"):
        arr *= cond["brightness"]
    arr = np.clip(arr, 0, 255)
    img = Image.fromarray(arr.astype(np.uint8))
    if cond.get("blur"):
        img = img.filter(ImageFilter.GaussianBlur(cond["blur"]))
    if cond.get("noise"):
        a = np.asarray(img).astype(np.float32)
        a += rng.normal(0, cond["noise"], a.shape)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if cond.get("jpeg"):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=int(cond["jpeg"]))
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return img


def paper(size: tuple[int, int], rng: np.random.Generator, tint=(250, 248, 240)) -> Image.Image:
    arr = np.ones((size[1], size[0], 3), dtype=np.float32) * np.array(tint, dtype=np.float32)
    arr += rng.normal(0, 2.0, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def draw_text_jitter(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill, rng: np.random.Generator,
                     jitter: float = 2.0) -> None:
    """Per-glyph baseline/size wobble: a crude stand-in for handwriting. NOT real handwriting."""
    x, y = xy
    for ch in text:
        draw.text((x, y + rng.uniform(-jitter, jitter)), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + rng.uniform(-0.5, 1.5) * jitter / 2
