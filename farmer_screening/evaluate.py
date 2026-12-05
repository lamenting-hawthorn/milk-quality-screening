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
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from farmer_screening.engine import EngineConfig, ScreeningEngine
from farmer_screening.naive import FSSAI_STYLE_MINIMA, naive_alerts, naive_scores, relaxed_minima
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
METHODS = ("screening", "naive_uncapped", "naive_capped", "naive_matched")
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
    first_dates = {}
    if n_alerts:
        in_ep = a[a["window_episode"] >= 0]
        first_dates = in_ep.groupby("window_episode")["date"].min().to_dict()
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
    # Chance-level control: does the method also "detect" the same farmer in an equally long
    # clean window just before the episode? (chronic low-composition farmers trigger fixed thresholds)
    ctrl_n = ctrl_hit = 0
    if len(ep) and n_alerts:
        alerted = a.groupby("farmer_id")["date"].apply(set).to_dict()
        for row in ep.itertuples():
            length = (row.end_date - row.start_date).days + 1
            w_start = row.start_date - pd.Timedelta(days=length + 1)
            w_end = row.start_date - pd.Timedelta(days=1)
            if w_start < eval_start:
                continue
            others = ep[(ep["farmer_id"] == row.farmer_id) & (ep["episode_id"] != row.episode_id)]
            if ((others["start_date"] <= w_end) & (others["end_date"] >= w_start)).any():
                continue
            ctrl_n += 1
            days = set(pd.date_range(w_start, w_end))
            ctrl_hit += bool(alerted.get(row.farmer_id, set()) & days)
    elif len(ep):
        ctrl_n = int(
            (
                (ep["start_date"] - pd.to_timedelta((ep["end_date"] - ep["start_date"]).dt.days + 2, unit="D"))
                >= eval_start
            ).sum()
        )
    out["control_windows"], out["control_hits"] = ctrl_n, ctrl_hit
    out["_ttds"] = ttds
    out["_days"] = n_days
    return out


def _method_alerts(records, result, naive_delta):
    return {
        "screening": result.alerts,
        "naive_uncapped": naive_alerts(records, cap=None),
        "naive_capped": naive_alerts(records, cap=ROW_CAP),
        "naive_matched": naive_alerts(records, cap=ROW_CAP, minima=relaxed_minima(naive_delta)),
    }


def run_one(data, engine_cfg: EngineConfig, naive_delta: float = 0.0):
    """Run screening and the fixed-threshold variants on one generated society."""
    cfg = data.config
    records = data.screening_input()
    result = ScreeningEngine(engine_cfg).run(records)
    truth = farmer_day_truth(data)
    eval_start = pd.Timestamp(cfg.start) + pd.Timedelta(days=cfg.warmup_days)
    n_days = int(truth[truth["date"] >= eval_start]["date"].nunique())
    alerts = _method_alerts(records, result, naive_delta)
    metrics = {m: score_method(truth, data.episodes, alerts[m], eval_start, n_days) for m in METHODS}
    return metrics, result, truth, eval_start


def _agg(rows: list[dict]) -> dict:
    """Pool metrics across seeds by summing counts and recomputing rates."""
    keys = ("n_alerts", "tp_alerts", "false_alarms_clean", "clean_farmer_days", "alerts_on_society_event_days",
            "society_event_farmer_days", "fraud_farmer_days", "fraud_days_alerted", "n_episodes", "episodes_detected",
            "control_windows", "control_hits")  # fmt: skip
    out = {k: int(sum(r[k] for r in rows)) for k in keys}
    days = sum(r["_days"] for r in rows)
    out["alerts_per_society_day"] = out["n_alerts"] / max(1, days)
    out["precision"] = out["tp_alerts"] / out["n_alerts"] if out["n_alerts"] else float("nan")
    out["false_alarm_rate_clean"] = out["false_alarms_clean"] / max(1, out["clean_farmer_days"])
    out["day_recall"] = (
        out["fraud_days_alerted"] / out["fraud_farmer_days"] if out["fraud_farmer_days"] else float("nan")
    )
    out["detection_rate"] = out["episodes_detected"] / out["n_episodes"] if out["n_episodes"] else float("nan")
    out["detection_ci_lo"], out["detection_ci_hi"] = wilson(out["episodes_detected"], out["n_episodes"])
    out["control_detection_rate"] = (
        out["control_hits"] / out["control_windows"] if out["control_windows"] else float("nan")
    )
    ttd = [x for r in rows for x in r["_ttds"]]
    out["median_ttd_days"] = float(np.median(ttd)) if ttd else float("nan")
    out["mean_ttd_days"] = float(np.mean(ttd)) if ttd else float("nan")
    out["prevalence_fraud_day"] = out["fraud_farmer_days"] / max(1, out["clean_farmer_days"] + out["fraud_farmer_days"])
    return out


