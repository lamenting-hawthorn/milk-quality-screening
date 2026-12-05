"""Rapid-test strip reader: photo -> per-test positive / negative / unclear with confidence and reasons.

SCREENING AID ONLY. Thresholds in the bundled kit profiles are placeholders. Every kit must be calibrated against the
accredited lab in experiment M3 before its readings are trusted; a positive never proves adulteration or intent.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..imageio import load_image
from . import classify as cls
from . import locate, whitebalance
from .color import delta_e2000, rgb_to_lab
from .kit import Kit, load_kit
from .quality import Quality, assess

DISCLAIMER = ("Proposed reading from a photo, for a person to confirm. A rapid-test strip is a screening aid: any positive "
              "or unclear result is confirmed by an accredited laboratory, and a positive never proves intent or fraud. "
              "Colour thresholds are per kit and must be calibrated against the lab (experiment M3).")


@dataclass
class StripReading:
    kit_id: str
    calibrated: bool
    status: str  # "read" | "strip_not_found"
    zones: list[cls.ZoneResult] = field(default_factory=list)
    quality: Quality = field(default_factory=Quality)
    control: dict | None = None
    latency_ms: float = 0.0
    notes: list[str] = field(default_factory=list)

    def result_for(self, test: str) -> cls.ZoneResult | None:
        return next((z for z in self.zones if z.test == test), None)

    def to_dict(self) -> dict:
        from .. import SCHEMA_VERSION

        return {"schema_version": SCHEMA_VERSION, "kind": "strip_reading", "status": self.status, "kit_id": self.kit_id,
                "calibrated": self.calibrated, "requires_confirmation": True, "disclaimer": DISCLAIMER,
                "tests": [z.to_dict() for z in self.zones], "control": self.control, "quality": self.quality.to_dict(),
                "notes": list(self.notes), "latency_ms": round(self.latency_ms, 1)}


def _body_mask(width: int, length: int, kit: Kit) -> np.ndarray:
    m = np.ones((width, length), bool)
    yy, xx = np.mgrid[0:width, 0:length]
    m[:, : int(kit.handle_frac * length)] = False
    for z in kit.zones:
        m &= (xx - z.pos * length) ** 2 + (yy - width / 2) ** 2 > (1.4 * z.radius * width) ** 2
    m[: int(0.15 * width)] = False
    m[int(0.85 * width):] = False
    return m


def _sharpness(gray: np.ndarray) -> float:
    cv2 = locate._cv2()
    g = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 1.0)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3) / 8
    mag = np.hypot(gx, gy)
    contrast = float(np.percentile(g, 98) - np.percentile(g, 2))
    return float(np.percentile(mag, 98) / contrast) if contrast > 1e-6 else 0.0


def _zone_lab(crop: np.ndarray, z, width: int, length: int) -> tuple[np.ndarray, float, float]:
    """Median Lab of the central part of a zone, spread between 5 sub-regions, and the saturated-pixel fraction."""
    cx, cy, r = z.pos * length, width / 2, 0.5 * z.radius * width
    yy, xx = np.mgrid[0:width, 0:length]
    inside = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    px = crop[inside].astype(np.float64)
    sat = float(np.mean(px.min(axis=1) >= 250)) if len(px) else 1.0
    px = px[~(px.min(axis=1) >= 250)] if len(px) else px
    if len(px) < 20:
        return np.array([100.0, 0, 0]), 99.0, sat
    lab = np.median(rgb_to_lab(px), axis=0)
    blocks = []
    ang = np.arctan2(yy - cy, xx - cx)
    rad = np.hypot(yy - cy, xx - cx)
    # sub-blocks: 4 quadrants + centre disc
    sel = [inside & (rad < r / 2)] + [inside & (rad >= r / 2) & (ang >= a0) & (ang < a0 + np.pi / 2)
                                      for a0 in (-np.pi, -np.pi / 2, 0, np.pi / 2)]
    for s in sel:
        p = crop[s]
        p = p[~(p.min(axis=1) >= 250)] if len(p) else p
        if len(p) >= 8:
            blocks.append(np.median(rgb_to_lab(p.astype(np.float64)), axis=0))
    spread = 0.0
    if len(blocks) >= 2:
        spread = float(max(delta_e2000(a, b) for i, a in enumerate(blocks) for b in blocks[i + 1:]))
    return lab, spread, sat


def read_strip(image: Any, kit: Kit | str = "demo_panel6", analyte: str | None = None, max_side: int = 1800) -> StripReading:
    """Read one photo. ``analyte`` names the test for single-pad kits. Never raises on a bad photo: it returns
    ``status="strip_not_found"`` or per-test "unclear" with reasons."""
    t0 = time.perf_counter()
    kit = load_kit(kit) if isinstance(kit, str) else kit
    reading = StripReading(kit.kit_id, kit.calibrated, "read")
    if not kit.calibrated:
        reading.notes.append("kit profile is NOT calibrated against the lab: placeholder colours, demonstration only")
    rgb = np.asarray(load_image(image, max_side))
    cands = locate.foreground_candidates(rgb)
    strip = locate.pick_strip(cands, kit)
    if strip is None:
        reading.status = "strip_not_found"
        reading.notes.append("could not find a strip: place it on a plain light background, fully in frame")
        reading.latency_ms = (time.perf_counter() - t0) * 1000
        return reading
    q = reading.quality
    q.strip_px = int(strip.long_px)
    length = int(min(900, strip.long_px))
    width = max(16, int(length / kit.aspect))
    crop = locate.rectify(rgb, strip, length, width)

    # orientation: the handle end carries darker print
    hw = max(2, int(kit.handle_frac * length))
    left, right = crop[:, :hw].mean(), crop[:, -hw:].mean()
    handle_is_left = left < right
    q.orientation_contrast = float(abs(left - right) * 100 / 255)
    if handle_is_left != (kit.handle_side == "left"):
        crop = crop[::-1, ::-1].copy()

    raw_body = crop[_body_mask(width, length, kit)].astype(np.float64)
    q.median_l = float(np.median(rgb_to_lab(raw_body)[:, 0]))  # exposure is judged BEFORE any correction
    q.clipped_frac = float(np.mean((raw_body.max(axis=1) >= 252) | (raw_body.max(axis=1) <= 3)))

    # white balance from the card, if there is one
    wb_factor = 0.85
    card = locate.pick_card(cands, kit, strip)
    if card is not None:
        obs = whitebalance.sample_card(rgb, card, kit)
        fit = whitebalance.fit(obs, kit) if obs is not None else None
        if fit is not None:
            crop = whitebalance.apply(crop, *fit)
            q.white_balance, wb_factor = "card", 1.0
            reading.notes.append("white balance corrected using the reference card")
    if q.white_balance != "card":
        reading.notes.append("no reference card found: colours are uncorrected, confidence reduced")

    body = _body_mask(width, length, kit)
    q.glare_frac = float(np.mean(crop[body].min(axis=1) >= 250))
    gray = crop.astype(np.float32).mean(axis=2)
    q.sharpness = _sharpness(gray)
    assess(q, kit.thresholds, kit.require_card)
    problems = list(q.problems)

    # control zone (single-test kits): it must look like the kit's control colour or the strip is invalid
    ctrl_bad = False
    for z in kit.zones:
        if z.role == "control" and kit.control is not None:
            lab, spread, sat = _zone_lab(crop, z, width, length)
            de = float(delta_e2000(lab, kit.control))
            ctrl_bad = de > kit.control_max_delta_e
            reading.control = {"zone": z.id, "lab": [round(float(v), 2) for v in lab], "delta_e": round(de, 2),
                               "valid": not ctrl_bad}
    if ctrl_bad:
        problems.append("control_zone_failed: strip invalid (not enough sample, expired or damaged)")

    for z in kit.test_zones():
        test = z.test or analyte
        if test is None:
            raise ValueError("this kit has a single unnamed test zone: pass analyte=")
        ref = kit.tests.get(test)
        if ref is None:
            reading.notes.append(f"kit has no reference colours for {test}")
            continue
        lab, spread, sat = _zone_lab(crop, z, width, length)
        zp = list(problems)
        if sat > kit.thresholds["glare_max"] * 3:
            zp.append("glare_on_zone")
        reading.zones.append(cls.classify_zone(test, z.id, lab, spread, ref, kit.thresholds["zone_spread_max"], zp, wb_factor))
    reading.latency_ms = (time.perf_counter() - t0) * 1000
    return reading
