"""White balance / exposure correction from a printed reference card (grey ramp) in the same frame.

Model: for each linear-light RGB channel, observed = gain * true + offset, fitted by least squares over the card's
grey patches. It corrects colour cast and exposure level, not glare, blur or sensor noise. The nominal patch values must
be those of the PRINTED card (measure them), see docs/vision.md.
"""
from __future__ import annotations

import numpy as np

from .color import linear_to_srgb, srgb_to_linear
from .kit import Kit
from .locate import Found, _cv2, rectify


def sample_card(rgb: np.ndarray, card: Found, kit: Kit) -> np.ndarray | None:
    """Median sRGB of each patch (n x 3), or None if the object does not look like the card."""
    spec = kit.card
    length = int(min(480, card.long_px))
    width = max(8, int(length / spec["aspect"]))
    crop = rectify(rgb, card, length, width)
    size = spec.get("patch_size", 0.5)
    obs = []
    for p in spec["patches"]:
        cx, cy = p["pos"] * length, width / 2
        r = size * width / 2
        patch = crop[int(max(0, cy - r)):int(cy + r), int(max(0, cx - r)):int(cx + r)].reshape(-1, 3)
        if patch.size == 0:
            return None
        obs.append(np.median(patch, axis=0))
    obs = np.array(obs, float)
    nominal_l = np.array([np.mean(p["srgb"]) for p in spec["patches"]])
    obs_l = obs.mean(axis=1)
    # Card may be photographed upside down: the patch order is then reversed.
    if np.corrcoef(nominal_l, obs_l)[0, 1] < 0:
        obs = obs[::-1]
        obs_l = obs_l[::-1]
    if np.corrcoef(nominal_l, obs_l)[0, 1] < 0.97 or np.ptp(obs_l) < 40:
        return None  # not a grey ramp: wrong object
    return obs


def fit(observed_srgb: np.ndarray, kit: Kit) -> tuple[np.ndarray, np.ndarray] | None:
    nominal = np.array([p["srgb"] for p in kit.card["patches"]], float)
    x = srgb_to_linear(nominal / 255.0)
    y = srgb_to_linear(observed_srgb / 255.0)
    gains, offsets = np.zeros(3), np.zeros(3)
    for c in range(3):
        a = np.stack([x[:, c], np.ones(len(x))], axis=1)
        sol, *_ = np.linalg.lstsq(a, y[:, c], rcond=None)
        gains[c], offsets[c] = sol
    if np.any(gains < 0.05) or np.any(gains > 6):
        return None
    return gains, offsets


def apply(rgb: np.ndarray, gains: np.ndarray, offsets: np.ndarray) -> np.ndarray:
    lin = srgb_to_linear(rgb.astype(np.float64) / 255.0)
    corrected = (lin - offsets) / gains
    return (linear_to_srgb(corrected) * 255.0).clip(0, 255).astype(np.uint8)


__all__ = ["sample_card", "fit", "apply", "_cv2"]
