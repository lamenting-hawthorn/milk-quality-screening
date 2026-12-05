"""Naive baseline: fixed FSSAI-style minimum fat/SNF thresholds per milk type.

The numbers below are illustrative minimum composition figures taken from a
secondary summary of the FSSAI standards and are configurable; verify them
against the current FSSAI regulation before using them for anything real.
When the milk type is not reported the most permissive minima apply. The baseline raises an alert for a farmer-day when any shift is below either
minimum. It has no notion of the farmer's own usual level or the season.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FSSAI_STYLE_MINIMA = {  # milk_type -> (min fat %, min SNF %)
    "cow": (3.2, 8.3),
    "buffalo": (6.0, 9.0),
    "mixed": (4.5, 8.5),
}


def naive_scores(records: pd.DataFrame, minima=None) -> pd.DataFrame:
    """Farmer-day table with a shortfall score (> 0 means below a fixed minimum)."""
    minima = minima or FSSAI_STYLE_MINIMA
    unknown = (min(f for f, _ in minima.values()), min(s for _, s in minima.values()))  # most permissive
    df = records
    mt = df["milk_type"].astype(object)
    fat_min = mt.map(lambda t: minima.get(t, unknown)[0]).astype(float)
    snf_min = mt.map(lambda t: minima.get(t, unknown)[1]).astype(float)
    short = np.maximum((fat_min - df["fat_pct"]) / fat_min, (snf_min - df["snf_pct"]) / snf_min)
    tmp = pd.DataFrame(
        {
            "society_id": df["society_id"].to_numpy(),
            "farmer_id": df["farmer_id"].to_numpy(),
            "date": df["date"].to_numpy(),
            "shortfall": short.to_numpy(),
        }
    )
    out = tmp.groupby(["society_id", "farmer_id", "date"], as_index=False)["shortfall"].max()
    out["score"] = out["shortfall"]
    out["eligible"] = out["shortfall"] > 0
    return out


def naive_alerts(records: pd.DataFrame, cap: int | None = None, minima=None) -> pd.DataFrame:
    """Alerts of the fixed-threshold rule; cap=None is the uncapped natural behaviour."""
    days = naive_scores(records, minima)
    alerts = days[days["eligible"]].sort_values(["society_id", "date", "score"], ascending=[True, True, False])
    if cap is not None:
        alerts = alerts.groupby(["society_id", "date"], sort=False).head(cap)
    return alerts.reset_index(drop=True)


def relaxed_minima(delta: float, minima=None):
    """Scale every minimum down by ``delta`` (0.05 = 5% below the FSSAI-style figure)."""
    minima = minima or FSSAI_STYLE_MINIMA
    return {k: (f * (1 - delta), s * (1 - delta)) for k, (f, s) in minima.items()}
