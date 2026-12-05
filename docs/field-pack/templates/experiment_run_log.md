# Experiment run log

Copy this file for each run: `run-log-<experiment>-<YYYYMMDD>.md`. Fill in the
header and sections 1 to 3 **before** looking at results. Do not edit
sections 1 to 3 afterwards; add dated amendments at the bottom instead.

| Field | Entry |
|---|---|
| Experiment ID | M1 / M2 / M3 / M4 / M5 |
| Run ID | |
| Run date(s) | |
| Run by | |
| Reviewed by (independent) | |
| Union and sites | |
| Pre-registration date and where stored | |

## 1. Version frozen

| Item | Value |
|---|---|
| Repository and commit hash | |
| Engine / methodology version | |
| Thresholds and rule set (list or hash of config) | |
| Workbook layout(s) and schema fingerprint(s) | |
| Analysis scripts: commit hash | |
| Kit brands, models, lots, expiry (M3, M5) | |
| Lab, accreditation number, methods and positive thresholds (M3, M5) | |
| Anything changed since pre-registration (must be "none", or listed with reason) | |

## 2. Sites and sample

| Item | Value |
|---|---|
| Sites (codes, not names, if the data are confidential) | |
| Milk classes covered (cow / buffalo / mixed) | |
| Period of data or fieldwork | |
| Seasons covered | |
| Number of societies / farmers / instruments / consignments / samples | |
| Sampling method and seed; commitment hash (M5) | |
| Inclusion and exclusion rules | |
| Counts excluded and why | |
| Data tier and agreement reference | |

## 3. Ground truth and pre-registered pass marks

| Item | Value |
|---|---|
| Ground truth source (lab result, design truth, injection, calibration record) | |
| Definition of positive / confirmed / detected | |
| Blinding in place (who was blind to what) | |
| Pass marks (exact text) | |
| Statistical methods and interval type | |
| Expert confirmations obtained (who, date) for every `CONFIRM:` item used | |

## 4. Results (with intervals)

State every number as `k / n (percent), 95% CI low to high`. Put full tables in an appendix file and link it.

| Metric | Stratum | k / n | Estimate | 95% CI | Pass mark | Met? |
|---|---|---|---|---|---|---|
| | | | | | | |
| | | | | | | |

Stratified results required: milk class, society or site, season, instrument,
and (M3) adulterant x level. Say where numbers were too small to interpret.

## 5. Failures, deviations and anomalies

| Date | What happened | Effect on the data | How handled | Included in analysis? |
|---|---|---|---|---|
| | | | | |

Include: blinding breaks, cold-chain breaches, parser rejections, missing
data, protocol deviations, safety incidents, complaints, disputes, stopping-rule triggers.

## 6. Biases and limits specific to this run

List what could make the result look better or worse than the truth (for
example: selection into lab testing, pooling, reference error, injection realism).

## 7. Decision

| Question | Answer |
|---|---|
| Overall result | Pass / Pass, indicative / Fail / Inconclusive |
| What we conclude (2 to 4 sentences, no more than the data support) | |
| What we do **not** conclude | |
| Decision (proceed / fix and re-run / stop) | |
| Changes needed before next experiment | |
| Version to freeze for next experiment | |
| Decision made by, date | |
| Shared with union on (date) and feedback | |
| Published at | |

## 8. Amendments

| Date | Change | Reason | Approved by |
|---|---|---|---|
| | | | |
