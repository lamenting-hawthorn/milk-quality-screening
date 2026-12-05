# Screening Methodology

## Intended use

This software prioritizes milk collection records for review, controlled
resampling, and suitable confirmatory testing. It is decision support for a
quality-control workflow.

It does not identify an adulterant, prove contamination, establish intent,
determine regulatory compliance, or prove fraud. A statistical threshold
crossing is not laboratory confirmation.

## Input measurements

The current engine accepts collection-level fields including quantity, fat,
solids-not-fat (SNF), corrected lactometer reading (CLR), collection date,
shift, facility, vehicle, and producer or society identifier. An optional
`Milk Class` column (`cow`, `mixed` or `buffalo`) declares the society's milk
class; unrecognized values are rejected as `invalid_milk_class`.

Interpretation depends on measurement provenance. In particular, SNF may be
formula-derived from fat and CLR rather than independently measured. Derived
variables must not be described as independent corroborating evidence.

## Baseline policy

Screening compares each record with prior observations for the same facility
and producer or society.

- Only months before the target month are eligible for its baseline.
- At least three prior months are required overall.
- A seasonal baseline requires at least two prior months in the same season.
- A seasonal group needs at least 15 records; otherwise the engine may use an
  all-year baseline with at least 30 records and reduce priority.
- Thin baselines require more extreme deviations before a signal is retained.
- Summer is currently configured as April through September; this is a
  configurable modeling assumption, not a universal biological boundary.

The engine uses pooled monthly means and variances for historical baselines.
This is a pragmatic alpha implementation and should be validated for each new
population, instrument, milk class, and operating environment.

## Screening signals

Methodology `screening-v2-controlled`. Every tunable threshold lives in one
place: `ScreeningConfig` in `pipeline.py` (`SCREENING_CONFIG`), overridable with
`dataclasses.replace`. The thresholds in force are also written to each analysis
bundle (`sections.methodology.config` and `guardrails_by_milk_class`).

A rule fires only when all three layers hold:

1. **z-score condition** against the society's own seasonal baseline.
2. **Relative guardrail**: a minimum absolute change from that society's
   baseline mean (percentage points for fat/SNF, CLR units for CLR). Guardrails
   are per milk class, so they work for cow, mixed and buffalo milk instead of
   being absolute cow-milk numbers.
3. **Sustained or large evidence**: either |z| >= 3.5 on a metric the rule uses
   (a single large deviation), or that metric's within-month one-sided CUSUM
   (reference k = 0.5, decision interval h = 5.0, in z units, records in date
   and shift order, per-record z capped at 6) is in alarm. A lone record at
   |z| = 2 to 3.5 is not enough.

| Rule | z-score condition | Relative guardrail | Neutral interpretation |
|---|---|---|---|
| R1 | SNF z < -2 | SNF at least `snf_drop` below baseline mean | Low-solids screen |
| R2 | SNF z > 2 | SNF at least `snf_rise` above baseline mean | High-solids screen |
| R3 | Fat z < -2.5 | Fat at least `fat_drop` below baseline mean | Low-fat screen |
| R4 | SNF z > 1.5 and fat z < -0.5 | SNF at least `snf_rise` above baseline mean | Composition-relationship screen |
| R5 | CLR z > 2 | CLR at least `clr_rise` above baseline mean | High-density screen |
| R6 | Quantity z > 2 and (fat z < -1.5 or SNF z < -1.5) | none | Volume-composition shift |
| R7 | CLR z < -2 | CLR at least `clr_drop` below baseline mean | Low-density screen |

Default guardrails (percentage points / CLR units from the society baseline mean):

| Milk class | `snf_drop` | `snf_rise` | `fat_drop` | `clr_drop` | `clr_rise` |
|---|---|---|---|---|---|
| cow | 0.5 | 0.7 | 0.5 | 2.0 | 1.5 |
| mixed | 0.6 | 0.8 | 0.7 | 2.2 | 1.7 |
| buffalo | 0.7 | 0.9 | 0.9 | 2.4 | 1.9 |

