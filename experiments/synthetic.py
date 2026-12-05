"""Realistic synthetic collection data for the experiment harnesses.

Generalises the independent stress test: society-level records with per-shift noise
for cow, mixed and buffalo milk. Values are rounded like analyser output but never
clipped, and SNF is formula-derived from CLR and fat (as most Indian analysers report).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import pipeline
from experiments.common import snf_from_clr_fat

#: Mean fat (%) and temperature-corrected CLR per milk class.
CLASS_PROFILES: dict[str, tuple[float, float]] = {
    "cow": (4.0, 27.5),
    "mixed": (5.5, 28.5),
    "buffalo": (6.6, 30.0),
}


@dataclass(frozen=True)
class NoiseConfig:
    """Noise and drift settings (all in reporting units: percentage points / CLR units)."""

    fat_sd: float = 0.22
    clr_sd: float = 0.45
    snf_sd: float = 0.03
    qty_rel_sd: float = 0.08
    society_fat_sd: float = 0.15
    society_clr_sd: float = 0.30
    evening_fat_offset: float = 0.25
    seasonal_drift: float = 0.04


@dataclass(frozen=True)
class SyntheticConfig:
    """Shape of the synthetic estate."""

    classes: tuple[str, ...] = ("cow", "mixed", "buffalo")
    societies_per_class: int = 8
    history_months: int = 5
    target_year: int = 2026
    target_month: int = 3
    facility: str = "SimFacility"
    noise: NoiseConfig = field(default_factory=NoiseConfig)


@dataclass
class SyntheticDataset:
    """History frames (oldest first), the target month, and the DCS to milk-class map."""

    history: list[pd.DataFrame]
    target: pd.DataFrame
    classes: dict[int, str]


def make_societies(config: SyntheticConfig, rng: np.random.Generator, first_dcs: int = 1000) -> list[dict]:
    """Draw society-level baselines (mean fat, CLR, quantity) for each milk class."""
    societies: list[dict] = []
    for cls in config.classes:
        if cls not in CLASS_PROFILES:
            raise ValueError(f"Unknown milk class {cls!r}; choose from {sorted(CLASS_PROFILES)}")
        fat0, clr0 = CLASS_PROFILES[cls]
        for i in range(config.societies_per_class):
            societies.append(
                {
                    "dcs": first_dcs + len(societies),
                    "name": f"{cls}-{i}",
                    "cls": cls,
                    "fat0": fat0 + rng.normal(0, config.noise.society_fat_sd),
                    "clr0": clr0 + rng.normal(0, config.noise.society_clr_sd),
                    "qty0": float(rng.uniform(150, 900)),
                }
            )
    return societies


def month_frame(
    societies: list[dict],
    year: int,
    month: int,
    rng: np.random.Generator,
    noise: NoiseConfig | None = None,
    facility: str = "SimFacility",
) -> pd.DataFrame:
    """Generate one month of society-shift records in the canonical pipeline schema."""
    noise = noise or NoiseConfig()
    days = pd.Period(f"{year}-{month:02d}").days_in_month
    drift = noise.seasonal_drift * (month % 12)
    rows = []
    serial = 1
    for day in range(1, days + 1):
        for shift in ("M", "E"):
            for s in societies:
                fat = s["fat0"] + drift * 0.5 + rng.normal(0, noise.fat_sd) + (noise.evening_fat_offset if shift == "E" else 0)
                clr = s["clr0"] - drift * 0.3 + rng.normal(0, noise.clr_sd)
                snf = snf_from_clr_fat(clr, fat) + rng.normal(0, noise.snf_sd)
                qty = s["qty0"] * (1 + rng.normal(0, noise.qty_rel_sd)) * (0.9 if shift == "E" else 1.0)
                rows.append(
                    {
                        "facility": facility,
                        "serial_no": serial,
                        "dcs": s["dcs"],
                        "society_name": s["name"],
                        "date": f"{day:02d}-{month:02d}-{year}",
                        "shift": shift,
                        "vehicle": f"V{s['dcs'] % 7}",
                        "qty": round(qty, 1),
                        "fat_pct": round(fat, 2),
                        "snf_pct": round(snf, 2),
                        "clr": round(clr, 1),
                        "file_month": month,
                        "file_year": year,
                        "season": pipeline.season_for_month(month),
                    }
                )
                serial += 1
    return pd.DataFrame(rows)


def _previous_months(year: int, month: int, count: int) -> list[tuple[int, int]]:
    periods = []
    for back in range(count, 0, -1):
        index = year * 12 + (month - 1) - back
        periods.append((index // 12, index % 12 + 1))
    return periods


def generate_dataset(config: SyntheticConfig, seed: int) -> SyntheticDataset:
    """Build a reproducible synthetic estate with prior-month history and a target month."""
    rng = np.random.default_rng(seed)
    societies = make_societies(config, rng)
    history = [
        month_frame(societies, y, m, rng, config.noise, config.facility)
        for y, m in _previous_months(config.target_year, config.target_month, config.history_months)
    ]
    target = month_frame(societies, config.target_year, config.target_month, rng, config.noise, config.facility)
    return SyntheticDataset(history=history, target=target, classes={s["dcs"]: s["cls"] for s in societies})


def generate_retrospective_example(out_dir, seed: int = 11, n_confirmed: int = 12) -> dict:
    """Write synthetic workbooks plus a matching plant lab log for the M2 harness.

    Six monthly workbooks (cow and mixed societies) are written; adulteration (15-25% water)
    is planted into ``n_confirmed`` records of the last two months. The lab log holds the
    adulterated consignments (``fail``, ``water``), clean consignments that passed, and two
    clean-looking consignments rejected for a non-statistical reason (organoleptic test), which
    the engine is not expected to flag. Returns a manifest with the paths.
    """
    from pathlib import Path

    from experiments.benchmark import adulterate
    from experiments.common import write_workbooks

    out = Path(out_dir)
    config = SyntheticConfig(classes=("cow", "mixed"), societies_per_class=4, history_months=5, target_year=2026, target_month=6)
    rng = np.random.default_rng(seed)
    societies = make_societies(config, rng)
    periods = [*_previous_months(2026, 6, 5), (2026, 6)]
    frames = [month_frame(societies, y, m, rng, config.noise, config.facility) for y, m in periods]
    lab_rows: list[dict] = []
    for frame_index in (len(frames) - 2, len(frames) - 1):
        frame = frames[frame_index]
        picks = rng.choice(frame.index.to_numpy(), size=n_confirmed // 2, replace=False).tolist()
        levels = rng.uniform(0.15, 0.25, size=len(picks))
        for pick, level in zip(picks, levels, strict=True):
            frame = adulterate(frame, [pick], "water", float(level))
            row = frame.loc[pick]
            lab_rows.append(_lab_row(row, "adulteration_screen", "fail", "yes", "water"))
        frames[frame_index] = frame
    # tested clean consignments (pass) across the last three months
    for frame in frames[-3:]:
        tested = {(r["date"], r["shift"], r["dcs"]) for r in lab_rows}
        for pick in rng.choice(frame.index.to_numpy(), size=10, replace=False):
            row = frame.loc[pick]
            if (_iso(row["date"]), row["shift"], int(row["dcs"])) not in tested:
                lab_rows.append(_lab_row(row, "adulteration_screen", "pass", "no", ""))
    frame = frames[-1]
    tested = {(r["date"], r["shift"], r["dcs"]) for r in lab_rows}
    extra = 0
    for pick in rng.choice(frame.index.to_numpy(), size=20, replace=False):
        row = frame.loc[pick]
        if extra < 2 and (_iso(row["date"]), row["shift"], int(row["dcs"])) not in tested:
            lab_rows.append(_lab_row(row, "organoleptic", "fail", "yes", ""))
            extra += 1
    path = out / "lab_log.csv"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(lab_rows).to_csv(path, index=False)
    workbooks = write_workbooks(frames, out / "workbooks")
    return {"workbooks_dir": str(out / "workbooks"), "lab_log": str(path), "workbooks": [str(p) for p in workbooks], "lab_rows": len(lab_rows)}


def _iso(date_text: str) -> str:
    day, month, year = str(date_text).split("-")
    return f"{year}-{month}-{day}"


def _lab_row(row: pd.Series, test: str, result: str, rejected: str, adulterant: str) -> dict:
    return {
        "date": _iso(row["date"]),
        "shift": row["shift"],
        "dcs": int(row["dcs"]),
        "vehicle": row["vehicle"],
        "test": test,
        "result": result,
        "rejected": rejected,
        "adulterant": adulterant,
    }
