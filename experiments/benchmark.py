"""M1 - in-silico detection benchmark.

Builds history exactly as :func:`pipeline.run_pipeline` does (prior months only), injects
adulteration into random records of a target month and measures how often the engine
produces a reportable signal, together with the false-alarm rate on clean records.

Adulteration scenarios (``level`` is the fraction of the milk replaced or removed):

``water``
    Plain dilution: fat and CLR scale by ``(1 - level)``; quantity rises by ``1/(1 - level)``.
``water_solids``
    Dilution with solids added to restore CLR: fat falls and quantity rises, CLR is unchanged.
``skim_solids``
    Fat removed (skimming) and a solids booster raises CLR by ``10 * level``.

SNF is always recomputed so that it moves with CLR and fat exactly as the formula
``SNF = 0.25*CLR + 0.22*fat + 0.72`` implies (the record's own formula residual is kept).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import pipeline
from experiments.common import (
    fmt_rate,
    history_month_stats,
    load_month_frames,
    reportable_keys,
    snf_from_clr_fat,
    wilson_interval,
)
from experiments.synthetic import CLASS_PROFILES, NoiseConfig, SyntheticConfig, generate_dataset

SCENARIOS: tuple[str, ...] = ("water", "water_solids", "skim_solids")
DEFAULT_LEVELS: tuple[float, ...] = (0.03, 0.05, 0.10, 0.15, 0.20, 0.25)
PASS_SCENARIO = "water"
PASS_LEVEL = 0.10
PASS_DETECTION = 0.90
PASS_FALSE_ALARM = 0.01

AnalyzeFn = Callable[[pd.DataFrame, pd.DataFrame], dict]


def _default_analyze(month_df: pd.DataFrame, history: pd.DataFrame) -> dict:
    return pipeline.analyze_month(month_df, historical_month_stats=history)


def adulterate(frame: pd.DataFrame, index: Sequence[int], scenario: str, level: float) -> pd.DataFrame:
    """Return a copy of ``frame`` with ``scenario`` at ``level`` applied to rows ``index``."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario {scenario!r}; choose from {SCENARIOS}")
    out = frame.copy()
    idx = list(index)
    if not idx:
        return out
    keep = 1.0 - level
    old_clr = out.loc[idx, "clr"].to_numpy(dtype=float)
    old_fat = out.loc[idx, "fat_pct"].to_numpy(dtype=float)
    old_snf = out.loc[idx, "snf_pct"].to_numpy(dtype=float)
    new_fat = old_fat * keep
    new_clr = old_clr.copy()
    qty = out.loc[idx, "qty"].to_numpy(dtype=float)
    if scenario == "water":
        new_clr = old_clr * keep
        qty = qty / keep
    elif scenario == "water_solids":
        qty = qty / keep
    else:  # skim_solids
        new_clr = old_clr + 10 * level
    residual = old_snf - snf_from_clr_fat(old_clr, old_fat)
    out.loc[idx, "fat_pct"] = np.round(new_fat, 2)
    out.loc[idx, "clr"] = np.round(new_clr, 1)
    out.loc[idx, "snf_pct"] = np.round(snf_from_clr_fat(new_clr, new_fat) + residual, 2)
    out.loc[idx, "qty"] = np.round(qty, 1)
    return out


def infer_milk_classes(history_stats: pd.DataFrame) -> dict[int, str]:
    """Infer a milk class per DCS from baseline fat and CLR (nearest class centroid).

    Uses record-weighted prior-month means; distance is ``|fat - fat_c| + 0.5*|CLR - CLR_c|``
    to the cow / mixed / buffalo centroids in :data:`experiments.synthetic.CLASS_PROFILES`.
    """
    if history_stats is None or not len(history_stats):
        return {}
    result: dict[int, str] = {}
    for dcs, group in history_stats.groupby("dcs"):
        weights = group["record_count"].astype(float)
        fat = float(np.average(group["fat_pct_mean"], weights=weights))
        clr = float(np.average(group["clr_mean"], weights=weights))
        result[int(dcs)] = min(
            CLASS_PROFILES, key=lambda c: abs(fat - CLASS_PROFILES[c][0]) + 0.5 * abs(clr - CLASS_PROFILES[c][1])
        )
    return result


