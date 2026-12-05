"""Experiment M7 harness: does a decision layer add anything over ranking by the engine's own score?

    decision-layer-eval --out-dir eval-m7/ --seeds 2 --backends rule,laya

Cases are the alerts the farmer-level engine raises on synthetic societies (``farmer_screening.synth``), where the
injected fraud is known per farmer-day. Each backend sees only the identifier-free case state. Compared with the
baseline of ranking alerts by the engine's own score:

* precision@k of the ranking for farmer-days that truly carry injected fraud (the synthetic stand-in for "lab-confirmed");
* calibration (ECE, Brier) of P(lab_sample is the right follow-up) against that truth; the baseline's score is first
  mapped to a probability with a Platt fit on a separate synthetic society, so it is not unfairly uncalibrated;
* escalation rate under the safety policy, and latency per case.

**Synthetic ground truth cannot validate real performance.** The generator encodes its authors' assumptions, the
labels are the generator's own, and the models were never trained or tuned on dairy data. See docs/decision-layer.md.
"""

from __future__ import annotations

import argparse
import math
import statistics
import time
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

from decision_layer.backends import BACKENDS, Backend, build_backend
from decision_layer.backends.base import Backend as _Backend  # noqa: F401  (re-export for type checkers)
from decision_layer.policy import SafetyPolicy
from decision_layer.serialise import Pseudonymiser, farmer_alert_request, text_request
from decision_layer.triage_examples import EXAMPLES

KS = (10, 25, 50, 100, 200)
DISCLAIMER = (
    "**Synthetic ground truth cannot validate real performance.** The cases come from a generator written by this "
    "project's authors, the 'truth' is whatever that generator injected, and the layer's models were not trained or "
    "tuned on dairy data. These numbers show how the harness behaves and whether a backend is worth a real M7 run; "
    "they are not evidence that any backend improves screening in the field."
)


# --------------------------------------------------------------------------- data
def build_cases(seeds: Sequence[int], n_farmers: int = 200, n_days: int = 244) -> pd.DataFrame:
    """Alerts of the farmer engine on synthetic societies, joined with per-farmer-day ground truth."""
    from farmer_screening.engine import ScreeningEngine
    from farmer_screening.evaluate import farmer_day_truth
    from farmer_screening.synth import SynthConfig, default_society_events, generate

    frames = []
    for seed in seeds:
        cfg = SynthConfig(
            society_id=f"DCS{seed:03d}", n_farmers=n_farmers, n_days=n_days, seed=seed,
            n_mixed_episodes=max(8, round(40 * n_farmers / 200)), society_events=default_society_events(n_days),
        )
        data = generate(cfg)
        alerts = ScreeningEngine().run(data.screening_input()).alerts
        if not len(alerts):
            continue
        truth = farmer_day_truth(data)[["society_id", "farmer_id", "date", "fraud_day", "society_event"]]
        merged = alerts.merge(truth, on=["society_id", "farmer_id", "date"], how="left")
        merged["positive"] = merged["fraud_day"].fillna(False).astype(bool)
        merged["seed"] = seed
        frames.append(merged)
    if not frames:
        raise RuntimeError("the synthetic societies produced no alerts")
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------------------------- metrics
def precision_at_k(order: np.ndarray, y: np.ndarray, k: int) -> float:
    k = min(k, len(y))
    return float(y[order[:k]].mean()) if k else float("nan")


def average_precision(order: np.ndarray, y: np.ndarray) -> float:
    hits = y[order]
    if not hits.sum():
        return float("nan")
    return float((np.cumsum(hits) / np.arange(1, len(hits) + 1))[hits == 1].mean())


def rank_order(primary: np.ndarray, secondary: np.ndarray) -> np.ndarray:
    """Indices sorted by primary desc, then secondary desc, then input order (stable)."""
    return np.lexsort((np.arange(len(primary)), -secondary, -primary))