Milk class comes from, in order: a `milk_class` column on the records, the
`milk_classes` argument of `analyze_month`, or inference from the society's
baseline means. Inference lets fat (cow < 4.8, mixed < 6.0, else buffalo) and CLR
(cow < 28.2, mixed < 29.4, else buffalo) each vote; disagreement resolves to
`mixed`. The class and its source (`supplied` or `inferred`) and the evidence
basis (`single_record` or `cusum`) are recorded on every flagged record and in
the bundle. Supplying the class is preferable to inference.

The thin-baseline guard still applies: with fewer than 30 baseline records, a
signal is kept only if some fat, SNF or CLR |z| exceeds 3.5.

These thresholds are screening heuristics, not universal acceptance limits.
They require prospective validation before operational reliance.

### Measured operating characteristics (synthetic, realistic noise)

Measured with `python tests/realistic_noise.py --seeds 10`: 24 societies (8 per
milk class), unclipped Gaussian noise (per-record SD: fat 0.22, CLR 0.45,
quantity 8%), SNF derived from CLR and fat, five months of history, one target
month, 10 seeds. Water dilution is injected into 3 random records per society.

| | v1 (`screening-v1-safety`) | v2 (`screening-v2-controlled`) |
|---|---|---|
| Clean records flagged | 3.17% (472 of 14,880) | 0.027% (4 of 14,880) |
| Honest societies with at least one signal | 80.0% | 1.7% |
| Honest societies with a recurring indicator | 36.2% | 0.0% |
| 10% water detected: cow / mixed / buffalo | 98.3 / 32.1 / 24.2% | 100 / 99.6 / 97.1% |
| 5% water detected: cow / mixed / buffalo | 29.6 / 9.2 / 9.6% | 23.8 / 10.4 / 8.8% |
| 15% water detected: cow / mixed / buffalo | 100 / 99.6 / 51.7% | 100 / 100 / 100% |
| Balanced adulteration, 10%: cow / mixed / buffalo | 17.5 / 21.2 / 25.4% | 7.1 / 8.8 / 17.9% |

Trade-off (5 seeds, `python tests/realistic_noise.py --seeds 5 --sweep`):
lowering the single-record bar to |z| >= 3.0 raises the clean false-alarm rate to
about 0.1% and the share of honest societies with a signal to 5%; |z| >= 2.0
(effectively no control) gives 1.2% and 49%. Halving the guardrails roughly
doubles 5% water detection (47 / 58 / 59% cow / mixed / buffalo) but raises the
false-alarm rate to 0.20% and honest societies with a signal to 11.7%. The
default (|z| >= 3.5, CUSUM on, guardrails x1.0) gives 0.027% false alarms with at
least 97% detection at 10% water in every class. Under independent noise CUSUM
adds little; it matters for persistent shifts (at |z| >= 4.0 it lifts cow 10%
detection from 98.3% to 100% for 0.013 percentage points of extra false alarms).

These are synthetic numbers with independent Gaussian noise. Real data has
autocorrelation, instrument drift and heavier tails; measure on pilot data
before relying on them. Fat-only or CLR-balanced adulteration remains largely
invisible to fat/SNF/CLR screening.

## Recurring screening patterns

When the same society and screening category recur within a processed reporting
period, the engine emits a `RECURRING_SCREENING_PATTERN` indicator only if the
count is improbable under chance. For each society and category with at least two
signals, a one-sided binomial test compares the signal count with the number of
records the society submitted that period, using the expected per-record
false-alarm rate (`expected_false_alarm_rate`, default 0.002; the measured clean
rate is about 0.0003) and `recurring_alpha` = 0.01. The p-value is reported as
`chance_probability`. For a society with about 60 records a month, two signals
pass and one does not; for a society with 2,000 records two signals do not.
Called without the period's records, the function falls back to a bare count of
two (legacy behaviour).

The indicator is a starting point for operational follow-up: review source
integrity, verify the collection process, and collect a controlled resample.
It does not identify a substance, establish intent, or confirm an adverse
finding.

## Disabled repeated-spike rule

R8 is intentionally disabled. A fixed count of measurements above a percentile
does not account for exposure: producers with more collections have more
opportunities to exceed the threshold even when their process is stable. The
compatibility column remains present but is always zero.

Any future recurrence signal should model the number of opportunities and
control false-positive risk explicitly.

## Shared events

When more than 30% of active societies at a facility and shift show aligned
screening movement, the engine labels the pattern as a shared or seasonal event
and excludes those records from the individual review report, so that a
facility-wide or environmental pattern is not misrepresented as an individual
event.

