"""Pluggable scorer interface + stub implementation.

A Scorer receives ONE newly accepted record plus that farmer's prior history and
returns zero or more Signals. Signals become alerts that prompt a re-test or lab
sample. They are screening signals, never verdicts and never grounds for
automatic rejection of milk or payment.

See apps/api/SCORER_INTERFACE.md for how to plug in the `farmer_screening` package.
"""
from __future__ import annotations

import importlib
import statistics
from dataclasses import dataclass, field
from typing import Protocol, Sequence, runtime_checkable


@dataclass(frozen=True)
class RecordView:
    """Plain, ORM-free view of a collection record handed to scorers."""
    id: str
    farmer_code: str
    shift: str
    collected_at: object  # aware datetime (UTC)
    quantity_l: float
    fat_pct: float
    snf_pct: float
    clr: float
    # Optional context for scorers that need the whole society (defaults keep older scorers working).
    society_id: str = ""
    day: object = None  # society-local collection date (datetime.date)


@dataclass(frozen=True)
class Signal:
    kind: str                 # short stable code, e.g. "farmer_deviation"
    severity: str             # "info" | "watch" | "review"
    score: float              # scorer-defined magnitude, higher = stronger
    message: str              # neutral wording, English; UI localises by `kind`
    details: dict = field(default_factory=dict)


@runtime_checkable
class Scorer(Protocol):
    name: str
    version: str

    def score(self, record: RecordView, history: Sequence[RecordView]) -> list[Signal]:
        """history: same farmer & shift, strictly earlier than `record`, oldest first,
        at most ~30 entries, already tenant-scoped by the caller.

        A scorer may set `needs_society_history = True` and accept a keyword `society_history`:
        every other record of the same society (all farmers, both shifts) from the last
        `society_lookback_days` days up to and including the record's own day, oldest first,
        tenant-scoped. Peers from the same day are included because they are the society common mode."""
        ...


class DeviationScorer:
    """Stub: robust z-score of fat/SNF/CLR vs the farmer's own recent history."""

    name = "per_farmer_deviation"
    version = "0.1"
    min_history = 5
    z_watch = 3.5
    z_review = 6.0
    # Ignore deviations smaller than these absolute amounts (measurement noise), and
    # floor the MAD so very stable farmers do not trigger on trivial changes.
    min_abs = {"fat_pct": 0.5, "snf_pct": 0.3, "clr": 1.5}
    mad_floor = {"fat_pct": 0.15, "snf_pct": 0.10, "clr": 0.5}
    label = {"fat_pct": "Fat", "snf_pct": "SNF", "clr": "CLR"}

    def score(self, record: RecordView, history: Sequence[RecordView]) -> list[Signal]:
        if len(history) < self.min_history:
            return []
        flagged = []
        for metric in ("fat_pct", "snf_pct", "clr"):
            values = [getattr(h, metric) for h in history]
            med = statistics.median(values)
            mad = max(statistics.median(abs(v - med) for v in values), self.mad_floor[metric])
            x = getattr(record, metric)
            dev = x - med
            z = 0.6745 * dev / mad
            if abs(dev) >= self.min_abs[metric] and abs(z) >= self.z_watch:
                flagged.append((metric, x, med, z))
        if not flagged:
            return []
        top = max(abs(f[3]) for f in flagged)
        severity = "review" if (top >= self.z_review or len(flagged) >= 2) else "watch"
        parts = [
            f"{self.label[m]} {x:.2f} vs usual {med:.2f}" for m, x, med, _ in flagged
        ]
        return [Signal(
            kind="farmer_deviation", severity=severity, score=round(top, 2),
            message="Unusual vs this farmer's recent history: " + "; ".join(parts)
                    + ". Screening signal only - re-test or take a lab sample to check.",
            details={"history_n": len(history),
                     "metrics": [{"metric": m, "value": x, "median": med, "robust_z": round(z, 2)}
                                 for m, x, med, z in flagged]},
        )]


def load_scorer(spec: str) -> Scorer:
    """spec = 'package.module:attr'. attr may be a Scorer instance, a class, or a
    zero-arg factory returning a Scorer."""
    mod_name, _, attr = spec.partition(":")
    obj = getattr(importlib.import_module(mod_name), attr)
    scorer = obj() if isinstance(obj, type) or (callable(obj) and not hasattr(obj, "score")) else obj
    if not isinstance(scorer, Scorer):
        raise TypeError(f"{spec} did not produce a Scorer (needs name, version, score())")
    return scorer
