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

Interpretation depends on measurement provenance. Fat, SNF and CLR are two
independent measurements, not three: one of them is computed from the other two
(`SNF = 0.25 CLR + 0.22 fat + 0.72` is the ISI/BIS form; analysers and AMCUs use
close variants). Either SNF is computed from a hand-read or analyser CLR and fat, or an
ultrasonic analyser measures SNF and CLR is back-calculated. In both cases the third
number adds no information, so derived variables are never counted as independent
corroborating evidence.

The workbook can say which one is derived with an optional `Solids Provenance` column
(or the `solids_provenance` argument of `analyze_month`, keyed by society):

| Value | Meaning | Evidence used |
|---|---|---|
| `snf_derived` | SNF computed from CLR and fat | CLR is the measured density; SNF is a second view of it |
| `clr_derived` | CLR back-calculated from SNF and fat | SNF is the measured density; CLR is a second view of it |
| `independent` | SNF and CLR both genuinely measured | both are evidence, so both crossing counts as corroboration |

Aliases `formula`, `derived_snf`, `derived_clr`, `measured` are accepted; any other value
is rejected as `invalid_solids_provenance`. **When the workbook does not say, the engine
assumes `snf_derived`** (`ScreeningConfig.solids_provenance_default`), because that is the
common AMCU regime and the measurement model the synthetic benchmarks use. The assumption is
written to every flagged record (`solids_provenance`, `solids_provenance_source` =
`supplied` or `assumed`), to the bundle (`solids_provenance`, one row per society) and to
the explanation text. If a union's analyser is the other way round, supply the column.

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

Methodology `screening-v3-composite`. Every tunable threshold lives in one
place: `ScreeningConfig` in `pipeline.py` (`SCREENING_CONFIG`), overridable with
`dataclasses.replace`. The thresholds in force are also written to each analysis
bundle (`sections.methodology.config` and `guardrails_by_milk_class`).

A rule fires only when all three layers hold:

