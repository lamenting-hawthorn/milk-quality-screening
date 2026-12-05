"""Evaluation harness and ``farmer-screening-eval`` CLI (synthetic data only).

For every fraud type x level cell the harness generates a society that contains
*only* that cell's episodes (plus clean farmers) so that detection rate, alerts
per society per day, precision, false-alarm rate on clean farmer-days and
time-to-detect are all well defined for the cell. A separate "mixed" scenario
adds whole-society events (analyser calibration offset, weather/feed shift).

Everything is measured on data produced by ``farmer_screening.synth``. These
numbers describe the method under the generator's assumptions, not field
performance.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from farmer_screening.engine import EngineConfig, ScreeningEngine
from farmer_screening.naive import FSSAI_STYLE_MINIMA, naive_alerts
from farmer_screening.schema import DISCLAIMER, METHODOLOGY_VERSION
from farmer_screening.synth import (
    FRAUD_KINDS,
    LEVEL_BINS,
    SynthConfig,
    default_society_events,
    episodes_for_cells,
    generate,
    level_label,
)

KEYS = ["society_id", "farmer_id", "date"]
METHODS = ("screening", "naive_uncapped", "naive_capped")
ROW_CAP = 5


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centre - half), min(1.0, centre + half))


def farmer_day_truth(data) -> pd.DataFrame:
    """One row per farmer-day with fraud / episode / society-event truth."""
    r = data.records
    g = r.groupby(KEYS, as_index=False).agg(
        fraud_day=("truth_is_fraud", "max"),
        society_event=("truth_society_event", "max"),
        episode_id=("truth_episode_id", "max"),
    )
    g["in_episode"] = False
    g["episode_id"] = g["episode_id"].where(g["fraud_day"], -1)
    ep = data.episodes
    if len(ep):
        # a farmer-day counts as "in episode" anywhere inside [first, last] fraudulent day
        eps = ep[["episode_id", "society_id", "farmer_id", "start_date", "end_date"]]
        merged = g[KEYS].reset_index().merge(eps, on=["society_id", "farmer_id"], how="left")
        hit = merged[(merged["date"] >= merged["start_date"]) & (merged["date"] <= merged["end_date"])]
        g.loc[hit["index"].to_numpy(), "in_episode"] = True
        g["window_episode"] = -1
        g.loc[hit["index"].to_numpy(), "window_episode"] = hit["episode_id"].to_numpy()
    else:
        g["window_episode"] = -1
    g["clean"] = ~g["in_episode"] & ~g["society_event"]
    return g


def score_method(
    truth: pd.DataFrame, episodes: pd.DataFrame, alerts: pd.DataFrame, eval_start, n_days: int, n_societies: int = 1
):
    """Metrics for one method over the evaluation window (dates >= eval_start)."""
    t = truth[truth["date"] >= eval_start]
    a = alerts[alerts["date"] >= eval_start][KEYS].drop_duplicates() if len(alerts) else pd.DataFrame(columns=KEYS)
    a = a.merge(t[KEYS + ["in_episode", "society_event", "clean", "window_episode", "fraud_day"]], on=KEYS, how="inner")
    n_alerts = len(a)
    ep = episodes[episodes["end_date"] >= eval_start] if len(episodes) else episodes
    out = {
        "n_alerts": n_alerts,
        "alerts_per_society_day": n_alerts / max(1, n_days * n_societies),
        "precision": float(a["in_episode"].mean()) if n_alerts else float("nan"),
        "tp_alerts": int(a["in_episode"].sum()),
        "false_alarm_rate_clean": float(a["clean"].sum() / max(1, t["clean"].sum())),
        "false_alarms_clean": int(a["clean"].sum()),
        "clean_farmer_days": int(t["clean"].sum()),
        "alerts_on_society_event_days": int((a["society_event"] & ~a["in_episode"]).sum()),
        "society_event_farmer_days": int((t["society_event"] & ~t["in_episode"]).sum()),
        "fraud_farmer_days": int(t["fraud_day"].sum()),
        "fraud_days_alerted": int(a["fraud_day"].sum()),
    }
    out["day_recall"] = (
        out["fraud_days_alerted"] / out["fraud_farmer_days"] if out["fraud_farmer_days"] else float("nan")
    )
    ttds, detected = [], 0
    first = a[a["window_episode"] >= 0].groupby("window_episode")
    first_dates = (
        first.apply(lambda g: g["date"].min(), include_groups=False) if n_alerts else pd.Series(dtype="datetime64[ns]")
    )
    for row in ep.itertuples():
        d = first_dates.get(row.episode_id, pd.NaT)
        if pd.notna(d):
            detected += 1
            ttds.append((d - row.start_date).days)
    out["n_episodes"] = int(len(ep))
    out["episodes_detected"] = detected
    out["detection_rate"] = detected / len(ep) if len(ep) else float("nan")
    lo, hi = wilson(detected, len(ep))
    out["detection_ci_lo"], out["detection_ci_hi"] = lo, hi
    out["median_ttd_days"] = float(np.median(ttds)) if ttds else float("nan")
    out["mean_ttd_days"] = float(np.mean(ttds)) if ttds else float("nan")
    return out


def run_one(data, engine_cfg: EngineConfig, eval_offset: int | None = None):
    """Run screening and both naive variants on one generated society."""
    cfg = data.config
    records = data.screening_input()
    result = ScreeningEngine(engine_cfg).run(records)
    truth = farmer_day_truth(data)
    eval_start = pd.Timestamp(cfg.start) + pd.Timedelta(days=cfg.warmup_days if eval_offset is None else eval_offset)
    n_days = int(truth[truth["date"] >= eval_start]["date"].nunique())
    alerts = {
        "screening": result.alerts,
        "naive_uncapped": naive_alerts(records, cap=None),
        "naive_capped": naive_alerts(records, cap=ROW_CAP),
    }
    metrics = {m: score_method(truth, data.episodes, alerts[m], eval_start, n_days) for m in METHODS}
    return metrics, result, truth, eval_start


def _agg(rows: list[dict]) -> dict:
    """Pool metrics across seeds by summing counts and recomputing rates."""
    c = lambda k: int(sum(r[k] for r in rows))  # noqa: E731
    out = {k: c(k) for k in ("n_alerts", "tp_alerts", "false_alarms_clean", "clean_farmer_days", "alerts_on_society_event_days",
                             "society_event_farmer_days", "fraud_farmer_days", "fraud_days_alerted", "n_episodes", "episodes_detected")}  # fmt: skip
    days = sum(r["_days"] for r in rows)
    out["alerts_per_society_day"] = out["n_alerts"] / max(1, days)
    out["precision"] = out["tp_alerts"] / out["n_alerts"] if out["n_alerts"] else float("nan")
    out["false_alarm_rate_clean"] = out["false_alarms_clean"] / max(1, out["clean_farmer_days"])
    out["day_recall"] = (
        out["fraud_days_alerted"] / out["fraud_farmer_days"] if out["fraud_farmer_days"] else float("nan")
    )
    out["detection_rate"] = out["episodes_detected"] / out["n_episodes"] if out["n_episodes"] else float("nan")
    out["detection_ci_lo"], out["detection_ci_hi"] = wilson(out["episodes_detected"], out["n_episodes"])
    ttd = [x for r in rows for x in r["_ttds"]]
    out["median_ttd_days"] = float(np.median(ttd)) if ttd else float("nan")
    out["mean_ttd_days"] = float(np.mean(ttd)) if ttd else float("nan")
    out["prevalence_fraud_day"] = out["fraud_farmer_days"] / max(1, out["clean_farmer_days"] + out["fraud_farmer_days"])
    return out


def _with_ttds(metrics, data, truth, eval_start, alerts_by_method):
    """Attach per-episode TTD lists so seeds can be pooled."""
    ep = data.episodes
    for m, al in alerts_by_method.items():
        ttds = []
        if len(al) and len(ep):
            a = al[al["date"] >= eval_start][KEYS].drop_duplicates().merge(truth[KEYS + ["window_episode"]], on=KEYS)
            first = a[a["window_episode"] >= 0].groupby("window_episode")["date"].min()
            for row in ep[ep["end_date"] >= eval_start].itertuples():
                if row.episode_id in first.index:
                    ttds.append((first[row.episode_id] - row.start_date).days)
        metrics[m]["_ttds"] = ttds
        metrics[m]["_days"] = int(truth[truth["date"] >= eval_start]["date"].nunique())
    return metrics


def run_cell(kind, lo, hi, seeds, n_farmers, per_cell, engine_cfg, base_seed):
    rows = {m: [] for m in METHODS}
    for s in seeds:
        cfg = SynthConfig(
            seed=base_seed + s,
            n_farmers=n_farmers,
            episodes=tuple(e for e in episodes_for_cells(per_cell, (kind,)) if (e.level_lo, e.level_hi) == (lo, hi)),
        )
        data = generate(cfg)
        metrics, result, truth, eval_start = run_one(data, engine_cfg)
        records = data.screening_input()
        alerts = {
            "screening": result.alerts,
            "naive_uncapped": naive_alerts(records),
            "naive_capped": naive_alerts(records, cap=ROW_CAP),
        }
        metrics = _with_ttds(metrics, data, truth, eval_start, alerts)
        for m in METHODS:
            rows[m].append(metrics[m])
    return {m: _agg(rows[m]) for m in METHODS}


def run_clean(seeds, n_farmers, engine_cfg, base_seed):
    rows = {m: [] for m in METHODS}
    for s in seeds:
        data = generate(SynthConfig(seed=base_seed + s, n_farmers=n_farmers, episodes=()))
        metrics, result, truth, eval_start = run_one(data, engine_cfg)
        records = data.screening_input()
        alerts = {
            "screening": result.alerts,
            "naive_uncapped": naive_alerts(records),
            "naive_capped": naive_alerts(records, cap=ROW_CAP),
        }
        metrics = _with_ttds(metrics, data, truth, eval_start, alerts)
        for m in METHODS:
            rows[m].append(metrics[m])
    return {m: _agg(rows[m]) for m in METHODS}


def run_mixed(seeds, n_farmers, engine_cfg, base_seed, n_episodes=40):
    """Mixed fraud plus society events; also checks the society-level separation."""
    rows = {m: [] for m in METHODS}
    soc = []
    for s in seeds:
        cfg = SynthConfig(
            seed=base_seed + s,
            n_farmers=n_farmers,
            n_mixed_episodes=n_episodes,
            society_events=default_society_events(244),
        )
        data = generate(cfg)
        metrics, result, truth, eval_start = run_one(data, engine_cfg)
        records = data.screening_input()
        alerts = {
            "screening": result.alerts,
            "naive_uncapped": naive_alerts(records),
            "naive_capped": naive_alerts(records, cap=ROW_CAP),
        }
        metrics = _with_ttds(metrics, data, truth, eval_start, alerts)
        for m in METHODS:
            rows[m].append(metrics[m])
        sd = result.society_days.set_index("date")
        for ev in data.events.itertuples():
            days = pd.date_range(ev.start_date, ev.end_date)
            flags = sd["society_shift"].reindex(days).fillna(False).astype(bool)
            first = flags.idxmax() if flags.any() else pd.NaT
            outside = sd[(sd["society_shift"]) & ~sd.index.isin(days)]
            soc.append(
                {
                    "seed": s, "kind": ev.kind, "event_days": len(days), "days_flagged": int(flags.sum()),
                    "days_to_flag": (first - pd.Timestamp(ev.start_date)).days if pd.notna(first) else float("nan"),
                    "flagged_days_outside_any_event": int(len(outside[~outside.index.isin(_all_event_days(data))])),
                }
            )  # fmt: skip
    return {m: _agg(rows[m]) for m in METHODS}, pd.DataFrame(soc)


def _all_event_days(data):
    days = []
    for ev in data.events.itertuples():
        days.extend(pd.date_range(ev.start_date, ev.end_date))
    return set(days)


# ------------------------------------------------------------------------ reporting
COLS = ["n_episodes", "episodes_detected", "detection_rate", "detection_ci_lo", "detection_ci_hi", "day_recall",
        "alerts_per_society_day", "precision", "false_alarm_rate_clean", "median_ttd_days", "mean_ttd_days",
        "n_alerts", "tp_alerts", "false_alarms_clean", "clean_farmer_days", "fraud_farmer_days", "prevalence_fraud_day"]  # fmt: skip


def evaluate(
    out_dir: Path,
    seeds: int,
    n_farmers: int,
    per_cell: int,
    engine_cfg: EngineConfig,
    base_seed: int,
    log=print,
    mv_ablation=False,
):
    out_dir.mkdir(parents=True, exist_ok=True)
    seed_list = list(range(seeds))
    rows = []
    t0 = time.time()
    clean = run_clean(seed_list, n_farmers, engine_cfg, base_seed + 5000)
    for m, v in clean.items():
        rows.append(
            {"scenario": "clean_only", "kind": "none", "level": "-", "method": m, **{c: v.get(c) for c in COLS}}
        )
    for kind in FRAUD_KINDS:
        for lo, hi in LEVEL_BINS[kind]:
            res = run_cell(kind, lo, hi, seed_list, n_farmers, per_cell, engine_cfg, base_seed)
            for m, v in res.items():
                rows.append(
                    {
                        "scenario": "cell",
                        "kind": kind,
                        "level": level_label(lo, hi),
                        "method": m,
                        **{c: v.get(c) for c in COLS},
                    }
                )
            log(f"  {kind:13s} {level_label(lo, hi):7s} screening detect={res['screening']['detection_rate']:.2f} naive={res['naive_uncapped']['detection_rate']:.2f}  ({time.time() - t0:.0f}s)")  # fmt: skip
    mixed, soc = run_mixed(seed_list, n_farmers, engine_cfg, base_seed + 9000)
    for m, v in mixed.items():
        rows.append(
            {
                "scenario": "mixed_with_society_events",
                "kind": "all",
                "level": "-",
                "method": m,
                **{c: v.get(c) for c in COLS},
            }
        )
        rows[-1]["alerts_on_society_event_days"] = v["alerts_on_society_event_days"]
        rows[-1]["society_event_farmer_days"] = v["society_event_farmer_days"]
    table = pd.DataFrame(rows)
    ablation = None
    if mv_ablation:
        ab = []
        for backend in ("none", "mahalanobis", "iforest"):
            try:
                cfgb = EngineConfig(**{**engine_cfg.__dict__, "mv_backend": backend})
                res, _ = run_mixed(seed_list, n_farmers, cfgb, base_seed + 9000)
            except RuntimeError as exc:
                log(f"  skipping {backend}: {exc}")
                continue
            v = res["screening"]
            ab.append({"mv_backend": backend, **{c: v[c] for c in ("detection_rate", "day_recall", "alerts_per_society_day", "precision", "false_alarm_rate_clean", "median_ttd_days")}})  # fmt: skip
        ablation = pd.DataFrame(ab)
    table.to_csv(out_dir / "per_cell_metrics.csv", index=False)
    soc.to_csv(out_dir / "society_event_checks.csv", index=False)
    if ablation is not None:
        ablation.to_csv(out_dir / "multivariate_ablation.csv", index=False)
    write_markdown(out_dir / "report.md", table, soc, ablation, seeds, n_farmers, per_cell, engine_cfg)
    try:
        write_plot(out_dir / "evaluation.png", table)
    except ImportError:
        log("matplotlib not installed; skipping PNG (pip install '.[reporting]')")
    return table, soc, ablation


def _fmt(v, kind="f2"):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "-"
    if kind == "pct":
        return f"{v * 100:.0f}%"
    if kind == "pct2":
        return f"{v * 100:.2f}%"
    if kind == "n1":
        return f"{v:.1f}"
    return f"{v:.2f}"


def write_markdown(path, table, soc, ablation, seeds, n_farmers, per_cell, cfg):
    L = []
    L.append("# Farmer screening - synthetic evaluation\n")
    L.append(f"Methodology `{METHODOLOGY_VERSION}`. {DISCLAIMER}\n")
    L.append(
        "> **Synthetic data only.** Numbers below come from `farmer_screening.synth`, a generator written by the "
        "authors. They show how the method behaves when the generator's assumptions hold. They are not field "
        "performance and must not be quoted as accuracy on real cooperatives.\n"
    )
    L.append(
        f"Setup: {seeds} seed(s) x {n_farmers} farmers x 244 days per scenario; {per_cell} episodes per cell per seed; "
        f"alert cap {cfg.cap_per_day}/society/day; first 45 days contain no fraud and are excluded from scoring. "
        "Every cell is a separate society containing only that cell's episodes, so precision and false-alarm rates are "
        "well defined per cell. Detection = at least one alert on the cheating farmer during the episode. "
        "Time-to-detect = days from the first fraudulent reading to the first alert, over detected episodes only.\n"
    )
    L.append("Baselines: `naive_uncapped` = fixed FSSAI-style minimum fat/SNF per milk type, every breach alerts; "
             f"`naive_capped` = same rule, worst {ROW_CAP} shortfalls per society per day. Minima used: "
             + ", ".join(f"{k} fat {v[0]}/SNF {v[1]}" for k, v in FSSAI_STYLE_MINIMA.items())
             + " (illustrative, from a secondary source - verify against the regulation).\n")  # fmt: skip

    cells = table[table["scenario"] == "cell"]
    L.append("## Per fraud type x level\n")
    L.append(
        "| type | level | method | episodes | detection (95% CI) | day recall | alerts/society/day | precision | false-alarm rate (clean farmer-days) | median TTD (days) |"
    )
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for (kind, level), g in cells.groupby(["kind", "level"], sort=False):
        for r in g.itertuples():
            L.append(
                f"| {kind} | {level} | {r.method} | {r.n_episodes} | {_fmt(r.detection_rate, 'pct')} ({_fmt(r.detection_ci_lo, 'pct')}-{_fmt(r.detection_ci_hi, 'pct')}) | "
                f"{_fmt(r.day_recall, 'pct')} | {_fmt(r.alerts_per_society_day)} | {_fmt(r.precision, 'pct')} | {_fmt(r.false_alarm_rate_clean, 'pct2')} | {_fmt(r.median_ttd_days, 'n1')} |"
            )
    L.append("")
    clean = table[table["scenario"] == "clean_only"]
    L.append("## Clean society (no fraud injected)\n")
    L.append("| method | alerts/society/day | false-alarm rate (clean farmer-days) |")
    L.append("|---|---|---|")
    for r in clean.itertuples():
        L.append(f"| {r.method} | {_fmt(r.alerts_per_society_day)} | {_fmt(r.false_alarm_rate_clean, 'pct2')} |")
    L.append("")
    mixed = table[table["scenario"] == "mixed_with_society_events"]
    L.append("## Mixed fraud plus whole-society events (analyser offset, weather/feed shift)\n")
    L.append(
        "| method | episodes | detection | day recall | alerts/society/day | precision | false-alarm rate (clean) | median TTD | alerts on society-event days (no fraud) / farmer-days |"
    )
    L.append("|---|---|---|---|---|---|---|---|---|")
    for r in mixed.itertuples():
        L.append(
            f"| {r.method} | {r.n_episodes} | {_fmt(r.detection_rate, 'pct')} | {_fmt(r.day_recall, 'pct')} | {_fmt(r.alerts_per_society_day)} | "
            f"{_fmt(r.precision, 'pct')} | {_fmt(r.false_alarm_rate_clean, 'pct2')} | {_fmt(r.median_ttd_days, 'n1')} | {int(r.alerts_on_society_event_days)} / {int(r.society_event_farmer_days)} |"
        )
    L.append("")
    if len(soc):
        L.append("### Society-level check\n")
        L.append(
            "| event | seeds | flagged on >=1 event day | median days to first flag | mean share of event days flagged | flagged days outside any event (per seed) |"
        )
        L.append("|---|---|---|---|---|---|")
        for kind, g in soc.groupby("kind"):
            det = g["days_to_flag"].notna()
            L.append(
                f"| {kind} | {len(g)} | {int(det.sum())}/{len(g)} | {_fmt(g['days_to_flag'].median(), 'n1')} | "
                f"{_fmt((g['days_flagged'] / g['event_days']).mean(), 'pct')} | {g['flagged_days_outside_any_event'].mean():.1f} |"
            )
        L.append("")
    if ablation is not None and len(ablation):
        L.append("## Multivariate score ablation (mixed scenario, screening method)\n")
        L.append(
            "| backend | detection | day recall | alerts/society/day | precision | false-alarm rate | median TTD |"
        )
        L.append("|---|---|---|---|---|---|---|")
        for r in ablation.itertuples():
            L.append(f"| {r.mv_backend} | {_fmt(r.detection_rate, 'pct')} | {_fmt(r.day_recall, 'pct')} | {_fmt(r.alerts_per_society_day)} | {_fmt(r.precision, 'pct')} | {_fmt(r.false_alarm_rate_clean, 'pct2')} | {_fmt(r.median_ttd_days, 'n1')} |")  # fmt: skip
        L.append("")
    L.append("## Reading these numbers\n")
    L.append(
        "- Precision depends on prevalence, which here is set by the generator (see `prevalence_fraud_day` in the CSV) and is a guess about real behaviour.\n"
        "- The generator's honest farmers vary less than real ones may; real feed, health, adulteration-by-neighbour and analyser faults will add false alarms.\n"
        "- Parameters were tuned on separate tuning seeds, then frozen for this evaluation; the tuning data share the generator's assumptions.\n"
        "- Alerts are prompts for a re-test or lab sample, never evidence of fraud and never grounds to reject milk.\n"
    )
    path.write_text("\n".join(L))


def write_plot(path, table):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cells = table[table["scenario"] == "cell"].copy()
    cells["cell"] = cells["kind"].str.replace("_", "+") + "\n" + cells["level"]
    order = list(dict.fromkeys(cells["cell"]))
    x = np.arange(len(order))
    colors = {"screening": "#1b6ca8", "naive_uncapped": "#c4572b", "naive_capped": "#d9a441"}
    fig, axes = plt.subplots(3, 1, figsize=(12, 11), sharex=True)
    width = 0.27
    for ax, col, title, pct in (
        (axes[0], "detection_rate", "Episode detection rate", True),
        (axes[1], "median_ttd_days", "Median time-to-detect (days, detected episodes)", False),
        (axes[2], "false_alarm_rate_clean", "False-alarm rate on clean farmer-days", True),
    ):
        for i, m in enumerate(METHODS):
            g = cells[cells["method"] == m].set_index("cell").reindex(order)
            vals = g[col].to_numpy(dtype=float)
            ax.bar(x + (i - 1) * width, vals * (100 if pct else 1), width, label=m.replace("_", " "), color=colors[m])
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_ylabel("%" if pct else "days")
        ax.grid(axis="y", alpha=0.3)
    axes[0].legend(ncol=3, frameon=False)
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(order, fontsize=8)
    fig.suptitle("Synthetic evaluation - screening vs fixed-threshold baseline (not field performance)", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="farmer-screening-eval", description="Evaluate farmer screening on synthetic data. " + DISCLAIMER
    )
    p.add_argument("--out-dir", default="farmer-screening-eval-output")
    p.add_argument("--seeds", type=int, default=3, help="synthetic societies per scenario")
    p.add_argument("--farmers", type=int, default=200)
    p.add_argument("--episodes-per-cell", type=int, default=25)
    p.add_argument("--base-seed", type=int, default=2026, help="evaluation seeds (tuning used a different range)")
    p.add_argument("--cap", type=int, default=5)
    p.add_argument("--mv", choices=["none", "mahalanobis", "iforest"], default="none")
    p.add_argument("--mv-ablation", action="store_true", help="also compare multivariate backends (slower)")
    p.add_argument("--quick", action="store_true", help="1 seed, 120 farmers: a fast smoke run")
    args = p.parse_args(argv)
    if args.quick:
        args.seeds, args.farmers = 1, 120
    cfg = EngineConfig(cap_per_day=args.cap, mv_backend=args.mv)
    print(f"farmer-screening-eval: {args.seeds} seed(s), {args.farmers} farmers (synthetic data)")
    table, soc, ablation = evaluate(
        Path(args.out_dir),
        args.seeds,
        args.farmers,
        args.episodes_per_cell,
        cfg,
        args.base_seed,
        mv_ablation=args.mv_ablation,
    )
    print(f"wrote {args.out_dir}/per_cell_metrics.csv, report.md, evaluation.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