def read_class_map(path: str | Path) -> dict[int, str]:
    """Read a CSV with columns ``dcs,class`` (class is any label, e.g. cow/mixed/buffalo)."""
    frame = pd.read_csv(path)
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    if not {"dcs", "class"} <= set(frame.columns):
        raise ValueError("Class map CSV needs columns: dcs, class")
    return {int(d): str(c).strip().lower() for d, c in zip(frame["dcs"], frame["class"], strict=True)}


@dataclass
class SeedOutcome:
    """Raw per-seed counts: injected/detected per cell, and clean records/flags per class."""

    detection: list[dict]
    clean: list[dict]


def evaluate_seed(
    history_stats: pd.DataFrame,
    target: pd.DataFrame,
    classes: dict[int, str],
    seed: int,
    scenarios: Sequence[str] = SCENARIOS,
    levels: Sequence[float] = DEFAULT_LEVELS,
    per_society: int = 3,
    analyze: AnalyzeFn = _default_analyze,
) -> SeedOutcome:
    """Run the clean month and every scenario x level cell once for one random seed.

    Only societies that have prior-month history are injected (the engine cannot screen
    a society without a baseline by design); ``per_society`` records are drawn per society.
    """
    target = target.reset_index(drop=True)
    keyed = list(zip(target["facility"].astype(str), target["serial_no"].astype(int), strict=True))
    target_class = target["dcs"].astype(int).map(classes).fillna("unclassified")
    known = set(history_stats["dcs"].astype(int)) if len(history_stats) else set()
    eligible = target[target["dcs"].astype(int).isin(known)]

    clean_hits = reportable_keys(analyze(target, history_stats))
    clean_flag = np.array([k in clean_hits for k in keyed])
    clean_rows = [
        {"seed": seed, "dcs": int(dcs), "class": str(target_class.loc[idx[0]]), "records": len(idx), "flagged": int(clean_flag[idx].sum())}
        for dcs, idx in ((d, g.index.to_numpy()) for d, g in target.groupby(target["dcs"].astype(int)))
    ]

    rng = np.random.default_rng(seed)
    detection_rows: list[dict] = []
    for scenario in scenarios:
        for level in levels:
            picks: list[int] = []
            for _, group in eligible.groupby("dcs"):
                n = min(per_society, len(group))
                picks.extend(rng.choice(group.index.to_numpy(), size=n, replace=False).tolist())
            mutated = adulterate(target, picks, scenario, level)
            hits = reportable_keys(analyze(mutated, history_stats))
            counts: dict[int, list] = {}
            for i in picks:
                society = int(target["dcs"].iloc[i])
                tally = counts.setdefault(society, [str(target_class.iloc[i]), 0, 0])
                tally[1] += 1
                tally[2] += int(keyed[i] in hits)
            for society, (cls, injected, detected) in sorted(counts.items()):
                detection_rows.append(
                    {"seed": seed, "dcs": society, "scenario": scenario, "level": level, "class": cls,
                     "injected": injected, "detected": detected}
                )
    return SeedOutcome(detection=detection_rows, clean=clean_rows)


BOOTSTRAP_RESAMPLES = 2000


def cluster_bootstrap_interval(
    events: np.ndarray, trials: np.ndarray, resamples: int = BOOTSTRAP_RESAMPLES, seed: int = 0
) -> tuple[float, float]:
    """95% percentile interval for sum(events)/sum(trials), resampling whole clusters.

    A cluster is one (seed, society): its records share a baseline, so they are not independent.
    Falls back to the Wilson interval when there are fewer than two clusters.
    """
    events, trials = np.asarray(events, dtype=float), np.asarray(trials, dtype=float)
    n = len(events)
    if n < 2 or trials.sum() == 0:
        return wilson_interval(int(events.sum()), int(trials.sum()))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(resamples, n))
    t = trials[idx].sum(axis=1)
    rates = np.where(t > 0, events[idx].sum(axis=1) / np.where(t > 0, t, 1), np.nan)
    lo, hi = np.nanpercentile(rates, [2.5, 97.5])
    return float(lo), float(hi)