def _pool(datas, engine_cfg, naive_delta):
    rows = {m: [] for m in METHODS}
    results = []
    for data in datas:
        metrics, result, truth, eval_start = run_one(data, engine_cfg, naive_delta)
        for m in METHODS:
            rows[m].append(metrics[m])
        results.append((data, result))
    return {m: _agg(rows[m]) for m in METHODS}, results


def calibrate_naive_delta(n_farmers: int, seed: int, target_far: float, n_seeds: int = 1) -> float:
    """Relax the fixed minima by a common fraction so the clean false-alarm rate matches ``target_far``.

    Calibrated on separate clean societies so the comparison is at equal false-alarm burden.
    """
    recs = []
    for k in range(n_seeds):
        d = generate(SynthConfig(seed=seed + k, n_farmers=n_farmers, episodes=()))
        eval_start = pd.Timestamp(d.config.start) + pd.Timedelta(days=d.config.warmup_days)
        rec = d.screening_input()
        recs.append(rec[rec["date"] >= eval_start])
    lo, hi = 0.0, 0.5
    for _ in range(18):
        mid = (lo + hi) / 2
        rate = float(np.mean([naive_scores(r, relaxed_minima(mid))["eligible"].mean() for r in recs]))
        lo, hi = (mid, hi) if rate > target_far else (lo, mid)
    return (lo + hi) / 2


def run_cell(kind, lo, hi, seeds, n_farmers, per_cell, engine_cfg, base_seed, naive_delta=0.0):
    specs = tuple(e for e in episodes_for_cells(per_cell, (kind,)) if (e.level_lo, e.level_hi) == (lo, hi))
    datas = [generate(SynthConfig(seed=base_seed + s, n_farmers=n_farmers, episodes=specs)) for s in seeds]
    return _pool(datas, engine_cfg, naive_delta)[0]


def run_clean(seeds, n_farmers, engine_cfg, base_seed, naive_delta=0.0):
    datas = [generate(SynthConfig(seed=base_seed + s, n_farmers=n_farmers, episodes=())) for s in seeds]
    return _pool(datas, engine_cfg, naive_delta)[0]


def run_mixed(seeds, n_farmers, engine_cfg, base_seed, n_episodes=40, naive_delta=0.0):
    """Mixed fraud plus society events; also checks the society-level separation."""
    datas = [
        generate(
            SynthConfig(
                seed=base_seed + s,
                n_farmers=n_farmers,
                n_mixed_episodes=n_episodes,
                society_events=default_society_events(244),
            )
        )
        for s in seeds
    ]
    pooled, results = _pool(datas, engine_cfg, naive_delta)
    soc = []
    for s, (data, result) in zip(seeds, results):
        sd = result.society_days.set_index("date")
        event_days = _all_event_days(data)
        for ev in data.events.itertuples():
            days = pd.date_range(ev.start_date, ev.end_date)
            flags = sd["society_shift"].reindex(days).fillna(False).astype(bool)
            first = flags.idxmax() if flags.any() else pd.NaT
            outside = sd[sd["society_shift"] & ~sd.index.isin(event_days)]
            soc.append(
                {
                    "seed": s, "kind": ev.kind, "event_days": len(days), "days_flagged": int(flags.sum()),
                    "days_to_flag": (first - pd.Timestamp(ev.start_date)).days if pd.notna(first) else float("nan"),
                    "flagged_days_outside_any_event": int(len(outside)),
                    "days_observed_outside_events": int((~sd.index.isin(event_days) & sd["ready"]).sum()),
                }
            )  # fmt: skip
    return pooled, pd.DataFrame(soc)


def _all_event_days(data):
    days = []
    for ev in data.events.itertuples():
        days.extend(pd.date_range(ev.start_date, ev.end_date))
    return set(days)