1. **z-score condition** against the society's own seasonal baseline, computed on the
   record **after the facility-shift common-mode shift is removed** (see
   [Common-mode removal](#common-mode-removal-and-shared-patterns)).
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
| **RL** low solids/density (composite of R1 and R7) | SNF z < -2 **or** CLR z < -2 | SNF at least `snf_drop` / CLR at least `clr_drop` below baseline mean | Low-solids/density screen (`LOW_DENSITY_COMPOSITION_SCREEN`) |
| **RH** high solids/density (composite of R2 and R5) | SNF z > 2 **or** CLR z > 2 | SNF at least `snf_rise` / CLR at least `clr_rise` above baseline mean | High-solids/density screen (`HIGH_DENSITY_COMPOSITION_SCREEN`) |
| R3 | Fat z < -2.5 | Fat at least `fat_drop` below baseline mean | Low-fat screen |
| R4 | density z > 1.5 (SNF or CLR) and fat z < -0.5 | density at least its `*_rise` guardrail above baseline mean | Composition-relationship screen |
| R6 | Quantity z > 2, **quantity at least `r6_qty_rise_fraction` (10%) above baseline mean**, **fat-kg not up by more than `r6_fat_kg_tolerance` (15%)**, and (fat z < -1.5 or density z < -1.5) | the fat or density decline must also reach the class guardrail (`r6_guardrail_fraction` = 1.0) | Volume-composition shift: litres rose, kilograms of fat did not follow |

**Why SNF and CLR are merged.** SNF and CLR are one measurement seen in two units, so R1
duplicates R7 and R2 duplicates R5. RL and RH are therefore single signals: the rule fires
when *either* representation crosses its own z-condition and guardrail (so no sensitivity is
lost against the old R1-or-R7 behaviour), but it is counted once. `consult_derived_measure`
(default on) controls whether the derived representation may trigger the rule; switch it off
to test only the measured one (`snf_derived`: CLR, `clr_derived`: SNF).

**Backward-compatible columns.** `R1_snf_drop`, `R2_snf_spike`, `R5_clr_spike`, `R7_clr_drop`
remain in outputs and now mean *which representation crossed* (so a record where both crossed
has R1 = R7 = 1); `RL_low_solids_density` / `RH_high_solids_density` are the composite signals.
R8 stays disabled and always 0. Screening categories are unchanged
(`LOW_DENSITY_COMPOSITION_SCREEN`, `HIGH_DENSITY_COMPOSITION_SCREEN`, `LOW_FAT_SCREEN`,
`COMPOSITION_RELATIONSHIP_SCREEN`, `VOLUME_COMPOSITION_SHIFT`). The single-representation
categories (`LOW_DENSITY_SCREEN`, `HIGH_DENSITY_SCREEN`, `LOW_SOLIDS_SCREEN`,
`HIGH_SOLIDS_SCREEN`) are no longer produced; the report still describes them for old bundles.

**No escalation of SNF + CLR.** In v2, R1 with R7 (or R2 with R5) escalated to `RESAMPLE` as if two
signals agreed. Now RL/RH is `REVIEW` on its own and `RESAMPLE` only with *independent*
corroboration (`independent_corroboration` = 1):

- fat, the other independent measurement, moves with density: fat z <= `corroboration_fat_z`
  (-1.5) and fat at least `corroboration_fat_guardrail_fraction` (0.5) of the class `fat_drop` guardrail
  below baseline (water lowers both; skimming plus solids lowers fat and raises density); or
- R3 or R6 fires on the same record; or
- the provenance is `independent` and both SNF and CLR crossed.

R6 always escalates to `RESAMPLE` (volume and composition are separate measurements).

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

| | v1 (`screening-v1-safety`) | v2 (`screening-v2-controlled`) | v3 (`screening-v3-composite`) |
|---|---|---|---|
| Clean records flagged | 3.17% (472 of 14,880) | 0.027% (4 of 14,880) | 0.013% (2 of 14,880) |
| Honest societies with at least one signal | 80.0% | 1.7% | 0.8% |
| Honest societies with a recurring indicator | 36.2% | 0.0% | 0.0% |
| 10% water detected: cow / mixed / buffalo | 98.3 / 32.1 / 24.2% | 100 / 99.6 / 97.1% | 100 / 98.3 / 94.6% |
| 5% water detected: cow / mixed / buffalo | 29.6 / 9.2 / 9.6% | 23.8 / 10.4 / 8.8% | 15.4 / 5.8 / 1.7% |
| 15% water detected: cow / mixed / buffalo | 100 / 99.6 / 51.7% | 100 / 100 / 100% | 100 / 100 / 100% |
| Balanced adulteration, 10%: cow / mixed / buffalo | 17.5 / 21.2 / 25.4% | 7.1 / 8.8 / 17.9% | 2.5 / 2.1 / 5.4% |
| Balanced adulteration, 15%: cow / mixed / buffalo | n/a | 27.5 / 50.4 / 75.8% | 10.8 / 31.2 / 62.5% |

The M1 benchmark (`milk-quality-benchmark --output-dir /tmp/m1 --seeds 10`, 240 injected records
per class per cell, pass mark: at least 90% detection of 10% water in every class and at most 1% false
alarms) gives, v2 then v3: 10% water detection cow 97.1 -> 98.3%, mixed 97.9 -> 98.8%, buffalo 97.5 -> 95.8%;
false alarms on clean records 0.027% -> 0.013%. Both pass.

**What v3 gave up, and why.** Detection of 5% water and of balanced adulteration is lower than in v2, and
buffalo 10% water is about two points lower. Two changes account for it. (1) R6 used to fire on a chance
upward quantity draw plus a weak fat or SNF dip with no guardrail; that chance coincidence counted as a
"detection" of 5% water (buffalo 8.8% -> 1.2% from the R6 conditions alone, common-mode removal off). (2) The
common-mode subtraction removes the morning/evening composition difference that the pooled baseline standard
deviation still includes, so z-scores are slightly conservative until baselines are shift-aware (balanced 15%
cow 19% -> 8% on 5 seeds with it on). In exchange the false-alarm control no longer depends on a high
single-record bar (next paragraph). 10% water in every class stays at or above 94%.

Trade-off (5 seeds, `python tests/realistic_noise.py --seeds 5 --sweep`), v2 then v3: with no evidence control
at all (|z| >= 2.0) the clean false-alarm rate is 1.18% -> 0.108% and honest societies with a signal 49% -> 5.8%,
because the common-mode subtraction removes the shared movement that used to flag records. Lowering the bar to
|z| >= 3.0 gives 0.094% -> 0.027% (5.0% -> 1.7% of societies). Halving the guardrails roughly doubles 5% water
detection (v3: 41 / 55 / 55% cow / mixed / buffalo) but raises the false-alarm rate to 0.28% and honest societies
with a signal to 12.5% (v2: 0.20% and 11.7%). The default (|z| >= 3.5, CUSUM on, guardrails x1.0) is unchanged.
Under independent noise CUSUM adds little; it matters for persistent shifts.

Shared-pattern behaviour (`python tests/realistic_noise.py --seeds 10 --shared`, 10 seeds):

| Scenario | Result |
|---|---|
| Clean month | 0.1 systemic common-mode cases and 0.2 route cases per month (24 societies, 7 vehicles, 62 shifts) |
| Every society 3% lower in fat and CLR for the month | 2 of 14,880 records flagged with common-mode removal vs 243 without; systemic cases opened on 31 days per seed (310 over 10 seeds) |
| Every society 8% lower | 3 flagged vs 11,156 (75% of records) without; systemic cases on every day |
| 3 societies on one vehicle, 10% water, same shift | route case reported in 100% of trials; 97% of those records also flagged individually |
| 2 societies on one vehicle, 10% water | route case reported in 98.6% |
| 3 societies on one vehicle, 5% water | route case reported in 74%, though only 11% of the records are flagged individually |
| 2 societies on one vehicle, 5% water | route case reported in 17% (12% flagged individually) |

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
rate is about 0.00013) and `recurring_alpha` = 0.01. The p-value is reported as
`chance_probability`. For a society with about 60 records a month, two signals
pass and one does not; for a society with 2,000 records two signals do not.
Called without the period's records, the function falls back to a bare count of
two (legacy behaviour).

**Statistical caveats.** The binomial test assumes the records are independent
trials with a common per-record rate. They are not: consecutive records from a
society are autocorrelated, and they share one baseline, so one baseline error or
one genuine shift produces correlated signals. Both make the test
anti-conservative (p-values too small, more indicators than `recurring_alpha`
suggests). There is also no multiple-comparison correction across the
society x category groups tested in a period. The `expected_false_alarm_rate` of
0.002 is deliberately set above the measured clean rate (about 0.00013) as a
safety margin, not as a correction for either problem: it is a conservative
guess that happens to absorb some of the excess, not a calibrated adjustment.
Treat the indicator as a prioritisation aid, and do not read `chance_probability`
as a literal probability.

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

## Common-mode removal and shared patterns

Replaces the v2 shared-event filter. That filter computed the share of societies among the
already-flagged records and dropped records from the report when it exceeded 30%. It could never remove
a moderate union-wide shift (which simply inflated the flags), and it suppressed exactly the pattern that
matters most: a cluster of 10 to 30% of societies on one route, which is a tanker or chilling-centre
signature, not noise. It is retired. **No society record is suppressed any more**; `seasonal_likely` is kept
as a column and is always 0, and the `seasonal_suppressed` counts are always 0.

### Common-mode removal

For each facility shift (facility, date, shift) with at least `common_mode_min_societies` (6) active
societies, the engine estimates a common shift per metric (fat, SNF, CLR, quantity) from **all** active societies
that have a baseline, as the centre of their relative residuals (`value / baseline mean - 1`), and divides it out
of every society's record before any z-score, CUSUM or guardrail is evaluated. A weather, feed, analyser-recalibration
or rate-chart shift that moves everyone therefore moves the day's baseline instead of flagging every society.

The centre is the median, unless a large minority has pulled it off the main body of societies (more than
0.8 sigma from the median of the densest half): then the median of the densest half is used. With 43% of
societies diluted by 20% a plain median is biased by about -1.2 sigma and would make the undiluted majority look
high. A shift in more than half the societies cannot be told apart from a facility-wide cause by composition alone;
it is subtracted and **reported as a systemic case**, never absorbed silently. The applied shifts are on every
flagged record (`cm_fat_pct`, `cm_snf_pct`, `cm_clr_pct`, `cm_qty_pct`) and in its explanation. With
fewer than 6 societies the subtraction is skipped. It can be switched off with `common_mode=False`.

### Shared patterns reported as cases (never suppression)

Cases go to the bundle (`shared_event_cases`, `sections.shared_event_review`), the `review_cases` table in SQLite
(`case_scope` = `FACILITY` or `ROUTE`, `vehicle`, `societies_affected`, `pct_flagged`; society cases are `SOCIETY`),
the audit trail and the PDF (section 6A). Each has a `pattern_type` and uses the same status workflow as other cases,
priority `REVIEW`:

| `pattern_type` | scope | Opened when | Category |
|---|---|---|---|
| `COMMON_MODE_SHIFT` | FACILITY | the common shift on a facility day has median |z| >= `common_mode_report_z` (1.5) on fat, SNF or CLR. One case per facility day and direction (shift `M`, `E` or `M+E`), with `common_mode_shift_pct`. This is the systemic queue: check analyser calibration or formula, reception, feed, weather, rate chart, or tampering at a shared point, with a reference test on a sample of societies | `COMMON_MODE_SHIFT_REVIEW` |
| `FACILITY_CLUSTER` | FACILITY | more than `shared_event_fraction` (30%) of the facility shift's active societies are individually flagged in the same direction after common-mode removal. The records stay in the report; the case adds context and names any vehicle that accounts for it | `SHARED_EVENT_FACILITY_REVIEW` |
| `ROUTE_CLUSTER` | ROUTE | societies on one vehicle moved together, see below | `SHARED_EVENT_ROUTE_REVIEW` |

**Route (vehicle) clusters.** After common-mode removal, for every vehicle on every facility shift (flagged or not) the engine
computes a Stouffer statistic `sum(z) / sqrt(n)` over the vehicle's societies on three channels: density down, density up
(each on the primary solids measurement for the society's provenance, so SNF and CLR are not two votes), and fat down. A
case is opened when the statistic reaches `route_stouffer_z` (4.0), at least `route_min_societies` (2) societies and at least
`route_share` (50%) of the vehicle's societies moved by `route_member_z` (1.5) sigma, and the median member move is at
least half the class guardrail. Societies do not need to be individually flagged, which is the point: 3 societies at 5%
water are individually weak and jointly clear. A route case suggests checking transport, in-transit handling, compartment
and instrument records; it does not establish tampering. The `vehicle` column is used for this and nothing else.

## Priority adjustments

- RL/RH (composite solids/density) is `REVIEW` alone and `RESAMPLE` only with independent corroboration; R6 is `RESAMPLE`;
  R3 and R4 are `REVIEW`.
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
- Which of SNF and CLR is derived is assumed (`snf_derived`) unless the workbook says so. If an analyser measures
  SNF and back-calculates CLR, supply `solids_provenance` or the measured and derived roles are reversed (the composite
  still fires through either representation, but `independent` provenance is the only case where both count).
- The formula-derived measurement can carry a union- or state-specific bias of 0.1 to 0.5 SNF points
  (the same size as 2 to 6% water). Per-society baselines absorb a constant bias but not a formula or analyser change,
  which shows up as a common-mode case. Temperature correction of CLR is not modelled.
- Common-mode removal uses the societies present on that facility shift. A genuine facility-wide event affecting more than
  half the societies is subtracted and reported only as a systemic case, not as individual signals. A small facility
  (fewer than 6 societies) gets no subtraction. The estimate adds a little noise to every record.
- The baseline standard deviation still includes shift-to-shift (morning/evening) composition differences that the
  common-mode removal eliminates, so z-scores are conservative; shift-aware baselines would recover some power
  (5% water and balanced adulteration are detected less often than in v2).
- Route clusters are only as good as the `vehicle` column. 2 societies on a vehicle at 5% water are reported about one
  time in six; a route case is a pointer for investigation, not evidence of tampering. A clean month opens about 0.2
  route cases per 24-society facility by chance.
- The recurring indicator and the thin-baseline guard are unchanged and not common-mode aware beyond the adjusted z-scores.

## Change control

The analysis bundle records a methodology version. Any change to thresholds,
baseline eligibility, seasonal routing, category mapping, or priority adjustment
must update tests and documentation and should advance that version. Historical
runs should remain reproducible under the version that produced them.

Version history: `screening-v1-safety` (absolute guardrails, per-record z tests);
`screening-v2-controlled` (relative per-class guardrails, single-record |z| >= 3.5
or CUSUM evidence, binomial recurring test, shared-event review cases, mode from
baseline eligibility); `screening-v3-composite` (R1/R7 and R2/R5 merged into composite
solids/density signals with measurement provenance and independent-corroboration escalation,
R6 with relative-volume, guardrail and fat-kg conditions, common-mode removal per facility shift
replacing the 30% suppression filter, systemic/facility/route-cluster cases).
