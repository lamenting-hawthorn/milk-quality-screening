# Changelog

## 0.2.0 - methodology `screening-v2-controlled`

Fixes five defects found by an independent audit and stress test.

- **Mode label.** `mode` is now `detection` whenever a society in the period has an
  eligible baseline, whatever was flagged. A clean month with full history says
  "No screening records this period" instead of "history is not yet sufficient".
  `seed_only` remains for periods with no eligible baseline.
- **Milk-class dependence.** The fixed absolute guardrails (SNF < 8.0, SNF > 9.2, CLR >= 29,
  CLR < 25) are replaced by per-class minimum changes from each society's baseline
  mean. Optional `Milk Class` input column / `milk_classes` argument; inferred from
  baseline fat and CLR otherwise. All thresholds are in `ScreeningConfig`.
- **False-alarm control.** A rule needs |z| >= 3.5 on a metric it uses, or a within-month
  CUSUM alarm on it, in addition to its z condition and guardrail. The recurring indicator
  uses a binomial test against the expected per-record false-alarm rate. Measured on the
  realistic-noise stress model: clean records flagged 3.17% -> 0.027%; honest societies
  tagged recurring 36% -> 0%; 10% water detected in cow/mixed/buffalo 98/32/24% -> 100/99.6/97%.
- **Hidden coordinated events.** Suppressed shared events open `FACILITY` and `ROUTE`
  (vehicle) review cases, included in the bundle, PDF (section 6A), audit trail and SQLite
  `review_cases`.
- **Tests.** `tests/realistic_noise.py` and `tests/test_realistic_noise.py` add unclipped-noise
  scenarios asserting false-alarm rate, per-class detection, the clean-month label and
  shared-event cases.

Behaviour changes to know about: single records between |z| 2 and 3.5 are no longer
reported unless a CUSUM alarm supports them; R3/R4/R5/R7 guardrails are relative;
`review_cases` gains `case_scope`, `vehicle`, `societies_affected`, `pct_flagged`;
flagged records gain `milk_class`, `milk_class_source`, `evidence_basis`;
recurring indicators gain `records_in_period` and `chance_probability`.

## 0.1.0

Initial alpha (`screening-v1-safety`).
