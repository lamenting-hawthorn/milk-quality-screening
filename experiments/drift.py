"""M4 - analyser (AMCU) calibration drift detection.

Input: paired readings of the same milk from society analysers (AMCU) and the plant reference.

CSV schema (header names are case-insensitive)
----------------------------------------------
=========  ========  ===========================================================
column     required  meaning
=========  ========  ===========================================================
date       yes       ``YYYY-MM-DD`` or ``DD-MM-YYYY``
shift      no        ``M``/``E`` (informational; both shifts feed the daily mean)
dcs        yes       Society (DCS) number
device     no        Analyser id; when present each (dcs, device) is tracked separately
amcu_fat   yes*       Fat % read by the society analyser
amcu_snf   yes*       SNF % read by the society analyser
ref_fat    yes*       Fat % from the plant reference method for the same milk
ref_snf    yes*       SNF % from the plant reference method
=========  ========  ===========================================================

\\* A metric (fat or SNF) is analysed when both its columns are present.

Method: for each unit and metric the daily mean paired difference ``d = amcu - ref`` is
monitored against a target of zero with a two-sided tabular CUSUM. The CUSUM allowance is
``k = threshold / 2`` and the decision limit ``h = h_sigmas * sigma``, where ``sigma`` is the day-to-day
noise of ``d`` estimated robustly from successive differences (so a step change does not inflate it).
When the CUSUM alarms, the bias is estimated as the mean of ``d`` since the last time the CUSUM was zero
(the change-point estimate) with a 95% confidence interval. A **drift flag** is raised only when
``|bias| >= threshold``; otherwise the CUSUM restarts and monitoring continues. A rolling-mean method
(``--method rolling``) is also available.

Requires pairs from the same milk. Bias is relative to the reference method, which has its own
error; a flag means "check calibration", not "the analyser is wrong".
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_THRESHOLDS = {"fat": 0.2, "snf": 0.3}
Z95 = 1.959963984540054


@dataclass
class DriftResult:
    """Outcome of monitoring one (unit, metric) series."""

    unit: str
    metric: str
    days_observed: int
    sigma: float
    threshold: float
    overall_mean_bias: float
    flagged: bool
    detection_date: str | None = None
    onset_estimate_date: str | None = None
    days_onset_to_detection: int | None = None
    bias_estimate: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    prob_exceeds_threshold: float | None = None
    method: str = "cusum"


def robust_sigma(values: np.ndarray) -> float:
    """Noise SD of a series from successive differences (MAD), robust to level shifts."""
    if len(values) < 3:
        return float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    diffs = np.diff(values)
    mad = float(np.median(np.abs(diffs - np.median(diffs))))
    return mad * 1.4826 / math.sqrt(2)


def _segment_stats(values: np.ndarray, sigma: float, threshold: float) -> tuple[float, float, float, float]:
    """Return (bias, ci_low, ci_high, P(|true bias| > threshold)) for a segment of daily diffs."""
    n = len(values)
    bias = float(np.mean(values))
    se = max(sigma, 1e-9) / math.sqrt(n)
    nd = statistics.NormalDist()
    prob = 1 - nd.cdf((threshold - abs(bias)) / se) if se > 0 else float(abs(bias) > threshold)
    return bias, bias - Z95 * se, bias + Z95 * se, float(prob)


def detect_cusum(
    dates: Sequence[pd.Timestamp], diffs: np.ndarray, threshold: float, h_sigmas: float = 5.0, sigma: float | None = None
) -> dict | None:
    """Run a two-sided tabular CUSUM on daily diffs; return the first confirmed drift or ``None``."""
    sigma = max(robust_sigma(diffs) if sigma is None else sigma, 0.005)
    k = threshold / 2
    h = h_sigmas * sigma
    s_pos = s_neg = 0.0
    start_pos = start_neg = 0
    for t, d in enumerate(diffs):
        s_pos_new = max(0.0, s_pos + d - k)
        s_neg_new = max(0.0, s_neg - d - k)
        if s_pos_new == 0.0:
            start_pos = t + 1
        if s_neg_new == 0.0:
            start_neg = t + 1
        s_pos, s_neg = s_pos_new, s_neg_new
        for stat, start, sign in ((s_pos, start_pos, 1), (s_neg, start_neg, -1)):
            if stat > h:
                segment = diffs[start : t + 1]
                bias, lo, hi, prob = _segment_stats(segment, sigma, threshold)
                if abs(bias) >= threshold and np.sign(bias) == sign:
                    return {"index": t, "start": start, "bias": bias, "ci_low": lo, "ci_high": hi, "prob": prob, "sigma": sigma}
                s_pos = s_neg = 0.0
                start_pos = start_neg = t + 1
    return None


def detect_rolling(
    dates: Sequence[pd.Timestamp], diffs: np.ndarray, threshold: float, window: int = 5, sigma: float | None = None
) -> dict | None:
    """Flag when the rolling mean of ``window`` daily diffs has |mean| >= threshold and a CI excluding zero."""
    sigma = max(robust_sigma(diffs) if sigma is None else sigma, 0.005)
    for t in range(window - 1, len(diffs)):
        segment = diffs[t - window + 1 : t + 1]
        bias, lo, hi, prob = _segment_stats(segment, sigma, threshold)
        if abs(bias) >= threshold and (lo > 0 or hi < 0):
            return {"index": t, "start": t - window + 1, "bias": bias, "ci_low": lo, "ci_high": hi, "prob": prob, "sigma": sigma}
    return None


def monitor_series(
    unit: str, metric: str, daily: pd.Series, threshold: float, method: str = "cusum", h_sigmas: float = 5.0, window: int = 5
) -> DriftResult:
    """Monitor one daily paired-difference series (index = dates) and summarise the outcome."""
    daily = daily.dropna().sort_index()
    values = daily.to_numpy(dtype=float)
    sigma = robust_sigma(values) if len(values) else 0.0
    base = {
        "unit": unit,
        "metric": metric,
        "days_observed": int(len(values)),
        "sigma": sigma,
        "threshold": threshold,
        "overall_mean_bias": float(values.mean()) if len(values) else float("nan"),
        "method": method,
    }
    if len(values) < 3:
        return DriftResult(**base, flagged=False)
    found = (
        detect_cusum(list(daily.index), values, threshold, h_sigmas)
        if method == "cusum"
        else detect_rolling(list(daily.index), values, threshold, window)
    )
    if found is None:
        return DriftResult(**base, flagged=False)
    detect_date = daily.index[found["index"]]
    onset = daily.index[found["start"]]
    return DriftResult(
        **base,
        flagged=True,
        detection_date=detect_date.strftime("%Y-%m-%d"),
        onset_estimate_date=onset.strftime("%Y-%m-%d"),
        days_onset_to_detection=int((detect_date - onset).days),
        bias_estimate=found["bias"],
        ci_low=found["ci_low"],
        ci_high=found["ci_high"],
        prob_exceeds_threshold=found["prob"],
    )


def read_pairs(path: str | Path) -> pd.DataFrame:
    """Read and validate the paired-readings CSV (see module docstring for the schema)."""
    raw = pd.read_csv(path)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    missing = {"date", "dcs"} - set(raw.columns)
    if missing:
        raise ValueError(f"Paired-readings CSV is missing required column(s): {sorted(missing)}")
    metrics = [m for m in ("fat", "snf") if {f"amcu_{m}", f"ref_{m}"} <= set(raw.columns)]
    if not metrics:
        raise ValueError("Need amcu_fat+ref_fat and/or amcu_snf+ref_snf columns")
    raw["date"] = [
        pd.to_datetime(str(v), errors="raise") if str(v)[:4].isdigit() and str(v)[4:5] == "-" else pd.to_datetime(str(v), dayfirst=True, errors="raise")
        for v in raw["date"]
    ]
    raw["date"] = raw["date"].dt.normalize()
    return raw


def analyze_pairs(
    pairs: pd.DataFrame,
    thresholds: dict[str, float] | None = None,
    method: str = "cusum",
    h_sigmas: float = 5.0,
    window: int = 5,
) -> list[DriftResult]:
    """Monitor every (dcs[, device]) and metric in ``pairs``; return one result each."""
    thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    keys = ["dcs", "device"] if "device" in pairs.columns else ["dcs"]
    results: list[DriftResult] = []
    for unit_key, group in pairs.groupby(keys, sort=True):
        unit_parts = unit_key if isinstance(unit_key, tuple) else (unit_key,)
        unit = "/".join(str(p) for p in unit_parts)
        for metric in ("fat", "snf"):
            if f"amcu_{metric}" not in pairs.columns or f"ref_{metric}" not in pairs.columns:
                continue
            diff = group[f"amcu_{metric}"] - group[f"ref_{metric}"]
            daily = diff.groupby(group["date"]).mean()
            results.append(monitor_series(unit, metric, daily, thresholds[metric], method, h_sigmas, window))
    return results


def generate_drift_data(
    n_societies: int = 6,
    days: int = 90,
    onset_day: int = 40,
    drifted: dict[int, dict[str, float]] | None = None,
    start: str = "2026-01-01",
    seed: int = 3,
    fat_noise: float = 0.10,
    snf_noise: float = 0.15,
) -> tuple[pd.DataFrame, dict]:
    """Generate paired AMCU/reference readings with known offsets planted from ``onset_day``.

    ``drifted`` maps DCS -> ``{"fat": offset, "snf": offset}``; by default the first society gets
    +0.30 fat / +0.45 SNF. Returns ``(pairs, truth)`` where ``truth`` holds the planted onset date
    and offsets. Per-reading noise (SD of AMCU minus reference) is ``fat_noise`` / ``snf_noise``.
    """
    rng = np.random.default_rng(seed)
    first = 2000
    drifted = drifted if drifted is not None else {first: {"fat": 0.30, "snf": 0.45}}
    start_ts = pd.Timestamp(start)
    rows = []
    for dcs in range(first, first + n_societies):
        fat0, snf0 = rng.uniform(3.8, 6.5), rng.uniform(8.3, 9.0)
        for day in range(days):
            date = start_ts + pd.Timedelta(days=day)
            for shift in ("M", "E"):
                ref_fat = fat0 + rng.normal(0, 0.2)
                ref_snf = snf0 + rng.normal(0, 0.12)
                offs = drifted.get(dcs, {}) if day >= onset_day else {}
                rows.append(
                    {
                        "date": date.strftime("%Y-%m-%d"),
                        "shift": shift,
                        "dcs": dcs,
                        "amcu_fat": round(ref_fat + offs.get("fat", 0.0) + rng.normal(0, fat_noise), 2),
                        "amcu_snf": round(ref_snf + offs.get("snf", 0.0) + rng.normal(0, snf_noise), 2),
                        "ref_fat": round(ref_fat, 2),
                        "ref_snf": round(ref_snf, 2),
                    }
                )
    truth = {
        "onset_date": (start_ts + pd.Timedelta(days=onset_day)).strftime("%Y-%m-%d"),
        "drifted": {str(k): v for k, v in drifted.items()},
    }
    return pd.DataFrame(rows), truth


def render_markdown(results: list[DriftResult], thresholds: dict[str, float], method: str) -> str:
    """Render the markdown drift report."""
    flagged = [r for r in results if r.flagged]
    lines = [
        "# M4 analyser drift report",
        "",
        f"Method: {method}. Thresholds: fat {thresholds['fat']} pp, SNF {thresholds['snf']} pp. "
        f"{len(flagged)} of {len(results)} unit-metric series flagged.",
        "",
        "Bias is AMCU minus plant reference, so it includes any reference-method error. "
        "A flag means check calibration, not that the analyser is faulty.",
        "",
        "| Unit | Metric | Days | Bias (95% CI) | P(bias exceeds thr) | Onset est. | Detected | Days onset to detection |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in flagged:
        lines.append(
            f"| {r.unit} | {r.metric} | {r.days_observed} | {r.bias_estimate:+.2f} ({r.ci_low:+.2f} to {r.ci_high:+.2f}) | "
            f"{r.prob_exceeds_threshold:.2f} | {r.onset_estimate_date} | {r.detection_date} | {r.days_onset_to_detection} |"
        )
    if not flagged:
        lines.append("| none | | | | | | | |")
    return "\n".join(lines) + "\n"


def write_outputs(results: list[DriftResult], thresholds: dict[str, float], method: str, output_dir: str | Path) -> dict[str, str]:
    """Write ``drift_results.csv`` and ``drift_report.md``."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    csv_path, md_path = out / "drift_results.csv", out / "drift_report.md"
    pd.DataFrame([asdict(r) for r in results]).to_csv(csv_path, index=False)
    md_path.write_text(render_markdown(results, thresholds, method), encoding="utf-8")
    return {"csv": str(csv_path), "markdown": str(md_path)}


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``milk-quality-drift``."""
    p = argparse.ArgumentParser(description="M4: detect AMCU calibration drift against plant reference readings.")
    p.add_argument("--pairs", help="Paired readings CSV (date,shift,dcs,amcu_fat,amcu_snf,ref_fat,ref_snf).")
    p.add_argument("--output-dir", default="drift-output")
    p.add_argument("--fat-threshold", type=float, default=DEFAULT_THRESHOLDS["fat"])
    p.add_argument("--snf-threshold", type=float, default=DEFAULT_THRESHOLDS["snf"])
    p.add_argument("--method", choices=["cusum", "rolling"], default="cusum")
    p.add_argument("--h-sigmas", type=float, default=5.0, help="CUSUM decision limit in noise SDs.")
    p.add_argument("--window", type=int, default=5, help="Rolling-mean window in days.")
    p.add_argument("--write-example", metavar="CSV", help="Write a synthetic paired CSV with a planted offset and exit.")
    args = p.parse_args(argv)
    if args.write_example:
        pairs, truth = generate_drift_data()
        Path(args.write_example).parent.mkdir(parents=True, exist_ok=True)
        pairs.to_csv(args.write_example, index=False)
        print(json.dumps({"csv": args.write_example, "truth": truth}, indent=2))
        return 0
    if not args.pairs:
        p.error("--pairs is required (or use --write-example CSV)")
    thresholds = {"fat": args.fat_threshold, "snf": args.snf_threshold}
    results = analyze_pairs(read_pairs(args.pairs), thresholds, args.method, args.h_sigmas, args.window)
    paths = write_outputs(results, thresholds, args.method, args.output_dir)
    print(json.dumps({"flagged": [asdict(r) for r in results if r.flagged], "outputs": paths}, indent=2, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
