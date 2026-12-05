"""Shared helpers for the experiment harnesses."""

from __future__ import annotations

import math
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

import pipeline

Z95 = 1.959963984540054


def wilson_interval(successes: int, trials: int, z: float = Z95) -> tuple[float, float]:
    """Return the Wilson score interval for a binomial proportion.

    Returns ``(nan, nan)`` when ``trials`` is zero.
    """
    if trials <= 0:
        return (math.nan, math.nan)
    p = successes / trials
    denom = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    lo = 0.0 if successes == 0 else max(0.0, centre - half)
    hi = 1.0 if successes == trials else min(1.0, centre + half)
    return (lo, hi)


def fmt_rate(successes: int, trials: int) -> str:
    """Format ``successes/trials`` as ``"93.3% [88.1-96.4] n=120"``."""
    if trials <= 0:
        return "n/a"
    lo, hi = wilson_interval(successes, trials)
    return f"{100 * successes / trials:.1f}% [{100 * lo:.1f}-{100 * hi:.1f}] n={trials}"


def snf_from_clr_fat(clr, fat):
    """Return SNF from CLR and fat using the BIS form ``0.25*CLR + 0.22*fat + 0.72``."""
    return 0.25 * clr + 0.22 * fat + 0.72


def load_month_frames(source_dir: str | Path) -> dict[tuple[int, int], pd.DataFrame]:
    """Load real monthly workbooks through the pipeline parser, keyed by ``(year, month)``.

    A month with several facilities keeps all of them in one frame; callers split by
    facility the same way :func:`pipeline.run_pipeline` does.
    """
    records = pipeline.load_all(source_dir)
    records = records.sort_values(["file_year", "file_month", "facility", "date"]).reset_index(drop=True)
    return {
        (int(year), int(month)): frame.reset_index(drop=True)
        for (year, month), frame in records.groupby(["file_year", "file_month"], sort=True)
    }


def history_month_stats(frames: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """Compute society-month statistics for each frame and concatenate them.

    ``run_pipeline`` accumulates exactly these statistics from earlier periods, so the
    baseline for a target month is built from prior months only.
    """
    parts = []
    for frame in frames:
        for _, facility_frame in frame.groupby("facility", sort=True):
            parts.append(pipeline.compute_society_month_stats(facility_frame.reset_index(drop=True)))
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def reportable_keys(result: dict) -> set[tuple[str, int]]:
    """Return ``(facility, serial_no)`` pairs that the engine reported for review."""
    report = result["report"]
    if report is None or not len(report):
        return set()
    return {(str(f), int(s)) for f, s in zip(report["facility"], report["serial_no"], strict=True)}


def write_workbooks(frames: Iterable[pd.DataFrame], out_dir: str | Path) -> list[Path]:
    """Write canonical month frames as ``.xlsx`` workbooks in the pipeline's layout B.

    Each frame must hold one facility and one month. Returns the written paths.
    """
    import calendar

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for frame in frames:
        facility = str(frame["facility"].iloc[0])
        year = int(frame["file_year"].iloc[0])
        month = int(frame["file_month"].iloc[0])
        sheet = pd.DataFrame(
            {
                "Sl No": frame["serial_no"].astype(int),
                "Veh No.": frame["vehicle"],
                "Date": frame["date"],
                "Shift": frame["shift"].map({"M": "Morning", "E": "Evening"}),
                "DCS No.": frame["dcs"].astype(int),
                "Society Name": frame["society_name"],
                "Qty": frame["qty"],
                "Fat %": frame["fat_pct"],
                "Snf %": frame["snf_pct"],
                "Clr": frame["clr"],
                "Kg. Fat": (frame["qty"] * frame["fat_pct"] / 100).round(2),
                "Kg. Snf": (frame["qty"] * frame["snf_pct"] / 100).round(2),
                "Rate": 40.0,
                "Amount": (frame["qty"] * 40.0).round(2),
            }
        )
        path = out / f"{facility} milk collection for the month of {calendar.month_name[month]} {year}.xlsx"
        sheet.to_excel(path, index=False, engine="openpyxl")
        paths.append(path)
    return paths
