"""Kit profiles: where the zones are and what negative / positive look like, per test, in CIELAB.

THE COLOURS SHIPPED IN kits/*.json ARE PLACEHOLDERS for the synthetic demo (``"calibrated": false``). A real kit
must be calibrated against the accredited lab in experiment M3 (docs/field-pack/04-protocol-M3-rapid-tests.md)
before any reading is trusted. See docs/vision.md ("Calibration protocol").
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

KITS_DIR = Path(__file__).parent / "kits"
TESTS = ("urea", "detergent", "starch", "sugar", "neutraliser", "salt")


@dataclass
class Zone:
    id: str
    pos: float  # 0..1 along the strip from the HANDLE end
    radius: float  # fraction of strip width
    test: str | None = None  # None for a single-test strip: supplied by the caller
    role: str = "test"  # "test" | "control"


@dataclass
class TestRef:
    negative: np.ndarray
    positive: np.ndarray
    max_delta_e: float = 22.0  # farther than this from BOTH references => off-scale => unclear
    margin: float = 0.30  # required (dp - dn)/(dp + dn) separation to call a result

    @classmethod
    def from_dict(cls, d: dict) -> TestRef:
        return cls(np.array(d["negative"], float), np.array(d["positive"], float), d.get("max_delta_e", 22.0),
                   d.get("margin", 0.30))


@dataclass
class Kit:
    kit_id: str
    version: str
    calibrated: bool
    description: str
    aspect: float
    handle_side: str  # "left" | "right": which end of the upright strip is the handle (darker print)
    handle_frac: float
    zones: list[Zone]
    tests: dict[str, TestRef]
    control: np.ndarray | None = None
    control_max_delta_e: float = 18.0
    card: dict | None = None  # reference card layout + nominal sRGB patch values
    require_card: bool = False
    thresholds: dict = field(default_factory=lambda: {"sharpness_min": 0.115, "glare_max": 0.06, "dark_max_l": 45.0,
                                                      "bright_min_l": 96.0, "zone_spread_max": 9.0,
                                                      "min_strip_px": 220, "handle_contrast_min": 6.0})

    @classmethod
    def from_dict(cls, d: dict) -> Kit:
        s = d["strip"]
        zones = [Zone(z["id"], z["pos"], z.get("radius", 0.3), z.get("test"), z.get("role", "test")) for z in d["zones"]]
        for z in zones:
            if not 0 < z.pos < 1:
                raise ValueError(f"zone {z.id}: pos must be in (0, 1)")
        kit = cls(d["kit_id"], d.get("version", "0"), bool(d.get("calibrated", False)), d.get("description", ""),
                  float(s["aspect"]), s.get("handle_side", "left"), float(s.get("handle_frac", 0.18)), zones,
                  {k: TestRef.from_dict(v) for k, v in d["tests"].items()},
                  np.array(d["control"]["lab"], float) if d.get("control") else None,
                  d.get("control", {}).get("max_delta_e", 18.0), d.get("reference_card"),
                  bool(d.get("require_card", False)))
        kit.thresholds.update(d.get("thresholds", {}))
        if kit.handle_side not in ("left", "right"):
            raise ValueError("handle_side must be left or right")
        return kit

    def test_zones(self) -> list[Zone]:
        return [z for z in self.zones if z.role == "test"]


def load_kit(name_or_path: str | Path) -> Kit:
    p = Path(name_or_path)
    if not p.exists():
        p = KITS_DIR / f"{name_or_path}.json"
    if not p.exists():
        raise FileNotFoundError(f"unknown kit {name_or_path!r}; bundled: {[k.stem for k in KITS_DIR.glob('*.json')]}")
    return Kit.from_dict(json.loads(p.read_text(encoding="utf-8")))
