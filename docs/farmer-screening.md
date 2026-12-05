# Farmer-level screening (v2 core)

The monthly pipeline screens society-level aggregates. This package,
`farmer_screening`, screens **individual farmers** on the data that automatic
milk collection units (AMCUs) at village dairy cooperative societies (DCS)
already record for every farmer, every shift: quantity, fat, SNF, usually CLR.

> [!IMPORTANT]
> Output is a **screening signal** that ranks farmer-days for a **re-test** or a
> **lab sample**. It does not identify an adulterant, establish intent, or prove
> fraud. No code path recommends rejecting milk or penalising a farmer.

## Data model and loader

One row per society x farmer x date x shift (M/E): `society_id, farmer_id, date,
shift, quantity_l, fat_pct, snf_pct` plus optional `clr, milk_type
(cow/buffalo/mixed), analyser_id`.

`farmer_screening.loader.load_records(path)` reads CSV/Excel, accepts common
column aliases (`DCS`, `Member ID`, `Qty`, ...), parses day-first dates, and
validates every row. Invalid rows are **returned with a reason**, never silently
dropped: bad/missing date, shift not M/E, non-numeric or implausible values
(e.g. fat 45), unknown milk type, duplicate key (first kept). Missing required
columns raise `SchemaError`. When CLR is absent it is estimated from SNF and
fat (derived, flagged, never treated as independent evidence).

```bash
farmer-screening-run collection.csv --out-dir out/ [--date 2026-01-15] [--cap 5]
# writes out/alerts.csv, out/society_notices.csv, out/rejected_rows.csv, out/validation_report.json
```

## Method

All modelling is walk-forward: a farmer-day is scored using only that farmer's
records **before** the scored date; baselines are updated after scoring. Tests
assert that truncating or rewriting the future leaves earlier scores unchanged.

1. **Per-farmer baselines (explainable).** For each farmer and shift, an
   exponentially weighted mean and absolute deviation (half-life about 21
   readings) of log fat, SNF, CLR, volume and the fat/SNF ratio. The decay lets
   the baseline follow lactation (fat rises, volume falls) and season.
   Suspicious days (a pattern z above 2, below the alert level) are not learned from, for at most 10
   consecutive days, so a cheating farmer does not teach the baseline that
   diluted milk is normal.
2. **Seasonal adjustment** has two parts: the decaying baseline follows the slow
   Oct-Mar flush ramp, and the **society common mode** (median residual of the
   *other* established farmers on the same shift and day, leave-one-out: the scored farmer never contributes
   to their own correction) is subtracted, which removes the
   remaining lag and any shared weather/feed/analyser movement. The common mode
   is the one same-day input; it uses other farmers' same-shift readings only.
3. **Patterns and charts.** Two standardised patterns per farmer-day:
   *dilution* (fat and SNF both low) and *ratio* (fat low relative to SNF, which
   catches skimming and water-plus-solids). Each gets a one-sided CUSUM
   (k=1.25, h=8) next to a single-day threshold (z=5). The alert score is the
   larger of the two, divided by its threshold; an alert needs score >= 1.
   Volume and CLR are tracked and quoted in the reason text; they are not
   scored on their own because day-to-day volume scatter (about 10%) is too
   large to help (tuning showed volume weight increased false alarms without
   improving detection).
4. **Multivariate residual score (optional).** `--mv mahalanobis` (robust
   covariance, MinCovDet when scikit-learn is installed, winsorised numpy
   otherwise) or `--mv iforest` (Isolation Forest, needs `pip install
   ".[ml]"`) on the standardised residual vector, fitted only on earlier days
   and refit weekly. **Off by default**: in the ablation below it did not
   improve detection and raised false alarms.