# ------------------------------------------------------------------------ reporting
COLS = ["n_episodes", "episodes_detected", "detection_rate", "detection_ci_lo", "detection_ci_hi", "day_recall",
        "alerts_per_society_day", "precision", "false_alarm_rate_clean", "median_ttd_days", "mean_ttd_days",
        "control_windows", "control_hits", "control_detection_rate",
        "n_alerts", "tp_alerts", "false_alarms_clean", "clean_farmer_days", "fraud_farmer_days", "prevalence_fraud_day",
        "alerts_on_society_event_days", "society_event_farmer_days"]  # fmt: skip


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

    def add(scenario, kind, level, res):
        for m, v in res.items():
            rows.append(
                {"scenario": scenario, "kind": kind, "level": level, "method": m, **{c: v.get(c) for c in COLS}}
            )

    # 1) screening's clean false-alarm rate on calibration societies -> match the fixed-threshold rule to it
    calib_seed = base_seed + 7777
    calib = run_clean([0, 1, 2], n_farmers, engine_cfg, calib_seed)["screening"]["false_alarm_rate_clean"]
    delta = calibrate_naive_delta(n_farmers, calib_seed, max(calib, 1e-4), n_seeds=3)
    log(
        f"  fixed-threshold rule relaxed by {delta * 100:.1f}% to match screening's clean false-alarm rate ({calib * 100:.2f}%)"
    )
    clean = run_clean(seed_list, n_farmers, engine_cfg, base_seed + 5000, delta)
    add("clean_only", "none", "-", clean)
    for kind in FRAUD_KINDS:
        for lo, hi in LEVEL_BINS[kind]:
            res = run_cell(kind, lo, hi, seed_list, n_farmers, per_cell, engine_cfg, base_seed, delta)
            add("cell", kind, level_label(lo, hi), res)
            log(f"  {kind:13s} {level_label(lo, hi):7s} screening detect={res['screening']['detection_rate']:.2f} naive={res['naive_uncapped']['detection_rate']:.2f}  ({time.time() - t0:.0f}s)")  # fmt: skip
    mixed, soc = run_mixed(seed_list, n_farmers, engine_cfg, base_seed + 9000, naive_delta=delta)
    add("mixed_with_society_events", "all", "-", mixed)
    table = pd.DataFrame(rows)
    table["naive_relaxation"] = np.where(table["method"] == "naive_matched", delta, 0.0)
    ablation = None
    if mv_ablation:
        ab = []
        for backend in ("none", "mahalanobis", "iforest"):
            try:
                cfgb = replace(engine_cfg, mv_backend=backend)
                res, _ = run_mixed(seed_list, n_farmers, cfgb, base_seed + 9000, naive_delta=delta)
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
    write_markdown(out_dir / "report.md", table, soc, ablation, seeds, n_farmers, per_cell, engine_cfg, delta, calib)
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


