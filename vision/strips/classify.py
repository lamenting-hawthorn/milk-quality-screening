"""Per-zone classification in CIELAB: positive / negative / unclear, with a margin-based confidence."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .color import delta_e2000
from .kit import TestRef


@dataclass
class ZoneResult:
    test: str
    zone_id: str
    result: str  # positive | negative | unclear
    confidence: float
    lab: tuple[float, float, float]
    de_negative: float
    de_positive: float
    spread: float
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"test": self.test, "zone": self.zone_id, "result": self.result, "confidence": round(self.confidence, 3),
                "lab": [round(v, 2) for v in self.lab], "delta_e_negative": round(self.de_negative, 2),
                "delta_e_positive": round(self.de_positive, 2), "zone_spread": round(self.spread, 2), "reasons": list(self.reasons)}


def classify_zone(test: str, zone_id: str, lab: np.ndarray, spread: float, ref: TestRef, zone_spread_max: float,
                  quality_problems: list[str], wb_factor: float = 1.0) -> ZoneResult:
    dn = float(delta_e2000(lab, ref.negative))
    dp = float(delta_e2000(lab, ref.positive))
    reasons: list[str] = []
    margin = abs(dp - dn) / (dp + dn) if (dp + dn) > 1e-9 else 0.0
    guess = "negative" if dn < dp else "positive"
    if min(dn, dp) > ref.max_delta_e:
        reasons.append(f"colour_off_scale: {min(dn, dp):.1f} dE from the nearest reference (limit {ref.max_delta_e:g})")
    if margin < ref.margin:
        reasons.append(f"between_references: separation {margin:.2f} < {ref.margin:g}")
    if spread > zone_spread_max:
        reasons.append(f"zone_not_uniform: spread {spread:.1f} > {zone_spread_max:g}")
    reasons.extend(quality_problems)
    result = "unclear" if reasons else guess
    conf = margin * wb_factor if not reasons else min(margin, 0.5) * 0.5 * wb_factor
    return ZoneResult(test, zone_id, result, float(np.clip(conf, 0, 1)), tuple(float(x) for x in lab), dn, dp, spread, reasons)