5. **Society-level check.** The common mode is compared with its own level over
   the previous 3 weeks. A move of at least 5 robust sigmas *and* at least 2%
   (fat), 1% (SNF) or 1.5% (CLR) raises a society notice ("most farmers moved
   together; check the analyser against a reference sample, feed, weather").
   Flagged days are not learned from and do not enter the reference, so a
   persistent shift stays flagged (for up to 14 days, after which it is treated
   as the new normal). Individual alerts on those days are measured after
   removing the shared movement.
6. **Cold start.** Farmers with few readings are compared with a shrunk blend
   of their own history and the society's prior for their milk type
   (empirical-Bayes weights). They are scored from their third reading, the
   score is multiplied by 0.8, the reason text says "limited history", and the
   action is always "re-test".

## Alert policy

Per society per day: farmer-days with score >= 1, ranked, capped (default 5).
Each alert carries reason codes and plain text, e.g.

> fat and SNF both low (9% and 9% below this farmer's usual for this season); volume up 11% - consistent with added water.

Actions are **re-test** or **send lab sample** (score >= 1.5, or already
suspicious (pattern z above 2) on 3+ of the last 7 days). A caveat is attached where relevant: SNF is normally
computed by the analyser from fat and CLR, so low SNF and low CLR are not
independent confirmations.

## Evaluation

`farmer-screening-eval --out-dir eval/ --seeds 3 --farmers 200 --mv-ablation`
writes `per_cell_metrics.csv`, `report.md`, `evaluation.png` (and society and
ablation CSVs). Each fraud type x level cell is a separate synthetic society with
only that cell's episodes, 3 seeds x 25 episodes, 200 farmers, 244 days (1 Aug -
31 Mar); the first 45 days contain no fraud. Engine parameters were tuned on
other seeds, then frozen; there is no committed tuning script, so the tuning runs themselves are not
reproducible from this repository (the evaluation seeds are).

**What this comparison does and does not show.** The only comparator is a fixed-threshold rule (plain and
false-alarm-matched). The results therefore show that the engine beats static limits on this synthetic data at
equal false-alarm burden. They do not show that each component (seasonal adjustment, common mode, CUSUM, cold
start, society check) is individually necessary: apart from the optional multivariate score below there is no
component-wise ablation, and no stronger per-farmer comparator (for example a rolling z-score) is evaluated.

Baselines: the same cap, fixed FSSAI-style minimum fat/SNF per milk type
(cow 3.2/8.3, buffalo 6.0/9.0, mixed 4.5/8.5 - illustrative figures from a
secondary source; verify before relying on them). "Matched" relaxes the minima
by 6.2% so its clean false-alarm rate equals screening's (about 0.4% of clean
farmer-days). "Chance" is how often the uncapped fixed rule also alerts the same
farmer in an equally long clean window: it alerts chronically low farmers
anyway.

| type | level | screening detection | screening precision | screening median TTD (d) | fixed thresholds, uncapped: detection (chance) | fixed thresholds, matched false-alarm: detection | matched precision |
|---|---|---|---|---|---|---|---|
| water | 3-6% | 72% | 22% | 3.0 | 76% (28%) | 12% | 3% |
| water | 6-10% | 99% | 51% | 0.0 | 93% (28%) | 47% | 22% |
| water | 10-15% | 100% | 57% | 0.0 | 100% (28%) | 92% | 42% |
| water | 15-20% | 100% | 58% | 0.0 | 100% (28%) | 100% | 47% |
| water_solids | 3-6% | 7% | 2% | 5.0 | 45% (28%) | 3% | 1% |
| water_solids | 6-10% | 21% | 6% | 4.0 | 48% (28%) | 3% | 2% |
| water_solids | 10-15% | 80% | 21% | 3.0 | 57% (28%) | 13% | 5% |
| water_solids | 15-20% | 96% | 39% | 1.0 | 65% (28%) | 28% | 12% |
| skim | 10-20% | 89% | 33% | 1.0 | 40% (28%) | 20% | 8% |
| skim | 20-30% | 100% | 55% | 0.0 | 80% (28%) | 60% | 27% |
| skim | 30-40% | 100% | 57% | 0.0 | 92% (28%) | 92% | 43% |

Clean society: screening raised 0.69 alerts per society per day (0.40% of
farmer-days); the uncapped fixed rule 9.8 per day (5.7%), because honest farmers
sit close to the minima.

Mixed scenario (40 episodes per society plus an analyser offset and a
weather/feed shift): screening detected 78% of episodes with 1.5 alerts per
society per day and 52% precision; the fixed rule at matched false alarms 48%
(precision 38%). On the 11,254 farmer-days inside the two society events, the
fixed rule alerted 2,703 times uncapped, screening 56 times. The society check
flagged 3/3 analyser offsets (every event day) and 2/3 weather/feed shifts
(67% of event days), with about 9 false society flags in 208 event-free days
per seed.

Multivariate ablation (mixed scenario): none 78% detection / 0.42% false alarms;
Mahalanobis 78% / 0.65%; Isolation Forest 78% / 0.62%.

## Limitations

- **Everything above is synthetic.** The generator encodes the authors'
  assumptions (stable farmer signatures, AR(1) weather, Wood-type lactation,
  heavy-tailed noise, fraud as multiplicative changes). Real herds, breeds,
  mixing, feed changes and analyser faults will behave differently, probably
  with more false alarms. Validate on real, lab-confirmed data before relying on
  any number here.
- Precision is set by the generator's fraud prevalence (about 0.5% of
  farmer-days per cell) and would change with real prevalence.
- Water plus added solids at 3-10% is **largely undetectable** here (7-25%):
  only fat falls, by less than its normal day-to-day scatter.
- Skimming and water-plus-solids look alike in routine data; reason text does
  not claim to separate them.
- A cheater present from the start of a farmer's history is learned as normal.
  Cooperating farmers, or fraud spread across most of a society, are absorbed by
  the common mode.
- Alerts are rate-limited by the cap; on a bad day, lower-ranked real cases wait.
- SNF is analyser-derived from fat and CLR in most AMCUs; CLR and SNF are not
  independent evidence. The engine scores fat and SNF; CLR and volume appear in
  the reasons.
- Mild society shifts (about 3% in fat) are flagged inconsistently; they are
  still removed from individual scores.
- Only one analyser per society is modelled; analyser-specific drift within a
  society is not separated.
- No lab outcomes are ingested; thresholds are not regulatory limits.
