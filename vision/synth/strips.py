"""Render synthetic rapid-test strip photos (ivory strip, dark handle, reaction pads, optional reference card)."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..strips.color import lab_to_rgb, rgb_to_lab
from ..strips.kit import Kit
from .common import paper
from .documents import Sample

# Strip-specific conditions on top of common.CONDITIONS (``no_card`` is read by the renderer, not by degrade()).
STRIP_CONDITIONS: dict[str, dict] = {
    "no_card": {"no_card": True, "cast": 0.0},
    "overexposed": {"brightness": 1.7, "glare": 0.3},
    "colorcast": {"cast": 0.12},
    "colorcast_no_card": {"cast": 0.12, "no_card": True},
    "dim": {"brightness": 0.65, "noise": 6.0},
    # White-on-white is the hard localisation case (ivory strip on a white table): expected to fail often.
    "white_bg": {"bg": "white"},
}
BACKGROUNDS = {"grey": (150, 150, 152), "white": (247, 247, 245)}


def _pad_lab(kit: Kit, test: str, label: str, rng: np.random.Generator) -> tuple[np.ndarray, float]:
    ref = kit.tests[test]
    if label == "negative":
        t = rng.uniform(-0.05, 0.18)
    elif label == "positive":
        t = rng.uniform(0.82, 1.1)
    else:  # borderline: truly in-between; the right answer is "unclear"
        t = rng.uniform(0.4, 0.6)
    lab = ref.negative + t * (ref.positive - ref.negative) + rng.normal(0, 1.2, 3)
    return lab, float(t)


def make_strip(rng: np.random.Generator, kit: Kit, analyte: str | None = None, labels: dict[str, str] | None = None,
               with_card: bool = True, control_ok: bool = True, size: tuple[int, int] = (1200, 900),
               bg: str = "grey") -> Sample:
    """``labels``: test -> "positive" | "negative" | "borderline" (random if omitted)."""
    w, h = size
    img = paper(size, rng, BACKGROUNDS[bg])
    L = 780
    W = int(L / kit.aspect)
    strip = Image.new("RGBA", (L, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(strip)
    d.rounded_rectangle([0, 0, L - 1, W - 1], radius=W // 5, fill=(212, 209, 200, 255), outline=(190, 187, 180, 255), width=2)
    hw = int(kit.handle_frac * L)
    d.rounded_rectangle([0, 0, hw, W - 1], radius=W // 5, fill=(128, 128, 134, 255))
    for i in range(3):
        d.line([(10 + i * 14, 8), (10 + i * 14, W - 9)], fill=(90, 90, 96, 255), width=3)
    truth_tests: dict[str, str] = {}
    t_values: dict[str, float] = {}
    for z in kit.zones:
        cx, cy, r = z.pos * L, W / 2, z.radius * W
        if z.role == "control":
            lab = kit.control + rng.normal(0, 1.0, 3) if control_ok else np.array([40.0, 30.0, 30.0])
        else:
            test = z.test or analyte or "urea"
            label = (labels or {}).get(test) or str(rng.choice(["positive", "negative"]))
            lab, t = _pad_lab(kit, test, label, rng)
            truth_tests[test] = label
            t_values[test] = round(t, 3)
        rgb = tuple(int(v) for v in lab_to_rgb(lab))
        d.ellipse([cx - r * 1.12, cy - r * 1.12, cx + r * 1.12, cy + r * 1.12], fill=(190, 187, 180, 255))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgb + (255,))
    if rng.random() < 0.5:  # strip photographed handle-right sometimes
        strip = strip.rotate(180)
    angle = float(rng.uniform(-12, 12))
    strip = strip.rotate(angle, Image.BICUBIC, expand=True)
    shadow = Image.new("RGBA", strip.size, (0, 0, 0, 0))
    shadow.putalpha(strip.getchannel("A").point(lambda a: int(a * 0.25)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    sx, sy = int(w * 0.5 - strip.width / 2 + rng.uniform(-30, 30)), int(h * 0.38 - strip.height / 2 + rng.uniform(-30, 30))
    img.paste(shadow, (sx + 6, sy + 8), shadow)
    img.paste(strip, (sx, sy), strip)
    card_found = False
    if with_card and kit.card:
        cl = 330
        cw = int(cl / kit.card["aspect"])
        card = Image.new("RGBA", (cl, cw), (14, 14, 14, 255))
        cd = ImageDraw.Draw(card)
        for p in kit.card["patches"]:
            s = kit.card.get("patch_size", 0.55) * cw / 2 * 1.35
            cx = p["pos"] * cl
            cd.rectangle([cx - s, cw / 2 - s, cx + s, cw / 2 + s], fill=tuple(p["srgb"]) + (255,))
        card = card.rotate(float(rng.uniform(-10, 10)) + (180 if rng.random() < 0.3 else 0), Image.BICUBIC, expand=True)
        img.paste(card, (int(w * 0.1 + rng.uniform(0, 40)), int(h * 0.68 + rng.uniform(-10, 40))), card)
        card_found = True
    truth = {"kit_id": kit.kit_id, "tests": truth_tests, "t": t_values, "control_ok": control_ok, "analyte": analyte}
    return Sample(img, truth, "strip", {"with_card": card_found, "patch_rgb_check": bool(rgb_to_lab(np.array([1, 1, 1])).size)})