def ece_brier(p: np.ndarray, y: np.ndarray, bins: int = 10) -> tuple[float, float]:
    p, y = np.asarray(p, float), np.asarray(y, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    ece = sum(
        (idx == b).sum() / len(p) * abs(p[idx == b].mean() - y[idx == b].mean()) for b in range(bins) if (idx == b).any()
    )
    return float(ece), float(np.mean((p - y) ** 2))


def fit_platt(x: np.ndarray, y: np.ndarray, iters: int = 50) -> tuple[float, float] | None:
    """Logistic regression p = sigmoid(a*x + b) by Newton's method; None if the labels are all one class."""
    if y.min() == y.max():
        return None
    a, b = 0.0, math.log(max(y.mean(), 1e-3) / max(1 - y.mean(), 1e-3))
    X = np.column_stack([x, np.ones_like(x)])
    w = np.array([a, b])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        grad = X.T @ (p - y) + 1e-6 * w
        hess = X.T @ (X * (p * (1 - p))[:, None]) + 1e-6 * np.eye(2)
        step = np.linalg.solve(hess, grad)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return float(w[0]), float(w[1])


def _row(name: str, variant: str, order, y, seeds, extra: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {"backend": name, "ranking": variant, "n_alerts": len(y), "base_rate": round(float(y.mean()), 4)}
    for k in KS:
        row[f"p_at_{k}"] = round(precision_at_k(order, y, k), 4)
    row["r_precision"] = round(precision_at_k(order, y, int(y.sum())), 4)  # precision at k = number of positives
    row["avg_precision"] = round(average_precision(order, y), 4)
    for k in (25, 100):  # spread across seeds: how much a single synthetic society moves the number
        per_seed = []
        for s in np.unique(seeds):
            sub = order[seeds[order] == s]  # this seed's alerts, in the ranking's order
            per_seed.append(precision_at_k(np.arange(len(sub)), y[sub], k))
        row[f"p_at_{k}_seed_sd"] = round(float(np.std(per_seed)), 4) if len(per_seed) > 1 else float("nan")
    row.update(extra)
    return row


# --------------------------------------------------------------------------- running backends
def run_backend(backend: Backend, requests, policy: SafetyPolicy, batch_size: int):
    responses, per_case_ms = [], []
    for i in range(0, len(requests), batch_size):
        chunk = requests[i : i + batch_size]
        t0 = time.perf_counter()
        out = backend.decide_many(chunk)
        ms = (time.perf_counter() - t0) * 1000.0 / len(chunk)
        responses += out
        per_case_ms += [ms] * len(chunk)
    decisions = [policy.apply_case(req.state, resp) for req, resp in zip(requests, responses)]
    return decisions, per_case_ms


def evaluate_cases(
    cases: pd.DataFrame, backends: Sequence[Backend], policy: SafetyPolicy | None = None, batch_size: int = 8,
    calibration_cases: pd.DataFrame | None = None, salt: str = "m7-synthetic", progress=None,
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Returns (results table, {backend: skip reason})."""
    policy = policy or SafetyPolicy()
    pseud = Pseudonymiser(salt)
    y = cases["positive"].to_numpy(bool).astype(float)
    score = cases["score"].to_numpy(float)
    seeds = cases["seed"].to_numpy()
    rows, skipped = [], {}

    platt = None
    if calibration_cases is not None and len(calibration_cases):
        platt = fit_platt(calibration_cases["score"].to_numpy(float), calibration_cases["positive"].to_numpy(float))
    base_extra = {"escalation_rate": float("nan"), "mean_ms": 0.0, "p95_ms": 0.0, "ece": float("nan"),
                  "brier": float("nan"), "status": "baseline"}
    if platt is not None:
        p = 1 / (1 + np.exp(-(platt[0] * score + platt[1])))
        base_extra["ece"], base_extra["brier"] = (round(v, 4) for v in ece_brier(p, y))
        base_extra["status"] = "baseline (Platt-calibrated on a separate synthetic society)"
    rows.append(_row("engine-score", "engine score", rank_order(score, score), y, seeds, base_extra))

    requests = [farmer_alert_request(r, pseud) for r in cases.to_dict("records")]
    for backend in backends:
        ok, reason = backend.available()
        if not ok:
            skipped[backend.name] = reason
            continue
        if progress:
            progress(f"running {backend.name} on {len(requests)} cases")
        decisions, ms = run_backend(backend, requests, policy, batch_size)
        extra = {
            "escalation_rate": round(float(np.mean([d.escalate_to_human for d in decisions])), 4),
            "mean_ms": round(statistics.fmean(ms), 2),
            "p95_ms": round(float(np.percentile(ms, 95)), 2),
            "status": "ok" if backend.produces_probabilities else "ok (deterministic; probabilities are not calibrated, ECE/Brier n/a)",
            "ece": float("nan"), "brier": float("nan"),
        }
        if backend.produces_probabilities:
            p = np.array([d.p_lab_sample if d.p_lab_sample is not None else 0.0 for d in decisions])
            extra["ece"], extra["brier"] = (round(v, 4) for v in ece_brier(p, y))
        raw = np.array([d.layer_priority_value if d.layer_priority_value is not None else 0.0 for d in decisions])
        final = np.array([d.final_priority for d in decisions], float)
        rows.append(_row(backend.name, "layer priority (raw)", rank_order(raw, score), y, seeds, extra))
        rows.append(_row(backend.name, "layer priority after safety policy", rank_order(final, score), y, seeds, extra))
    return pd.DataFrame(rows), skipped


def evaluate_triage(backends: Sequence[Backend], policy: SafetyPolicy | None = None) -> pd.DataFrame:
    """Smoke test on the tiny author-written multilingual message set."""
    policy = policy or SafetyPolicy()
    requests = [text_request(text) for _, _, text in EXAMPLES]
    rows = []
    for backend in backends:
        if not backend.available()[0]:
            continue
        t0 = time.perf_counter()
        responses = backend.decide_many(requests)
        ms = (time.perf_counter() - t0) * 1000.0 / len(requests)
        decisions = [policy.apply_text(r) for r in responses]
        for lang in ("en", "hi", "gu", "all"):
            idx = [i for i, (lg, _, _) in enumerate(EXAMPLES) if lang in ("all", lg)]
            correct = [decisions[i].category == EXAMPLES[i][1] for i in idx]
            kept = [c for c, i in zip(correct, idx) if not decisions[i].escalate_to_human]
            rows.append({
                "backend": backend.name, "language": lang, "n": len(idx), "accuracy": round(float(np.mean(correct)), 3),
                "escalation_rate": round(float(np.mean([decisions[i].escalate_to_human for i in idx])), 3),
                "accuracy_when_not_escalated": round(float(np.mean(kept)), 3) if kept else float("nan"),
                "ms_per_message": round(ms, 1),
            })
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- report
def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join("" if (isinstance(v, float) and math.isnan(v)) else str(v) for v in r) + " |")
    return "\n".join(lines)


def write_report(path: Path, results: pd.DataFrame, triage: pd.DataFrame, skipped: dict[str, str], meta: dict[str, Any]) -> None:
    shown = results[["backend", "ranking", "n_alerts", "base_rate", "p_at_10", "p_at_25", "p_at_50", "p_at_100",
                     "p_at_200", "r_precision", "avg_precision", "ece", "brier", "escalation_rate", "mean_ms", "p95_ms"]]
    parts = [
        "# Experiment M7: decision layer vs. engine-score ranking (synthetic)",
        "",
        f"> {DISCLAIMER}",
        "",
        "## Setup",
        "",
        f"- synthetic societies (seeds): {meta['seeds']}; farmers per society: {meta['farmers']}; days: {meta['days']}",
        f"- alerts evaluated: {meta['n_alerts']} (of which {meta['n_positive']} on farmer-days with injected fraud, "
        f"base rate {meta['base_rate']:.1%}); alerts come from `farmer_screening` with default settings",
        "- ground truth: `truth_is_fraud` of the generator for the alert's farmer-day (stand-in for lab-confirmed)",
        f"- safety policy: `{meta['policy']}`; batch size for inference: {meta['batch_size']}; generated {meta['when']}",
        "",
        "## Results",
        "",
        _md_table(shown),
        "",
        "How to read it:",
        "",
        "- `p_at_k`: share of the k top-ranked alerts (pooled over societies) that are on injected-fraud farmer-days. "
        "With a base rate of " + f"{meta['base_rate']:.1%}" + ", compare each row with `engine score`, not with 1.0. The engine's own "
        "top ranks are already very pure on this synthetic data, so small k is saturated; `r_precision` (precision at k = number of "
        "true cases) and `avg_precision` use the whole ranking. "
        "Differences of a few points on this many alerts are inside the seed-to-seed spread (see `p_at_25_seed_sd` / `p_at_100_seed_sd` in the CSV).",
        "- `layer priority (raw)` ranks by the backend's own expected urgency (engine score breaks ties). "
        "`after safety policy` ranks by the priority the API would actually show: the layer may only lower the engine's priority "
        "or route to a human, so this variant cannot rank anything above the engine's own priority.",
        "- `ece` / `brier`: calibration of P(lab_sample) from the backend against the injected-fraud truth (10 equal-width bins). "
        "The engine score is not a probability, so its row uses a Platt map fitted on a separate synthetic society. "
        "The deterministic rule backend does not produce probabilities, so ECE and Brier are not defined for it.",
        "- `escalation_rate`: share of cases the safety policy sent to a human (low confidence, out-of-schema answer, or "
        "a suggestion heavier than the engine's that was ignored).",
        "- `mean_ms` / `p95_ms`: wall-clock milliseconds per case, batch time divided over the batch; includes no model-load time.",
        "",
    ]
    if skipped:
        parts += ["## Backends not run", ""] + [f"- `{name}`: {reason}" for name, reason in skipped.items()] + [""]
    if len(triage):
        parts += [
            "## Text triage smoke test",
            "",
            "30 short messages written by the project's author (10 per language: English, Hindi, Gujarati), five categories. "
            "This is a smoke test of the plumbing and of multilingual handling, not a benchmark: the set is tiny, was not "
            "reviewed by native speakers of every language, and the confidence intervals at this size are very wide.",
            "",
            _md_table(triage),
            "",
        ]
    parts += [
        "## Limitations",
        "",
        "- The models receive the engine's own score, action and reason codes in the state, so they can partly echo the engine. "
        "A fair M7 on real data should also run a variant with those fields hidden.",
        "- Zero-shot use: no backend was fine-tuned or calibrated on dairy cases. Calibration numbers above are those of an "
        "uncalibrated zero-shot model on a synthetic distribution.",
        "- Single synthetic generator, few seeds, one engine configuration, one prompt wording; no confidence intervals beyond the "
        "seed spread.",
        "- Real M7 needs real alerts with lab outcomes; see docs/decision-layer.md for the protocol.",
        "",
    ]
    path.write_text("\n".join(parts), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="decision-layer-eval", description=__doc__.split("\n\n")[0])
    ap.add_argument("--out-dir", type=Path, default=Path("eval-m7"))
    ap.add_argument("--seeds", type=int, default=2, help="number of synthetic societies (seeds 0..n-1)")
    ap.add_argument("--farmers", type=int, default=200)
    ap.add_argument("--days", type=int, default=244)
    ap.add_argument("--backends", default="rule,laya", help="comma list of: " + ",".join(BACKENDS))
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--max-alerts", type=int, default=None, help="random subsample of alerts (for quick runs)")
    ap.add_argument("--no-triage", action="store_true", help="skip the text-triage smoke test")
    ap.add_argument("--allow-cloud", action="store_true",
                    help="permit the cloud backend (jev) on SYNTHETIC data; sets DECISION_LAYER_ALLOW_CLOUD=1 for this run")
    args = ap.parse_args(argv)

    import os

    if args.allow_cloud:
        os.environ["DECISION_LAYER_ALLOW_CLOUD"] = "1"
    args.out_dir.mkdir(parents=True, exist_ok=True)
    say = lambda m: print(f"[decision-layer-eval] {m}", flush=True)  # noqa: E731

    seeds = list(range(args.seeds))
    say(f"generating synthetic societies {seeds} ({args.farmers} farmers, {args.days} days)")
    cases = build_cases(seeds, args.farmers, args.days)
    calib = build_cases([1000], args.farmers, args.days)
    if args.max_alerts and len(cases) > args.max_alerts:
        cases = cases.sample(args.max_alerts, random_state=0).sort_index().reset_index(drop=True)
    backends = [build_backend(n.strip()) for n in args.backends.split(",") if n.strip()]
    policy = SafetyPolicy()
    results, skipped = evaluate_cases(cases, backends, policy, args.batch_size, calib, progress=say)
    triage = pd.DataFrame() if args.no_triage else evaluate_triage(backends, policy)

    results.to_csv(args.out_dir / "m7_results.csv", index=False)
    if len(triage):
        triage.to_csv(args.out_dir / "m7_triage.csv", index=False)
    meta = {
        "seeds": seeds, "farmers": args.farmers, "days": args.days, "n_alerts": len(cases),
        "n_positive": int(cases["positive"].sum()), "base_rate": float(cases["positive"].mean()),
        "policy": str(policy), "batch_size": args.batch_size, "when": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
    }
    write_report(args.out_dir / "m7_report.md", results, triage, skipped, meta)
    say(f"wrote {args.out_dir}/m7_results.csv, m7_report.md" + ("" if triage.empty else ", m7_triage.csv"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
