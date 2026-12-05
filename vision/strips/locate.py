"""Find the strip (and optional reference card) in a photo and rectify them. Needs OpenCV."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .kit import Kit


def _cv2():
    try:
        import cv2
    except ImportError as exc:
        raise ImportError('Strip reading needs OpenCV: pip install "milk-quality-screening[vision]"') from exc
    return cv2


MASK_DE = 4.5  # CIELAB distance from the local background that counts as 'object'


@dataclass
class Found:
    box: np.ndarray  # 4x2 float32, ordered so box[0]->box[1] is the long edge
    long_px: float
    short_px: float
    area: float


def _ordered(rect, cv2) -> np.ndarray:
    pts = cv2.boxPoints(rect).astype(np.float32)
    if np.linalg.norm(pts[1] - pts[0]) < np.linalg.norm(pts[2] - pts[1]):
        pts = np.roll(pts, -1, axis=0)
    return pts


def _contour_candidates(mask: np.ndarray, s: float, min_area: float, cv2, min_fill: float) -> list[Found]:
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        rect = cv2.minAreaRect(c)
        (rw, rh) = rect[1]
        if min(rw, rh) < 4:
            continue
        fill = area / max(1.0, rw * rh)
        if fill < min_fill:
            continue
        out.append(Found(_ordered(rect, cv2) / s, max(rw, rh) / s, min(rw, rh) / s, area / (s * s)))
    return out


def foreground_candidates(rgb: np.ndarray, min_area_frac: float = 0.004) -> list[Found]:
    """Objects that stand out from the background: strip, card, shadows. Two independent cues are merged because
    each fails somewhere: (1) colour distance from a median-blurred background (breaks when a glare halo touches the
    strip), (2) closed outlines from a Canny edge map (breaks on white-on-white). Duplicates are harmless."""
    cv2 = _cv2()
    h, w = rgb.shape[:2]
    s = 480.0 / max(h, w)
    small = cv2.resize(rgb, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    s = small.shape[1] / w
    small = cv2.GaussianBlur(small, (0, 0), 1.6)  # sensor noise would otherwise speckle the mask
    min_area = min_area_frac * small.shape[0] * small.shape[1]
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB)
    k = int(0.45 * min(small.shape[:2])) | 1
    bg = cv2.medianBlur(lab, min(k, 255))
    d = lab.astype(np.float32) - bg.astype(np.float32)
    d[..., 0] *= 100 / 255
    de = np.sqrt((d ** 2).sum(-1))
    mask = (de > MASK_DE).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    out = _contour_candidates(mask, s, min_area, cv2, 0.7)
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 10, 30)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8))
    out += _contour_candidates(edges, s, min_area, cv2, 0.7)
    return out


def pick_strip(cands: list[Found], kit: Kit) -> Found | None:
    """Best elongated candidate; among near-duplicates (colour mask vs outline, shadow halo) prefer the tighter box."""
    ok = [c for c in cands if 3 <= c.long_px / c.short_px and 0.6 * kit.aspect <= c.long_px / c.short_px <= 1.6 * kit.aspect]
    if not ok:
        return None
    score = {id(c): c.area * (1.0 - abs(np.log(c.long_px / c.short_px / kit.aspect))) for c in ok}
    top = max(score.values())
    return min((c for c in ok if score[id(c)] >= 0.75 * top), key=lambda c: c.area)


def pick_card(cands: list[Found], kit: Kit, exclude: Found | None) -> Found | None:
    if not kit.card:
        return None
    target = kit.card["aspect"]
    best, best_score = None, 0.0
    for c in cands:
        if exclude is not None and c is exclude:
            continue
        asp = c.long_px / c.short_px
        if abs(asp - target) / target > 0.3:
            continue
        if c.area > best_score:
            best, best_score = c, c.area
    return best


def rectify(rgb: np.ndarray, found: Found, length: int, width: int) -> np.ndarray:
    cv2 = _cv2()
    dst = np.array([[0, 0], [length, 0], [length, width], [0, width]], np.float32)
    m = cv2.getPerspectiveTransform(found.box.astype(np.float32), dst)
    return cv2.warpPerspective(rgb, m, (length, width), flags=cv2.INTER_AREA if length < found.long_px else cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_REPLICATE)
