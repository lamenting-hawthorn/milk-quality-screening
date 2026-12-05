"""Photo-quality gates for strip reading. Bad photos must produce "unclear", never a confident guess."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Quality:
    sharpness: float = 0.0  # normalised edge steepness (1/px) on the rectified strip; higher = sharper
    glare_frac: float = 0.0  # fraction of near-white saturated pixels on the strip body
    median_l: float = 0.0  # median CIELAB L of the strip body (exposure)
    clipped_frac: float = 0.0
    strip_px: int = 0  # long side of the strip in the photo
    white_balance: str = "none"  # "card" | "none"
    orientation_contrast: float = 0.0
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in self.__dict__.items() if k != "problems"}
        d["problems"] = list(self.problems)
        return d


def assess(q: Quality, th: dict, require_card: bool = False) -> Quality:
    if q.strip_px < th["min_strip_px"]:
        q.problems.append("strip_too_small: move closer (strip should span most of the frame)")
    if q.sharpness < th["sharpness_min"]:
        q.problems.append("blurry: hold steady or use a tripod")
    if q.glare_frac > th["glare_max"]:
        q.problems.append("glare: avoid flash and direct reflections")
    if q.median_l < th["dark_max_l"]:
        q.problems.append("underexposed: add light")
    if q.median_l > th["bright_min_l"] or q.clipped_frac > 0.2:
        q.problems.append("overexposed: reduce light")
    if q.orientation_contrast < th["handle_contrast_min"]:
        q.problems.append("orientation_uncertain: handle end not distinguishable")
    if require_card and q.white_balance != "card":
        q.problems.append("reference_card_not_found")
    return q
