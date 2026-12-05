# 06 Protocols for the data-only experiments: M1, M2, M4

Status: draft. These experiments need data but no farmer contact and no new
physical samples (M4 may need paired readings; see its inputs). Pass marks for
M1 and M2 were not given in the brief, so those below are **proposals** that must be
fixed and pre-registered before anyone looks at results `[CONFIRM: STATS, QA]`.

Rules for all three:
1. Freeze the engine version first (commit hash, methodology version, thresholds). Record it in `templates/experiment_run_log.md`.
2. Split data **by time**. Develop and tune only on the earlier part (for example months 1 to 12). Report on the later part (months 13 to 24) that was not used to tune. If there are only 12 months, say so and treat every result as exploratory.
3. Baselines use only earlier months (the engine already enforces this).
4. Report every pre-registered result, including failures.
5. Confidence intervals: Wilson 95% for proportions; bootstrap by society for anything with clustering.

---

## M1 Detection benchmark on real data

**Question.** On the union's own data, how many alerts does the engine raise, and
how well does it detect known, injected problems, by milk class?

**Why injected.** Real data have no trusted labels. We cannot compute a true
false-positive rate from them. We can measure the alert rate on real data,
and the detection rate for events we put in ourselves.

### Inputs
- D1 workbooks, 12 to 24 months, validated with `milk-quality-validate`.
- Milk class per society (cow, buffalo, mixed) `[CONFIRM: VET]`.
- Frozen engine version. Run the version before and after the planned fixes in `/home/claude/wt/AUDIT.md`
  (mode label, class-relative guardrails, false-alarm control, shared-event queue), so the effect of each fix is visible.

### Steps
1. **Validation report:** accepted and rejected rows, schema fingerprint, missing months per society. Rejection rate above 2% is reported as a data-quality finding `[CONFIRM: IT]`.
2. **Natural run:** process months in time order. Record, per month, per society, per class: records, alerts, priority levels, recurring-pattern indicators, shared events suppressed.
3. **Alert-rate metrics (real data):**
   - Alerts per 1,000 society-shift records.
   - Share of societies with at least one alert per month.
   - Share of societies with a `RECURRING_SCREENING_PATTERN` in a quarter.
   - Alerts per society per day (needed for the M5 workload limit).
   - Suppressed shared events per month.
   These are **alert rates**, not false-positive rates, because some real alerts may be true.
4. **Injection benchmark.** Copy real records from the evaluation period and edit them. Real records are the "noise". Use seeded random choices and keep the seed.

   | Injection | How the record is changed | Levels |
   |---|---|---|
   | Water | Multiply fat, SNF and CLR by (1 - w). CLR is close to linear in dilution; check with the lab or a standard table `[CONFIRM: LAB]` | w = 5, 10, 15, 20% |
   | Balanced water | Water as above, then add solids to restore most of SNF and CLR (as skim milk powder, sugar or urea would), leaving fat low | w = 10, 15% with SNF restored to within 0.1 to 0.2 of baseline |
   | Fat removal | Reduce fat only | 0.5, 1.0 points |
   | Added solids | Raise SNF and CLR | +0.3, +0.6 SNF |
   | Neutraliser | No composition change. Include to show it is invisible to this method | n/a |
   | Partial society | Apply the change to a share f of the society's volume, so the society average moves by f x effect | f = 10%, 25%, 100% |

   Patterns: one shift; 3 consecutive days; 14 consecutive days. Choose society,
   start date and shift at random. At least 200 independent events per injection
   x level x pattern, split across classes. This gives a Wilson half-width of
   about 5 points at 80% detection per cell `[CONFIRM: STATS]`.

5. **Detection definition** (pre-registered): an injected event is detected if
   at least one alert for that society falls in the injected period or
   within the next 2 shifts. Also record time to first alert.
6. **Report** a table of detection rate with CI by class x injection x level x pattern x share f.
7. **Compare** with the synthetic figures in AUDIT.md (4.0% of clean records flagged; detection by class). State whether real data agree.

### Metrics and proposed pass marks

