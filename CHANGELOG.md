# Changelog

## 0.3.0 - methodology `screening-v3-composite`

Acts on the v2 research review: SNF and CLR are one measurement, and the shared-event filter hid the patterns
it should have surfaced.

- **Composite solids/density rules.** R1 (low SNF) and R7 (low CLR) merge into one low-solids/density signal
  (`RL_low_solids_density`); R2 and R5 into `RH_high_solids_density`. They fire when either representation
  crosses its own z-condition and class guardrail, but count once, so R1 + R7 no longer escalates to `RESAMPLE`.
  `RESAMPLE` needs independent corroboration (fat moving with density, R3/R6, or SNF and CLR both genuinely
  measured). The `R1`/`R2`/`R5`/`R7` columns remain and now mean which representation crossed. Categories
  unchanged; the single-representation categories are retired.
- **Measurement provenance.** Optional `Solids Provenance` column / `solids_provenance` argument
  (`snf_derived`, `clr_derived`, `independent`). Default `snf_derived` is an explicit assumption, recorded per
  flagged record (`solids_provenance`, `solids_provenance_source`) and in the bundle.
- **R4 and R6.** R4 evaluates density through the same representations. R6 now needs a relative volume rise
  (10%), the class-aware composition guardrail and fat-kg conservation, instead of z-scores alone.
- **Common-mode removal.** For each facility shift the robust centre of all active societies' relative residuals
  is removed from every society's record before the rules run (`cm_*_pct` columns record it), so weather, feed
  and analyser shifts do not flag everyone.
- **Shared-event filter retired.** Nothing is suppressed (`seasonal_likely` is always 0). Instead: systemic
  `COMMON_MODE_SHIFT` cases, `FACILITY_CLUSTER` cases (records stay in the report) and `ROUTE_CLUSTER` cases from
  a Stouffer test on every vehicle, flagged or not. Shared cases gain `pattern_type`, `channel`, `statistic`,
  `common_mode_shift_pct`.
- **Measured (synthetic, 10 seeds):** clean records flagged 0.027% -> 0.013%; honest societies with a signal
  1.7% -> 0.8%; 10% water detected cow / mixed / buffalo 100 / 99.6 / 97.1% -> 100 / 98.3 / 94.6% (M1: 97.1 /
  97.9 / 97.5% -> 98.3 / 98.8 / 95.8%); a uniform 3% union-wide shift flags 2 records of 14,880 instead of 243;
  3 societies on one vehicle at 10% water open a route case 100% of the time, at 5% 74%. Cost: 5% water and balanced
  adulteration are detected less often (5% water 23.8 / 10.4 / 8.8% -> 15.4 / 5.8 / 1.7%).
- **API.** `apps/api` can use the `farmer_screening` engine as its scorer through an opt-in adapter
  (`DCS_SCORER=dcs_api.farmer_screening_adapter:build`); the stub remains the default.
- **Housekeeping.** `ruff check .` is clean repo-wide; CI also runs the apps API tests and the PWA tests and build
  (Node 20); `pytest` at the repo root does not collect `apps/`.

Behaviour changes to know about: a record previously suppressed as a shared event is now in `report` (with a case
alongside); `diagnose()` returns `REVIEW` for SNF + CLR without corroboration; `build_shared_event_cases` takes the
prepared records; `seasonal_filter` is a deprecated alias of `annotate_flag_context`.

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