def write_markdown(path, table, soc, ablation, seeds, n_farmers, per_cell, cfg, delta, calib_far):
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
        f"alert cap {cfg.cap_per_day}/society/day; the first 45 days contain no fraud and are excluded from scoring. "
        "Every cell is a separate society containing only that cell's episodes, so precision and false-alarm rates are "
        "well defined per cell. Detection = at least one alert on the cheating farmer during the episode. "
        "Time-to-detect = days from the first fraudulent reading to the first alert, over detected episodes only. "
        "Precision = share of alerts that fall on a farmer-day inside an episode window.\n"
    )
    L.append(
        "Methods: `screening` = this package. `naive_uncapped` = fixed FSSAI-style minimum fat/SNF per milk type "
        "(every breach alerts). `naive_capped` = same rule, worst "
        f"{ROW_CAP} shortfalls per society per day. `naive_matched` = same rule with the minima relaxed by {delta * 100:.1f}% "
        f"(capped at {ROW_CAP}) so that its false-alarm rate on a separate clean calibration society equals screening's ({calib_far * 100:.2f}%): "
        "the fair comparison at equal false-alarm burden. Minima used: "
        + ", ".join(f"{k} fat {v[0]}/SNF {v[1]}" for k, v in FSSAI_STYLE_MINIMA.items())
        + " (illustrative, from a secondary source; verify against the regulation). "
        "`chance` = how often the method also alerts that same farmer in an equally long *clean* window just before the episode; "
        "detection well above chance is real signal, detection near chance is chronic-low-composition noise.\n"
    )
    cells = table[table["scenario"] == "cell"]
    L.append("## Per fraud type x level\n")
    L.append(
        "| type | level | method | episodes | detection (95% CI) | chance | day recall | alerts/society/day | precision | false-alarm rate (clean farmer-days) | median TTD (days) |"
    )
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for (kind, level), g in cells.groupby(["kind", "level"], sort=False):
        for r in g.itertuples():
            L.append(
                f"| {kind} | {level} | {r.method} | {r.n_episodes} | {_fmt(r.detection_rate, 'pct')} ({_fmt(r.detection_ci_lo, 'pct')}-{_fmt(r.detection_ci_hi, 'pct')}) | "
                f"{_fmt(r.control_detection_rate, 'pct')} | {_fmt(r.day_recall, 'pct')} | {_fmt(r.alerts_per_society_day)} | {_fmt(r.precision, 'pct')} | {_fmt(r.false_alarm_rate_clean, 'pct2')} | {_fmt(r.median_ttd_days, 'n1')} |"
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
        "| method | episodes | detection | chance | day recall | alerts/society/day | precision | false-alarm rate (clean) | median TTD | alerts on society-event days (no fraud) / farmer-days |"
    )
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in mixed.itertuples():
        L.append(
            f"| {r.method} | {r.n_episodes} | {_fmt(r.detection_rate, 'pct')} | {_fmt(r.control_detection_rate, 'pct')} | {_fmt(r.day_recall, 'pct')} | {_fmt(r.alerts_per_society_day)} | "
            f"{_fmt(r.precision, 'pct')} | {_fmt(r.false_alarm_rate_clean, 'pct2')} | {_fmt(r.median_ttd_days, 'n1')} | {int(r.alerts_on_society_event_days)} / {int(r.society_event_farmer_days)} |"
        )
    L.append("")
    if len(soc):
        L.append("### Society-level check\n")
        L.append(
            "| event | seeds | flagged on >=1 event day | median days to first flag | mean share of event days flagged | false society flags on event-free days (mean per seed / of days) |"
        )
        L.append("|---|---|---|---|---|---|")
        for kind, g in soc.groupby("kind"):
            det = g["days_to_flag"].notna()
            L.append(
                f"| {kind} | {len(g)} | {int(det.sum())}/{len(g)} | {_fmt(g['days_to_flag'].median(), 'n1')} | "
                f"{_fmt((g['days_flagged'] / g['event_days']).mean(), 'pct')} | {g['flagged_days_outside_any_event'].mean():.1f} / {g['days_observed_outside_events'].mean():.0f} |"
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
        "- How badly the fixed-threshold rule performs depends on where honest farmers' composition sits relative to the minima - a generator assumption. `naive_matched` removes that dependence by equalising false-alarm burden.\n"
        "- The generator's honest farmers may vary less than real ones; real feed, health, mixing between farmers and analyser faults will add false alarms.\n"
        "- Engine parameters were tuned on other seeds (not reproducible from this repository) and the tuning data share the generator's assumptions. The only comparator is a fixed-threshold rule: this shows the engine beats static limits on synthetic data, not that every component is necessary.\n"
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
    show = ("screening", "naive_uncapped", "naive_matched")
    colors = {"screening": "#1b6ca8", "naive_uncapped": "#c4572b", "naive_matched": "#d9a441"}
    fig, axes = plt.subplots(3, 1, figsize=(12, 11), sharex=True)
    width = 0.27
    for ax, col, title, pct in (
        (axes[0], "detection_rate", "Episode detection rate", True),
        (axes[1], "median_ttd_days", "Median time-to-detect (days, detected episodes)", False),
        (axes[2], "false_alarm_rate_clean", "False-alarm rate on clean farmer-days", True),
    ):
        for i, m in enumerate(show):
            g = cells[cells["method"] == m].set_index("cell").reindex(order)
            vals = g[col].to_numpy(dtype=float)
            ax.bar(x + (i - 1) * width, vals * (100 if pct else 1), width, label=m.replace("_", " "), color=colors[m])
        ax.set_title(title, loc="left", fontsize=11)
        ax.set_ylabel("%" if pct else "days")
        ax.grid(axis="y", alpha=0.3)
    ctrl = (
        cells[cells["method"] == "naive_uncapped"]
        .set_index("cell")
        .reindex(order)["control_detection_rate"]
        .to_numpy(dtype=float)
    )
    axes[0].plot(x, ctrl * 100, "k_", markersize=18, label="fixed-threshold chance level (clean window)")
    axes[0].legend(ncol=4, frameon=False, fontsize=8)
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
    p.add_argument("--base-seed", type=int, default=2026, help="evaluation seeds (earlier tuning used other seeds)")
    p.add_argument("--cap", type=int, default=5)
    p.add_argument("--mv", choices=["none", "mahalanobis", "iforest"], default="none")
    p.add_argument("--mv-ablation", action="store_true", help="also compare multivariate backends (slower)")
    p.add_argument("--quick", action="store_true", help="1 seed, 120 farmers: a fast smoke run")
    args = p.parse_args(argv)
    if args.quick:
        args.seeds, args.farmers = 1, 120
    cfg = EngineConfig(cap_per_day=args.cap, mv_backend=args.mv)
    print(f"farmer-screening-eval: {args.seeds} seed(s), {args.farmers} farmers (synthetic data)")
    evaluate(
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