| Metric | Proposed pass (to pre-register) |
|---|---|
| Alerts per society per day | Mean 5 or fewer at society level, so a farmer-level system cannot exceed the M5 limit |
| Alerts per 1,000 records | 10 or fewer (1%) on the evaluation period, after excluding shared events `[CONFIRM: QA]` |
| Society-quarters with recurring-pattern indicator | 10% or fewer (the AUDIT stress test, on synthetic clean data over several months, gave 14 of 24 societies, about 58%) |
| Detection of 10% water, whole society, any pattern 3 days | 80% or more **in each milk class**, including buffalo |
| Detection of 15% water | 90% or more in each class |
| Detection of balanced water at 10% | Report only. A low rate is an expected limit, not a fail |
| Neutraliser | Report only. Expect near zero |

A "fail" on a proposed mark means the detector is not ready for M5.

### Known biases and limits
- Real data may already contain adulteration, which widens baselines and hides events. Real alerts are not all "false".
- Injections follow our assumptions about how adulteration changes composition. Real practice can differ. Optimistic for composition-based rules.
- Society averages hide single-farmer events. Report detection by share f.
- Do not tune the detector on the evaluation period.
- Instruments differ across societies; drift can look like events (see M4).
- Milk class labels may be wrong or change with season `[CONFIRM: VET]`.
- Class imbalance: if one class has few societies, say so; wide intervals are a result.

### Outputs
Validation report, alert-rate tables, detection table with CIs, a list of all
parameters and seeds, run log entry.

---

## M2 Retrospective check against plant lab records

**Question.** Did the engine, run on past collection data, raise alerts around the
times when the plant lab found or rejected adulterated milk?

### Inputs
- D1 workbooks and D2 lab log for the same period; milk class table.
- D2 must include `reason_for_test`, `consignment_id` and `source_dcs_list` (file 01).
- The union's testing policy (what is tested, how chosen).

### Steps
1. **Build the unit.** Unit = consignment-shift (tanker or lot, date, shift). Link
   D2 to D1 through `consignment_id` or `vehicle` + date + shift, and expand to its
   source societies. Report the share of D2 rows that could not be linked. Below 80% linked, stop and fix the join with the union `[CONFIRM: QA]`.
2. **Define lab-positive.** From D2: an adulterant-class test with outcome positive, or a
   rejection for adulteration (water, urea, starch, detergent, sugar, neutraliser, salt, hydrogen peroxide, formalin).
   Exclude rejections for sourness, microbial load (MBRT), alcohol, temperature, antibiotics, since composition data
   cannot be expected to show them. Keep them in a separate descriptive table.
