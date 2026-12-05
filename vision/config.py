"""Plausibility ranges and review thresholds. Everything is configurable; defaults are screening-time
sanity bounds for raw cow/buffalo milk composition, NOT quality standards or legal limits.
Load overrides with ``VisionConfig.from_json(path)`` or ``VisionConfig.from_dict({...})``."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path

DEFAULT_RANGES: dict[str, tuple[float, float]] = {
    "quantity_l": (0.5, 200.0),      # one farmer, one shift
    "fat_pct": (2.0, 10.0),
    "snf_pct": (7.0, 10.5),
    "clr": (20.0, 35.0),
    "rate_inr_per_l": (10.0, 150.0),
    "amount_inr": (1.0, 30000.0),
    "lab_result_value": (0.0, 1_000_000.0),
}


@dataclass
class VisionConfig:
    ranges: dict[str, tuple[float, float]] = field(default_factory=lambda: dict(DEFAULT_RANGES))
    # A field whose confidence is below this is never accepted silently: status "review".
    min_confidence: float = 0.80
    # Backends score differently (RapidOCR: recognition score; Mirage: text *detection* score, lower and less
    # informative). These per-backend overrides were set from SYNTHETIC images only; recalibrate on real photos.
    backend_min_confidence: dict[str, float] = field(default_factory=lambda: {"rapidocr": 0.70, "mirage": 0.50})
    # Sample codes in the M3 protocol look like S-0001..S-0500. Override per study / per union.
    sample_id_pattern: str = r"^S-\d{4,6}$"
    farmer_id_pattern: str = r"^[A-Za-z0-9-]{1,10}$"
    date_order: str = "dmy"  # India: day first. "mdy" or "ymd" also accepted
    max_future_days: int = 1
    amount_rel_tolerance: float = 0.03  # amount vs quantity x rate
    amount_abs_tolerance: float = 1.0
    # Confidence multiplier when a letter had to be read as a digit (O->0, l->1 ...): still flagged for review.
    confusable_penalty: float = 0.6
    # Lab-printout test names we recognise (substring match, case/space/l-I-1/O-0 insensitive). Unknown names are kept as
    # read but flagged: free text cannot be validated, so it is never silently "ok".
    known_tests: list[str] = field(default_factory=lambda: [
        "urea", "detergent", "surfactant", "starch", "sugar", "sucrose", "glucose", "neutral", "bicarbonate", "carbonate",
        "salt", "chloride", "water", "freezing", "fat", "snf", "solids", "protein", "lactose", "ph", "acidity", "density",
        "peroxide", "formalin", "formaldehyde", "melamine", "aflatoxin", "antibiotic", "ash", "alkalinity"])

    def for_backend(self, backend: str) -> VisionConfig:
        from dataclasses import replace

        mc = self.backend_min_confidence.get(backend)
        return replace(self, min_confidence=mc) if mc is not None else self

    def rng(self, name: str) -> tuple[float, float] | None:
        return self.ranges.get(name)

    @classmethod
    def from_dict(cls, d: dict) -> VisionConfig:
        known = {f.name for f in fields(cls)}
        unknown = set(d) - known
        if unknown:
            raise ValueError(f"unknown VisionConfig keys: {sorted(unknown)}")
        cfg = cls()
        for k, v in d.items():
            if k == "ranges":
                merged = dict(cfg.ranges)
                for name, pair in v.items():
                    lo, hi = pair
                    if not lo < hi:
                        raise ValueError(f"range for {name}: low must be below high")
                    merged[name] = (float(lo), float(hi))
                cfg.ranges = merged
            else:
                setattr(cfg, k, v)
        if cfg.date_order not in ("dmy", "mdy", "ymd"):
            raise ValueError("date_order must be dmy, mdy or ymd")
        if not 0 < cfg.min_confidence <= 1:
            raise ValueError("min_confidence must be in (0, 1]")
        return cfg

    @classmethod
    def from_json(cls, path: str | Path) -> VisionConfig:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
