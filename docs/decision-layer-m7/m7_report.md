# Experiment M7: decision layer vs. engine-score ranking (synthetic)

> **Synthetic ground truth cannot validate real performance.** The cases come from a generator written by this project's authors, the 'truth' is whatever that generator injected, and the layer's models were not trained or tuned on dairy data. These numbers show how the harness behaves and whether a backend is worth a real M7 run; they are not evidence that any backend improves screening in the field.

## Setup

- synthetic societies (seeds): [0, 1]; farmers per society: 200; days: 244
- alerts evaluated: 572 (of which 267 on farmer-days with injected fraud, base rate 46.7%); alerts come from `farmer_screening` with default settings
- ground truth: `truth_is_fraud` of the generator for the alert's farmer-day (stand-in for lab-confirmed)
- safety policy: `SafetyPolicy(min_confidence=0.6, lower_min_confidence=0.75, max_priority_drop=2, max_action_drop=1, persistent_floor_action='re_test', persistent_floor_priority=3, needs_human_threshold=0.5, version='decision-policy-v1')`; batch size for inference: 8; generated 2026-12-05 13:24 UTC

## Results

| backend | ranking | n_alerts | base_rate | p_at_10 | p_at_25 | p_at_50 | p_at_100 | p_at_200 | r_precision | avg_precision | ece | brier | escalation_rate | mean_ms | p95_ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| engine-score | engine score | 572 | 0.4668 | 1.0 | 1.0 | 1.0 | 1.0 | 0.915 | 0.7828 | 0.8939 | 0.0495 | 0.1344 |  | 0.0 | 0.0 |
| rule | layer priority (raw) | 572 | 0.4668 | 1.0 | 1.0 | 1.0 | 1.0 | 0.86 | 0.7453 | 0.8444 |  |  | 0.0 | 0.01 | 0.02 |
| rule | layer priority after safety policy | 572 | 0.4668 | 1.0 | 1.0 | 1.0 | 1.0 | 0.86 | 0.7453 | 0.8444 |  |  | 0.0 | 0.01 | 0.02 |
| laya | layer priority (raw) | 572 | 0.4668 | 0.0 | 0.12 | 0.2 | 0.39 | 0.265 | 0.2547 | 0.3418 | 0.0785 | 0.2537 | 1.0 | 2488.38 | 4460.61 |
| laya | layer priority after safety policy | 572 | 0.4668 | 1.0 | 1.0 | 1.0 | 1.0 | 0.86 | 0.7453 | 0.8444 | 0.0785 | 0.2537 | 1.0 | 2488.38 | 4460.61 |

How to read it:

- `p_at_k`: share of the k top-ranked alerts (pooled over societies) that are on injected-fraud farmer-days. With a base rate of 46.7%, compare each row with `engine score`, not with 1.0. The engine's own top ranks are already very pure on this synthetic data, so small k is saturated; `r_precision` (precision at k = number of true cases) and `avg_precision` use the whole ranking. Differences of a few points on this many alerts are inside the seed-to-seed spread (see `p_at_25_seed_sd` / `p_at_100_seed_sd` in the CSV).
- `layer priority (raw)` ranks by the backend's own expected urgency (engine score breaks ties). `after safety policy` ranks by the priority the API would actually show: the layer may only lower the engine's priority or route to a human, so this variant cannot rank anything above the engine's own priority.
- `ece` / `brier`: calibration of P(lab_sample) from the backend against the injected-fraud truth (10 equal-width bins). The engine score is not a probability, so its row uses a Platt map fitted on a separate synthetic society. The deterministic rule backend does not produce probabilities, so ECE and Brier are not defined for it.
- `escalation_rate`: share of cases the safety policy sent to a human (low confidence, out-of-schema answer, or a suggestion heavier than the engine's that was ignored).
- `mean_ms` / `p95_ms`: wall-clock milliseconds per case, batch time divided over the batch; includes no model-load time.

## Text triage smoke test

30 short messages written by the project's author (10 per language: English, Hindi, Gujarati), five categories. This is a smoke test of the plumbing and of multilingual handling, not a benchmark: the set is tiny, was not reviewed by native speakers of every language, and the confidence intervals at this size are very wide.

| backend | language | n | accuracy | escalation_rate | accuracy_when_not_escalated | ms_per_message |
|---|---|---|---|---|---|---|
| rule | en | 10 | 0.9 | 0.3 | 1.0 | 0.0 |
| rule | hi | 10 | 1.0 | 0.2 | 1.0 | 0.0 |
| rule | gu | 10 | 0.9 | 0.3 | 1.0 | 0.0 |
| rule | all | 30 | 0.933 | 0.267 | 1.0 | 0.0 |
| laya | en | 10 | 0.9 | 0.4 | 1.0 | 716.0 |
| laya | hi | 10 | 0.7 | 0.3 | 0.857 | 716.0 |
| laya | gu | 10 | 0.6 | 0.7 | 1.0 | 716.0 |
| laya | all | 30 | 0.733 | 0.467 | 0.938 | 716.0 |

## Limitations

- The models receive the engine's own score, action and reason codes in the state, so they can partly echo the engine. A fair M7 on real data should also run a variant with those fields hidden.
- Zero-shot use: no backend was fine-tuned or calibrated on dairy cases. Calibration numbers above are those of an uncalibrated zero-shot model on a synthetic distribution.
- Single synthetic generator, few seeds, one engine configuration, one prompt wording; no confidence intervals beyond the seed spread.
- Real M7 needs real alerts with lab outcomes; see docs/decision-layer.md for the protocol.

## Run notes

- Command: `decision-layer-eval --out-dir docs/decision-layer-m7 --seeds 2 --backends rule,laya --batch-size 8`; Laya 0.5.12, checkpoints `typed-decisions` (revision `ed6524f5`) and `multilingual`, CPU only.
- Latency in this committed run is inflated: the 2-core sandbox was shared with another busy process. Measured separately on a quieter machine state: about 1.5-1.6 s per case for the two case questions (batch 1 or 8) and about 0.43 s per text message. Do not quote the `mean_ms` column as the model's speed.
- `ms_per_message` in the triage table is one overall figure repeated per language row.