3. **Define lab-negative.** A lab-tested consignment-shift with the same tests and a negative outcome.
4. **Run the engine** in time order on D1 (frozen version). Collect alerts.
5. **Alert window** (pre-registered): an alert in any source society of the consignment on the same shift or the previous shift. Secondary: the same day.
6. **Analysis**:
   - Recall: fraction of lab-positive consignment-shifts that have an alert in the window.
   - Alert rate among lab-negative tested consignment-shifts.
   - Lift: P(lab-positive | alert in window) / P(lab-positive | no alert), among lab-tested only.
   - Null comparison: permute alert dates within each society (keeping each society's alert count) at least 1,000 times, and recompute recall. Report observed recall against this null.
   - Stratify by adulterant, `reason_for_test`, milk class, society size, and facility.
   - Eligibility: only consignments where the engine had a valid baseline (at least 3 prior months).
7. Report with Wilson (recall) and permutation (null) intervals.

### Metrics and proposed pass marks

| Metric | Proposed pass |
|---|---|
| Recall of lab-positive consignment-shifts (eligible baseline) | 50% or more, and above the permutation null with a 95% interval that excludes the null |
| Lift (lab-tested only) | 2 or more, with the lower CI bound above 1 |
| Alert burden | As M1 |

These are modest and may not be met. Many lab-found cases are probably obvious
to the senses (visibly watery milk), so recall on them might look high for the
wrong reason. Interpret with the biases below.

### Known biases (state these in every report)
- **Recall only over lab-tested consignments.** Lab-negative truth exists only for tested lots. Untested lots have no label, so **specificity and precision for the whole stream cannot be computed.**
- **Selection into testing.** Plants usually test when something looks or smells wrong, or on a schedule. Suspected lots are more likely both to be tested and to be positive. Recall is likely **overstated** for obvious cases and **unmeasured** for subtle ones. Stratify by `reason_for_test` and report the random-schedule stratum separately; it is the least biased.
- **Missing rejected milk.** Rejected lots may be absent from D1 (never recorded as received). Check, and say how many lab-positive lots have no D1 record.
- **Pooling.** A tanker mixes many societies, so one dilution event is spread across the consignment and signals shrink. Society-level alerts may not match.
- **Time alignment and shift codes** differ between systems.
- **The lab log is not a gold standard** if it records kit results. Use confirmatory results where possible, and say what the "positive" means (kit or reference method).
- **Duplicates and re-tests** of one consignment must be collapsed.
- Small numbers of positives give wide intervals.

### Outputs
Linkage report, 2 x 2 table (alert window x lab result, tested only), recall,
lift, permutation null, stratified tables, list of unlinked rows, run log entry.

---

## M4 Analyser drift detection (AMCU vs plant reference)

**Question.** Can the method flag a 0.2 fat-point bias in an AMCU, compared
with a plant reference, within 7 days, with an acceptable false-alarm rate?

**Pass (given):** flag a 0.2-point fat bias within 7 days. This protocol makes
that precise below.

### Inputs
- Paired readings for the same milk: AMCU fat vs reference fat (template `amcu_vs_reference.csv`). Preferred pairing, best to worst:
  1. Split sample: a sample of the same can or bulk, run on the AMCU and on the plant reference analyser (or Gerber) the same day.
  2. Society daily mean from AMCU (weighted by quantity) vs plant reading of the BMC or tanker holding only that society's milk.
  3. Society daily mean vs plant reading of a pooled tanker (weak: many societies mixed).
- D4 calibration and service dates and before/after offsets.
- D3 AMCU data for the same instruments.
- Reference method and its own precision (Gerber and analysers differ by a small bias; state it) `[CONFIRM: LAB, QA]`.

### Steps
1. **Define the signal.** For each instrument and day, `d = AMCU fat - reference fat` (mean of that day's pairs). Optionally the same for SNF.
2. **Reference window.** Take the first 28 days after a calibration (or the first 28 days of data) as the baseline: estimate mean `m0` and standard deviation `s0` of `d`.
3. **Detector.** One-sided and two-sided CUSUM or EWMA on `(d - m0)`. Choose reference value `k` = 0.1 (half the target shift) and the decision limit `h` so the false-alarm rate on baseline data is at most one per instrument per quarter (about 1 in 90 days). Tune `h` on the earlier data only. Use simulation if `s0` is large `[CONFIRM: STATS]`.
4. **Pairs needed.** For a simple weekly test of the mean of `d` (one-sided, 5% error, 80% power), pairs per week `n = (1.645 + 0.842)^2 x (s0 / 0.2)^2`. For `s0 = 0.15`, about 4 pairs per week. For `s0 = 0.30`, about 14 per week. If an instrument has fewer pairs than needed, the 7-day target cannot be met. Report this by instrument.
5. **Injection test.** On real paired data (instruments without a known event), add a step bias of 0.1, 0.2, 0.3 fat points starting at a random day; repeat at least 200 times per level (random start). Record the detection delay.
6. **Real events.** For each recorded calibration or breakdown with a before-offset of 0.15 or more in magnitude, check whether the detector had flagged it before the calibration date, and how many days earlier.
7. **False alarms.** Count flags on stable periods (no event in the previous and next 28 days).

### Metrics and pass marks

| Metric | Pass |
|---|---|
| Detection of a 0.2 fat-point step within 7 days (injection) | 80% or more of injections (proposal) `[CONFIRM: STATS]`. Report with Wilson CI and by instrument type |
| False alarms | One per instrument per quarter or fewer (proposal) |
| Median delay for 0.2 bias | 7 days or fewer. Report for 0.1 and 0.3 too |
| Real events | Report: share flagged before calibration; median days of warning. No pass mark; number of events may be small |

### Known biases and limits
- The reference is not truth. Gerber vs analyser, and temperature, can differ by a few hundredths to tenths of a fat point. A detector measures change, not absolute accuracy.
- Pairing mismatch: cream separation, mixing, transport and sampling can create a difference unrelated to the analyser. Split-sample pairing is much better than pooled-tanker pairing.
- Calibration events are usually done because someone suspected a problem. The set of real events is not random.
- Real drift may be gradual, not a step, or depend on fat level.
- Adulteration moves the AMCU and the reference in the same direction only if both measure the same milk; with different points in the chain, dilution can look like drift.
- Few instruments and few events. Do not generalise to all makes and models.
- Daily pair counts change with society size and season.

### Outputs
Paired-data coverage per instrument, chosen `k` and `h`, detection table by bias
size, false-alarm count, real-event table, run log entry.
