# Validation experiment harnesses

Three harnesses from the validation plan live in the `experiments/` package. They call only the
public functions of `pipeline` (`analyze_month`, `compute_society_month_stats`, `season_for_month`,
`load_all`) so they work with any engine version that keeps that API. They need no network.

```bash
pip install -e ".[reporting,dev]"
```

All outputs are screening-validation evidence. A flag is a prompt for confirmatory testing, never proof
of a specific adulterant.

## M1 - detection benchmark (`milk-quality-benchmark`)

Builds history exactly as `run_pipeline` does (prior months only), injects adulteration into random
records of a target month and measures how often the engine reports them.

```bash
# built-in synthetic estate (cow / mixed / buffalo), 20 seeds
milk-quality-benchmark --output-dir out/m1 --seeds 20

# real monthly workbooks; target = latest month; optional DCS -> class mapping
milk-quality-benchmark --source-dir data/input --class-map classes.csv --target 2026-04 --output-dir out/m1
```

| Scenario | Model (level = fraction `L`) |
|---|---|
| `water` | fat and CLR x (1-L); quantity / (1-L) |
| `water_solids` | fat x (1-L); CLR restored (unchanged); quantity / (1-L) |
| `skim_solids` | fat x (1-L); CLR + 10L |

SNF is recomputed from CLR and fat (`0.25*CLR + 0.22*fat + 0.72`, keeping each record's own residual).
Default levels are 3, 5, 10, 15, 20 and 25 percent. Per seed the synthetic estate is regenerated; for real
data the data are fixed and only the injected records vary. `--per-society` (default 3) records per
society are injected per cell. Synthetic noise is configurable (`--fat-sd`, `--clr-sd`, `--qty-rel-sd`,
`--societies-per-class`, `--classes`); values are rounded like analyser output but never clipped.

Milk class for real data comes from `--class-map` (CSV columns `dcs,class`), otherwise it is inferred
from baseline fat and CLR by nearest class centroid. Only societies with prior-month history are injected.

Outputs in `--output-dir`: `benchmark_results.csv` (long form: `kind` = detection or false_alarm, scenario,
level, class, n, events, rate, 95% cluster-bootstrap `ci_low`/`ci_high`), `benchmark_summary.md`,
`benchmark_detection.png`. The pass mark is printed: at least 90% detection of 10% water in every class
with at most 1% false alarms on clean records (`--fail-on-miss` turns a miss into exit code 1). A full 20-seed
synthetic run takes a few minutes.

**About the intervals.** Records inside one (seed, society) share a baseline and a society-month, so they are
not independent trials; the effective sample size is closer to seeds x societies than to the number of
injected records. The reported intervals are therefore percentile bootstrap intervals that resample whole
(seed, society) clusters (2,000 resamples, fixed RNG seed). A record-level Wilson interval would be too narrow
and is not reported (the in-memory tables keep it as `wilson_low`/`wilson_high` for comparison). With few
seeds the cluster count is small, so the intervals are themselves rough: use many seeds.
In the default synthetic run only 3 records per society are injected per cell, so the clusters are small and
the bootstrap intervals come out close to the Wilson ones; the difference grows with `--per-society` and on real data.

## M2 - retrospective check against plant lab records (`milk-quality-retrospective`)

Runs the pipeline blind month by month and matches flags to lab outcomes.

```bash
milk-quality-retrospective --write-example demo/        # synthetic workbooks + lab log
milk-quality-retrospective --source-dir demo/workbooks --lab-log demo/lab_log.csv \
    --tolerance-days 1 --output-dir out/m2
```

Lab log CSV (headers case-insensitive; a ready example is `experiments/examples/lab_log_example.csv`):

| Column | Required | Meaning |
|---|---|---|
| `date` | yes | `YYYY-MM-DD` or `DD-MM-YYYY` |
| `shift` | yes | `M`/`Morning`, `E`/`Evening`; blank matches either shift |
| `dcs` | yes | Society number |
| `vehicle` | no | If given, must equal the workbook vehicle |
| `test` | yes | Test name (free text) |
| `result` | yes | `pass`/`fail` (also `negative`/`positive`, `not_detected`/`detected`) |
| `rejected` | yes | `yes` / `no` |
| `adulterant` | no | Adulterant found, free text |

A lab row is a **confirmed problem** if the result is a fail/positive or `rejected` is yes. A lab row matches
workbook records with the same DCS and shift (and vehicle, if given) within `--tolerance-days`; it is flagged
if any matched record is in the engine's report.

Reported: recall (confirmed problems flagged), precision (flagged consignments the lab confirmed),
specificity, flags per 1,000 screened records, a confusion table, flags with no lab test, and lead time
(lab date minus the earliest flag for that DCS within `--lead-window-days` before the lab date). Lab rows that
match no workbook record, or fall where the engine has no baseline, are counted and excluded.

**Selection bias.** The lab tests only some consignments, typically ones already suspicious. Recall and
precision are over lab-tested consignments only, and say nothing reliable about all milk collected. Every
report states this.

Outputs: `retrospective_matches.csv` (one row per lab row), `retrospective_summary.json`,
`retrospective_report.md`.

## M4 - analyser drift detection (`milk-quality-drift`)

```bash
milk-quality-drift --write-example demo/pairs.csv     # planted +0.30 fat / +0.45 SNF offset on one society
milk-quality-drift --pairs demo/pairs.csv --fat-threshold 0.2 --snf-threshold 0.3 --output-dir out/m4
```

Paired CSV: `date, shift, dcs, amcu_fat, amcu_snf, ref_fat, ref_snf` (optional `device` tracks each
`dcs/device` separately; a metric is analysed when both its columns exist).

For each unit and metric the daily mean of `amcu - ref` is monitored with a two-sided tabular CUSUM
(allowance k = threshold/2, decision limit `--h-sigmas` x robust day-to-day SD, default 5). On an alarm the bias
is estimated since the CUSUM last sat at zero, with a 95% confidence interval and the probability that the
true |bias| exceeds the threshold; a drift flag requires |bias| at or above the threshold. `--method rolling`
uses a rolling-mean test instead (`--window`, default 5 days). Defaults: 0.2 pp fat, 0.3 pp SNF.

Outputs: `drift_results.csv` (every series, with detection date, estimated onset and days from onset to
detection) and `drift_report.md`. Bias is relative to the plant reference, which has its own error. For
synthetic data the planted onset date is returned by `generate_drift_data`, so true days-to-detection can be
measured; the test suite asserts detection within 7 days.

## Tests

`pytest tests/test_experiments_*.py` runs in well under a minute and needs no network.