def aggregate(outcomes: Sequence[SeedOutcome]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pool seeds into detection and false-alarm tables with 95% cluster-bootstrap intervals.

    Records within one (seed, society) share a baseline (and a society-month), so they are far from
    independent: the effective sample size is closer to seeds x societies than to the number of records.
    ``ci_low``/``ci_high`` therefore come from a bootstrap that resamples whole (seed, society) clusters.
    The record-level Wilson interval (which treats every record as an independent trial and is too
    narrow here) is kept as ``wilson_low``/``wilson_high`` for comparison only.
    """
    det = pd.DataFrame([r for o in outcomes for r in o.detection])
    cln = pd.DataFrame([r for o in outcomes for r in o.clean])
    det_rows = []
    if len(det):
        grouped = det.groupby(["scenario", "level", "class"], sort=False)[["injected", "detected"]].sum().reset_index()
        for rec in grouped.to_dict("records"):
            wlo, whi = wilson_interval(int(rec["detected"]), int(rec["injected"]))
            cells = det[(det["scenario"] == rec["scenario"]) & (det["level"] == rec["level"]) & (det["class"] == rec["class"])]
            lo, hi = cluster_bootstrap_interval(cells["detected"].to_numpy(), cells["injected"].to_numpy())
            det_rows.append({**rec, "rate": rec["detected"] / rec["injected"], "ci_low": lo, "ci_high": hi,
                             "wilson_low": wlo, "wilson_high": whi, "clusters": len(cells)})
    fa_rows = []
    if len(cln):
        grouped = cln.groupby("class")[["records", "flagged"]].sum().reset_index()
        total = {"class": "all", "records": int(grouped["records"].sum()), "flagged": int(grouped["flagged"].sum())}
        for rec in [*grouped.to_dict("records"), total]:
            wlo, whi = wilson_interval(int(rec["flagged"]), int(rec["records"]))
            cells = cln if rec["class"] == "all" else cln[cln["class"] == rec["class"]]
            lo, hi = cluster_bootstrap_interval(cells["flagged"].to_numpy(), cells["records"].to_numpy())
            fa_rows.append({**rec, "rate": rec["flagged"] / rec["records"] if rec["records"] else float("nan"),
                            "ci_low": lo, "ci_high": hi, "wilson_low": wlo, "wilson_high": whi, "clusters": len(cells)})
    return pd.DataFrame(det_rows), pd.DataFrame(fa_rows)


def pass_mark(detection: pd.DataFrame, false_alarms: pd.DataFrame) -> dict:
    """Evaluate the pass mark: >=90% detection of 10% water in every class at <=1% false alarms."""
    cells = detection[(detection["scenario"] == PASS_SCENARIO) & (np.isclose(detection["level"], PASS_LEVEL))]
    per_class = {r["class"]: float(r["rate"]) for r in cells.to_dict("records")}
    fa_all = false_alarms[false_alarms["class"] == "all"]
    fa_rate = float(fa_all["rate"].iloc[0]) if len(fa_all) else float("nan")
    evaluable = bool(per_class) and not np.isnan(fa_rate)
    detection_ok = evaluable and all(rate >= PASS_DETECTION for rate in per_class.values())
    false_alarm_ok = evaluable and fa_rate <= PASS_FALSE_ALARM
    return {
        "evaluable": evaluable,
        "water_10pct_detection_by_class": per_class,
        "false_alarm_rate": fa_rate,
        "detection_ok": bool(detection_ok),
        "false_alarm_ok": bool(false_alarm_ok),
        "passed": bool(detection_ok and false_alarm_ok),
    }


def build_results_csv(detection: pd.DataFrame, false_alarms: pd.DataFrame) -> pd.DataFrame:
    """Return one long-form results table (``kind`` is ``detection`` or ``false_alarm``)."""
    det = detection.rename(columns={"injected": "n", "detected": "events"}).assign(kind="detection")
    fa = false_alarms.rename(columns={"records": "n", "flagged": "events"}).assign(kind="false_alarm", scenario="clean", level=0.0)
    columns = ["kind", "scenario", "level", "class", "n", "events", "rate", "ci_low", "ci_high"]
    return pd.concat([det[columns], fa[columns]], ignore_index=True)


def render_markdown(
    detection: pd.DataFrame, false_alarms: pd.DataFrame, verdict: dict, meta: dict
) -> str:
    """Render the markdown summary."""
    lines = ["# M1 detection benchmark", ""]
    lines += [
        f"- Data source: {meta['source']}",
        f"- Seeds: {meta['seeds']}; records injected per society per cell: {meta['per_society']}",
        f"- Engine methodology: `{getattr(pipeline, 'METHODOLOGY_VERSION', 'unknown')}`",
        "",
        "## Pass mark",
        "",
        f"Target: at least {PASS_DETECTION:.0%} detection of {PASS_LEVEL:.0%} water in every milk class "
        f"with at most {PASS_FALSE_ALARM:.0%} false alarms on clean records.",
        "",
    ]
    if not verdict["evaluable"]:
        lines.append("**NOT EVALUABLE** (10% water level or clean records missing from this run).")
    else:
        for cls, rate in sorted(verdict["water_10pct_detection_by_class"].items()):
            ok = "ok" if rate >= PASS_DETECTION else "BELOW TARGET"
            lines.append(f"- 10% water detection, {cls}: {rate:.1%} ({ok})")
        ok = "ok" if verdict["false_alarm_ok"] else "ABOVE TARGET"
        lines.append(f"- False alarms on clean records: {verdict['false_alarm_rate']:.2%} ({ok})")
        lines += ["", f"**Overall: {'PASS' if verdict['passed'] else 'FAIL'}**"]
    lines += ["", "## Detection rate (95% cluster-bootstrap interval over seed x society)", ""]
    classes = sorted(detection["class"].unique())
    for scenario in SCENARIOS:
        sub = detection[detection["scenario"] == scenario]
        if not len(sub):
            continue
        lines += [f"### {scenario}", "", "| Level | " + " | ".join(classes) + " |", "|---|" + "---|" * len(classes)]
        for level in sorted(sub["level"].unique()):
            cells = []
            for cls in classes:
                row = sub[(sub["level"] == level) & (sub["class"] == cls)]
                cells.append(fmt_rate(int(row["detected"].iloc[0]), int(row["injected"].iloc[0])) if len(row) else "n/a")
            lines.append(f"| {level:.0%} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["## False alarms on clean records", "", "| Class | Rate |", "|---|---|"]
    for rec in false_alarms.to_dict("records"):
        lines.append(f"| {rec['class']} | {fmt_rate(int(rec['flagged']), int(rec['records']))} |")
    lines += [
        "",
        "## Caveats",
        "",
        "- Injection is an idealised model of adulteration; real adulteration is messier.",
        "- Intervals are 95% cluster-bootstrap intervals over (seed, society): records within a society-month share a baseline, so the effective sample size is closer to seeds x societies than to the number of records. Record-level Wilson intervals would be too narrow.",
        "- Only societies with prior-month history are injected; the engine cannot screen others.",
        "- A signal is a prompt for confirmatory testing, not evidence of a specific adulterant.",
    ]
    if meta.get("class_note"):
        lines.append(f"- {meta['class_note']}")
    return "\n".join(lines) + "\n"


def plot_detection(detection: pd.DataFrame, path: str | Path) -> Path:
    """Save a PNG with one panel per scenario: detection vs level, one line per milk class."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    scenarios = [s for s in SCENARIOS if (detection["scenario"] == s).any()]
    fig, axes = plt.subplots(1, len(scenarios), figsize=(5 * len(scenarios), 4), sharey=True, squeeze=False)
    for ax, scenario in zip(axes[0], scenarios, strict=True):
        sub = detection[detection["scenario"] == scenario]
        for cls, grp in sub.groupby("class"):
            grp = grp.sort_values("level")
            x = grp["level"] * 100
            ax.plot(x, grp["rate"] * 100, marker="o", label=cls)
            ax.fill_between(x, grp["ci_low"] * 100, grp["ci_high"] * 100, alpha=0.15)
        ax.axhline(PASS_DETECTION * 100, color="grey", linestyle="--", linewidth=1)
        ax.set_title(scenario)
        ax.set_xlabel("Adulteration level (%)")
        ax.set_ylim(0, 102)
        ax.grid(alpha=0.3)
    axes[0][0].set_ylabel("Detection rate (%)")
    axes[0][-1].legend(title="Milk class", loc="lower right")
    fig.suptitle("Detection rate by scenario, level and milk class (95% CI)")
    fig.tight_layout()
    out = Path(path)
    fig.savefig(out, dpi=130)
    plt.close(fig)
    return out


def run_benchmark(
    *,
    source_dir: str | Path | None = None,
    class_map: dict[int, str] | None = None,
    target: tuple[int, int] | None = None,
    seeds: int = 20,
    base_seed: int = 0,
    levels: Sequence[float] = DEFAULT_LEVELS,
    scenarios: Sequence[str] = SCENARIOS,
    per_society: int = 3,
    synthetic: SyntheticConfig | None = None,
    analyze: AnalyzeFn = _default_analyze,
) -> dict:
    """Run the benchmark and return tables, verdict and metadata (no files written)."""
    outcomes: list[SeedOutcome] = []
    class_note = ""
    if source_dir is None:
        config = synthetic or SyntheticConfig()
        for k in range(seeds):
            seed = base_seed + k
            data = generate_dataset(config, seed)
            hist = history_month_stats(data.history)
            outcomes.append(evaluate_seed(hist, data.target, data.classes, seed, scenarios, levels, per_society, analyze))
        source = f"built-in synthetic generator ({config.societies_per_class} societies x {'/'.join(config.classes)}, regenerated per seed)"
    else:
        frames = load_month_frames(source_dir)
        periods = sorted(frames)
        target = target or periods[-1]
        if target not in frames:
            raise ValueError(f"Target month {target[0]}-{target[1]:02d} not found in {source_dir}")
        prior = [frames[p] for p in periods if p < target]
        if len(prior) < pipeline.MIN_TOTAL_PRIOR_MONTHS:
            raise ValueError(
                f"Need at least {pipeline.MIN_TOTAL_PRIOR_MONTHS} months before the target month; found {len(prior)}."
            )
        hist = history_month_stats(prior)
        classes = dict(class_map) if class_map else infer_milk_classes(hist)
        class_note = "Milk class from supplied DCS mapping." if class_map else "Milk class inferred from baseline fat/CLR (nearest centroid)."
        for facility, tdf in frames[target].groupby("facility", sort=True):
            tdf = tdf.reset_index(drop=True)
            fac_hist = hist[hist["facility"] == facility] if len(hist) else hist
            for k in range(seeds):
                outcomes.append(
                    evaluate_seed(fac_hist, tdf, classes, base_seed + k, scenarios, levels, per_society, analyze)
                )
        source = f"workbooks in {source_dir}, target month {target[0]}-{target[1]:02d}, {len(prior)} prior months"
    detection, false_alarms = aggregate(outcomes)
    verdict = pass_mark(detection, false_alarms)
    meta = {"source": source, "seeds": seeds, "per_society": per_society, "class_note": class_note}
    return {"detection": detection, "false_alarms": false_alarms, "verdict": verdict, "meta": meta}


def write_outputs(result: dict, output_dir: str | Path, chart: bool = True) -> dict[str, str]:
    """Write CSV, markdown and (optionally) PNG into ``output_dir``; return their paths."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {"csv": out / "benchmark_results.csv", "markdown": out / "benchmark_summary.md"}
    build_results_csv(result["detection"], result["false_alarms"]).to_csv(paths["csv"], index=False)
    paths["markdown"].write_text(
        render_markdown(result["detection"], result["false_alarms"], result["verdict"], result["meta"]), encoding="utf-8"
    )
    if chart and len(result["detection"]):
        paths["chart"] = plot_detection(result["detection"], out / "benchmark_detection.png")
    return {k: str(v) for k, v in paths.items()}


def _levels(text: str) -> list[float]:
    values = [float(x) for x in text.split(",") if x.strip()]
    return [v / 100 if v > 1 else v for v in values]


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``milk-quality-benchmark``."""
    p = argparse.ArgumentParser(description="M1: in-silico adulteration detection benchmark.")
    p.add_argument("--source-dir", help="Folder of real monthly workbooks; omit to use the synthetic generator.")
    p.add_argument("--class-map", help="CSV with columns dcs,class (real data only); default: infer from fat/CLR.")
    p.add_argument("--target", help="Target month YYYY-MM for real data (default: latest).")
    p.add_argument("--output-dir", default="benchmark-output")
    p.add_argument("--seeds", type=int, default=20, help="Number of random seeds (default 20).")
    p.add_argument("--base-seed", type=int, default=0)
    p.add_argument("--levels", default="3,5,10,15,20,25", help="Comma list of adulteration levels in percent.")
    p.add_argument("--scenarios", default=",".join(SCENARIOS))
    p.add_argument("--per-society", type=int, default=3, help="Records injected per society per cell.")
    p.add_argument("--societies-per-class", type=int, default=8, help="Synthetic: societies per milk class.")
    p.add_argument("--classes", default="cow,mixed,buffalo", help="Synthetic: milk classes to simulate.")
    p.add_argument("--fat-sd", type=float, default=NoiseConfig.fat_sd, help="Synthetic: per-record fat noise SD.")
    p.add_argument("--clr-sd", type=float, default=NoiseConfig.clr_sd, help="Synthetic: per-record CLR noise SD.")
    p.add_argument("--qty-rel-sd", type=float, default=NoiseConfig.qty_rel_sd, help="Synthetic: relative quantity SD.")
    p.add_argument("--no-chart", action="store_true", help="Skip the PNG chart.")
    p.add_argument("--fail-on-miss", action="store_true", help="Exit 1 when the pass mark is not met.")
    args = p.parse_args(argv)

    target = None
    if args.target:
        year, month = args.target.split("-")
        target = (int(year), int(month))
    synthetic = SyntheticConfig(
        classes=tuple(c.strip() for c in args.classes.split(",") if c.strip()),
        societies_per_class=args.societies_per_class,
        noise=NoiseConfig(fat_sd=args.fat_sd, clr_sd=args.clr_sd, qty_rel_sd=args.qty_rel_sd),
    )
    result = run_benchmark(
        source_dir=args.source_dir,
        class_map=read_class_map(args.class_map) if args.class_map else None,
        target=target,
        seeds=args.seeds,
        base_seed=args.base_seed,
        levels=_levels(args.levels),
        scenarios=[s.strip() for s in args.scenarios.split(",") if s.strip()],
        per_society=args.per_society,
        synthetic=synthetic,
    )
    paths = write_outputs(result, args.output_dir, chart=not args.no_chart)
    verdict = result["verdict"]
    print(json.dumps({"verdict": verdict, "outputs": paths}, indent=2, default=float))
    print("PASS MARK:", "PASS" if verdict["passed"] else ("FAIL" if verdict["evaluable"] else "NOT EVALUABLE"))
    return 1 if args.fail_on_miss and not verdict["passed"] else 0


if __name__ == "__main__":
    sys.exit(main())