Suppressed events are not discarded. Each one opens review cases:

- one `FACILITY` case (`SHARED_EVENT_FACILITY_REVIEW`) per facility, date, shift
  and direction, recording the societies affected and the percentage moving;
- one `ROUTE` case (`SHARED_EVENT_ROUTE_REVIEW`) for each vehicle on which at
  least two societies, and at least half of that vehicle's active societies on
  the shift, moved together. The `vehicle` column is used for this and nothing
  else; a route case suggests checking transport and in-transit handling, it does
  not establish tampering.

Cases are written to the bundle (`shared_event_cases`,
`sections.shared_event_review`), the `review_cases` table in SQLite (with
`case_scope` = `FACILITY` or `ROUTE`, `vehicle`, `societies_affected`,
`pct_flagged`; individual cases have `case_scope` = `SOCIETY`), the audit trail
(`shared_event_cases`) and the PDF (section 6A). They use the same status
workflow as other cases, and the executive summary counts them. Priority is
`REVIEW`.

## Priority adjustments

- Records below 10 units of quantity receive reduced screening priority.
- All-year fallback caused by thin seasonal history caps the highest priority.
- Outputs use `RESAMPLE`, `REVIEW`, and `MONITOR` as workflow priorities.

Priority is not probability, confidence in causality, or severity of harm.

## Required operational workflow

1. Review source integrity, units, date, shift, instrument, and milk-class metadata.
2. Check whether the pattern is individual or shared across a facility and shift.
3. Collect a controlled resample using documented chain of custody.
4. Repeat relevant measurements using appropriate calibrated or reference methods.
5. Choose confirmatory laboratory tests based on the observed evidence and context.
6. Record the disposition and reference result for later validation.
7. Never use the screening output alone for an adverse action.

## Validation requirements

Before production use, evaluate the system prospectively against independent
reference outcomes. Validation should be stratified by facility, instrument,
operator, season, milk class, and relevant demographic or operational groups.

At minimum, report:

- Sensitivity and specificity with uncertainty intervals
- Positive and negative predictive value at the deployment prevalence
- False-positive rate per record and per producer-period
- Calibration or priority yield for each screening category
- Missing-data and parser-rejection rates
- Drift in input distributions and signal rates
- Time from signal to controlled resample and confirmatory disposition

Do not publish a single overall "accuracy" number when subgroup performance,
class imbalance, or reference-test coverage is unknown.

## Known limitations

- Thresholds have not been established as regulatory or diagnostic limits.
- Correlated and formula-derived measurements can create redundant signals.
- Mean and standard-deviation baselines are sensitive to skew and outliers.
- Season definitions are coarse and may not match local biological conditions.
- Instrument calibration, temperature correction, feed, breed, disease, and
  sampling procedure may explain composition changes.
- The current engine does not ingest confirmatory outcomes or estimate causal
  probabilities.
- Per-record screening cannot see moderate dilution (about 5% water) or
  "balanced" adulteration that restores CLR; detection of those is low by design
  of the false-alarm control. Society records pool many farmers, so one
  farmer's dilution is averaged away.
- Guardrails and class bounds are defaults tuned on synthetic noise (cow, mixed
  and buffalo); they have not been validated on field data. Class inference can
  be wrong for unusual herds, so supply `milk_class` where known.
- CUSUM runs within a month on records ordered by date and shift; it does not
  carry over month boundaries. Shift-to-shift composition differences are not
  modelled separately in the baseline.
- The false-alarm figures assume independent noise and a well-estimated baseline.
  Autocorrelation, drift or a contaminated baseline will raise them.
- R1 and R7 together still escalate to `RESAMPLE` although SNF is often
  formula-derived from CLR and fat, so they are not independent evidence.

## Change control

The analysis bundle records a methodology version. Any change to thresholds,
baseline eligibility, seasonal routing, category mapping, or priority adjustment
must update tests and documentation and should advance that version. Historical
runs should remain reproducible under the version that produced them.

Version history: `screening-v1-safety` (absolute guardrails, per-record z tests);
`screening-v2-controlled` (relative per-class guardrails, single-record |z| >= 3.5
or CUSUM evidence, binomial recurring test, shared-event review cases, mode from
baseline eligibility).
