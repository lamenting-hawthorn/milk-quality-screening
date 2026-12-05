# 05 Protocol M5: prospective farmer-level pilot

Status: draft protocol for review. Items tagged `[CONFIRM: ROLE]` need a local expert.

## 1. Question, design and pass marks

Question: when a farmer-level screening alert is followed by a rapid test and,
if positive, a lab test, do alerts confirm more often than chance, at a
workload a society secretary can carry, without raising payment disputes?

Design: 10 to 20 societies, about 2,000 to 4,000 farmers, 4 to 6 months
spanning a season change. Every alert gets a rapid test. Rapid-positive samples
go to an accredited lab. A random 2% of unflagged deliveries also go to the lab.
No farmer is penalised.

| Pass mark | Definition used here |
|---|---|
| Lift | Lab-confirmed rate among alerts is 3 times or more the rate among random unflagged deliveries |
| Workload | 5 alerts or fewer per society per day |
| Disputes | No rise in payment disputes |

Precise definitions are in section 8. They are proposals and must be
pre-registered before the pilot starts `[CONFIRM: STATS, QA]`.

**Prerequisites. Do not start M5 until all are true.**
1. A farmer-level detector exists. Engine v0.1.0 works at society level on
   monthly workbooks (see `/home/claude/wt/AUDIT.md`); a farmer-level detector
   with controlled false-alarm rates is new work.
2. That detector passed M1 on real union data, with an expected alert load
   under 5 per society per day.
3. M3 has chosen rapid kits that pass for the panel used here.
4. M4 has produced a way to separate analyser drift from adulteration alerts.
5. Data sharing agreement signed, farmer notice delivered (files 02 and 03).
6. The version of the detector, thresholds and review process is frozen
   (commit hash in the run log).

## 2. Society selection

Eligibility (all must hold):

| Criterion | Rule |
|---|---|
| AMCU | Working, per-farmer export available, serial number known |
| History | At least 12 months of per-farmer data (more is better; the engine needs at least 3 prior months and at least 2 in the same season) |
| Size | At least 80 active farmers `[CONFIRM: STATS]` |
| Staffing | Secretary willing, trained, expected to stay for the pilot |
| Access | Union QA staff can visit weekly. Lab can be reached within 24 hours at 2 to 6 degrees C |
| Stability | No planned change of AMCU, rate card or management during the pilot. No ongoing inquiry or dispute |
| Consent | Society committee has agreed; farmer notice delivered |

Selection procedure:
1. The union lists all eligible societies (no names of farmers needed).
2. Sort into strata by milk class (cow, buffalo, mixed), size (terciles) and
   chilling-centre route. `[CONFIRM: VET]`
3. The statistician draws societies at random within strata, with a recorded
   seed, until 10 to 20 are chosen. The union may remove a society for a stated
   reason; replace it by the next one drawn. Write all removals in the run log.
4. **Do not choose societies because adulteration is suspected there.** That
   would make alerts look better than they are.
5. Choose 3 to 5 extra **comparison societies**, similar in class and size,
   with data only (no alerts, no extra sampling). They give a baseline for payment disputes.
6. Aim for a pilot with at least three milk classes represented, so results
   can be reported by class (the engine's sensitivity differs by class).

## 3. Phases

| Phase | Length | What happens |
|---|---|---|
| 0 Setup | 4 to 6 weeks | Agreement, notice, training, kits, lab, forms, AMCU export test, dispute baseline collected |
| 1 Shadow | 4 weeks | Data flows daily. Detector runs. **Alerts are counted but not acted on.** Random sampling runs, so we learn the background rate of confirmed findings. Secretaries practise the forms |
| 2 Active | 16 to 20 weeks | Alerts acted on per SOP. Random sampling continues. Must include a season change (see below) |
| 3 Close | 2 to 4 weeks | Lab results complete, data locked, analysis, report to union |

Season change: the engine treats April to September as summer. A pilot that
runs, for example, from February to July or from August to January spans a
boundary. Confirm the local seasons with the union's veterinarian and QA
`[CONFIRM: VET]`.

Baseline of the detector: from the historical per-farmer exports (D3). The
shadow phase checks that live data match the historical layout and give the expected alert load.

Baseline of disputes: collect, for each pilot and comparison society, the count
and type of payment or quality disputes for the 12 months before Phase 1 (if
the union recorded them) and for Phase 1.

## 4. Alert handling SOP for the society secretary

Keep this on one page, in Hindi or Gujarati, with pictures. This is the English
master `[CONFIRM: native-speaker translation before use]`.

Key rule: **an alert is a reason to look again, not a finding.** Never say or
imply that a farmer has done something wrong.

Flow:

1. **Receive.** Each morning the union QA contact decodes the day's alerts (the
   project sends only coded farmer keys; only the union can decode) and gives
   the secretary a list: alert ID, member, shift, reason class (for example
   "composition looks different from usual"). The list has at most as many alerts as the detector produced. If more than 5, handle the first 5 by the
   list order and mark the others "not handled, load". Tell the QA contact the same day.
2. **Plan.** The follow-up is done at the member's **next delivery** (Mode B,
   default). If the detector can score deliveries at the collection point
   within minutes, Mode A (same delivery) may be used by agreement; do not mix
   modes within a society.
3. **Say** at the delivery, in a friendly way: "We are checking some samples
   today as part of the quality study. It is routine." Do not name the alert.
4. **Test.** Take a fresh sample as usual. Run (a) a repeat AMCU reading and
   (b) the rapid-kit panel chosen after M3 `[CONFIRM: QA, LAB]`. Follow each
   kit's timing. Photograph each kit with the sample code.
5. **Record** in the alert follow-up log (`templates/alert_followup_log.csv`):
   alert ID, time, kit results, photo file name, secretary ID, any note. Record
   even "no test done" with a reason.
6. **Rapid positive:** take two sealed aliquots (one for the lab, one retained)
   using the pre-printed lab labels and tamper-evident seals. Fill the custody form. Keep at 2 to 6 degrees C. Hand to the collector by the agreed time.
7. **Rapid negative:** record and finish. A random 10% of rapid-negative
   alerts are also sent to the lab (section 6). The QA contact tells the secretary which, using the same sealed-list method.
8. **Milk acceptance and payment: unchanged.** The delivery is accepted and paid
   at the normal rate whatever the rapid result. No penalty, hold, deduction, warning letter or announcement during the pilot.
9. **Farmer is told only privately,** in plain words: "One test needs a lab
   check. Your milk is accepted and paid. We will tell you the result in a few days."
10. **Lab result** goes to the union QA lead. The QA lead, not the secretary,
    talks to the farmer, with a neutral, advisory message (for example, on
    cleaning, storage, feed, or analyser checks).
11. **Questions or anger from a farmer:** do not argue. Offer a free repeat
    test, write down the complaint in the dispute log the same day, and call the QA contact.
12. **Hazard exception.** If the secretary sees or smells something dangerous
    (for example formalin smell, soapy foam, dead or dirty milk), follow the
    union's normal food-safety rules at once and call the QA lead. See section 11.

Ensure: the secretary never sees the key or lab code mapping; the secretary
gets a list of member numbers only for that day.

## 5. Random sampling procedure (the 2%)

Goal: a sample of deliveries that is truly random, cannot be influenced by the
secretary or the farmer, and can be checked afterwards.

**Unit:** one farmer delivery in one shift, identified by `society, date, shift, delivery_seq`
(the AMCU's own transaction number for that shift).

**Rate:** `p_random` = 2% per delivery, as specified, subject to the cost check in section 5.3.

### 5.1 How the draw works

1. Before the pilot, an **independent auditor** (not the union's QA, not the
   engine developers; for example a statistician or a trusted outside lab) generates a 32-byte random `master_seed`
   and keeps it sealed. The auditor publishes `SHA-256(master_seed)` to the
   union and the project team and records it in the run log. This is the
   **commitment**: nobody can change the seed later without the hash changing.
2. For each society and each date, the auditor derives a day key:
   `day_key = HMAC-SHA-256(master_seed, "date|society")`.
3. For each shift and each position `seq` from 1 to `N_max` (set to 1.5 times
   the largest shift in the baseline), the auditor computes
   `u = first 8 bytes of HMAC-SHA-256(day_key, "shift|seq")`, as an integer
   divided by 2^64. Position `seq` is **selected** if `u < p_random`.
   Positions above the actual number of deliveries are ignored.
4. The list of selected positions for tomorrow is sent to the secretary
   as a sealed envelope or a code-protected message from the auditor. It holds
   only the numbers of the deliveries to sample (for example, "morning: 7, 38, 61"). No farmer names.
5. When the AMCU transaction number reaches a selected position, the secretary
   takes the sample **from the farmer's can at the same time as the normal AMCU
   sample and before the AMCU result is shown**, so the choice cannot depend on the reading.
6. The sample gets a pre-printed random lab code (not the society or arm). The
   secretary writes the code, the `delivery_seq` and the time on the custody form.
7. Weekly, after the week is complete, the auditor releases that week's
   `day_key` values to the union QA lead and the statistician. They recompute the selected positions. At the end of the pilot the auditor releases `master_seed`.

Properties:
- Each delivery has the same chance, independent of everything else.
- Selection is made before delivery, by someone who has no stake in the result.
- Number selected varies by chance around 2%; that is expected.
- The draw is independent of alert status. After the pilot, the **random arm**
  used in the lift calculation is the set of selected deliveries that were
  **not** alerted. Because the draw ignored alert status, this is itself a
  random sample of unflagged deliveries.

### 5.2 Audit checks (weekly)
1. Each selected position has either a sample (with custody form and lab code) or a recorded reason. Target at least 95% sampled.
2. No sample exists for a position that was not selected (extra "convenient" samples are listed as `arm = other` and excluded from the lift).
3. The `delivery_seq` in the custody form matches the AMCU transaction log for that delivery (union IT exports the log for audited days).
4. The timing of sampling matches the AMCU transaction time.
5. Spot visit: the auditor or QA lead observes a shift unannounced at least once per society per month.
6. Missing draws are never replaced. If a selected delivery was not sampled, it counts as missing and is reported.

### 5.3 Cost check: the 2% as written is likely unaffordable
Two percent of every unflagged delivery is a lot of lab tests. Rough size, for
planning only (assumes 1.6 deliveries per farmer per day):

| Farmers | Days | Deliveries | 2% of them |
|---|---|---|---|
| 2,000 | 120 | about 384,000 | about 7,700 |
| 4,000 | 180 | about 1,150,000 | about 23,000 |

A power check suggests that about 800 to 2,600 random lab samples are enough
to compare alert and random confirmation rates (for example, 1% vs 3%, and
0.3% vs 0.9%, with 80% power and 5% two-sided error) `[CONFIRM: STATS]`.
Decide **before the pilot** which option applies:

| Option | What | Effect |
|---|---|---|
| A (recommended) | Draw at 2% as above, but send only a randomly chosen subset to the lab, up to a weekly quota. The second-stage draw uses the same commitment method. Record the sampling fraction; weight in analysis | Random and auditable; keeps cost down |
| B | Lower `p_random` to the level that gives the needed number (for example 0.1 to 0.3%) | Same, simpler, fewer samples handled |
| C | Keep 2% for rapid kit testing only, and send to the lab only the rapid-positives plus a fixed quota of rapid-negatives | Cheaper lab, but adds rapid-test error to the comparison |
| D | Literal 2% to the lab | Probably unaffordable |

## 6. Lab chain of custody and verification

- **Pre-printed labels** with a unique random lab code, and pre-numbered
  tamper-evident seals, are issued by the project lead. The mapping from code to
  `society, date, shift, delivery_seq, arm` is kept by the study lead. The lab
  never sees it. The lab does not know whether a sample is an alert follow-up or a random sample.
- Custody form for each sample: lab code, seal number, who took it, time,
  temperature at sampling, who received it, time, temperature, condition of the
  seal. Each hand-over is signed. A scan or photo goes to the study lead.
- Transport at 2 to 6 degrees C with a data logger. Maximum time from sampling
  to lab receipt: 24 hours `[CONFIRM: LAB]`. No preservative unless the lab confirms it does not interfere.
- The lab tests the panel and reports results by code only, using the same
  method and positive thresholds as in M3 (`lab_log.csv`).
- Broken seal, missing form or temperature breach: record and flag; keep the result but exclude from primary analysis if the lab or statistician judges it unsafe.
- **Verification of rapid negatives.** Only rapid-positive alerts go to the lab,
  so the confirmation rate among alerts would be underestimated if some
  rapid-negative alerts were really positive. Send a random 10% of
  rapid-negative alerts to the lab too, chosen by the same sealed-list method,
  and weight the results `[CONFIRM: STATS]`. Report both the rapid-positive
  rate and the weighted confirmation rate.
- **Outcome categories** for each lab-tested sample (from `docs/field-pilot.md`):
  `confirmed`, `instrument_or_process_issue`, `normal_variation`, `inconclusive`.
  Definitions are set with the lab before start `[CONFIRM: LAB, QA]`. "Confirmed" means the lab found at
  least one panel analyte above its positive threshold, or a reference measurement that shows added water.

## 7. Dispute handling

Definition: a **payment dispute** is any complaint, written or spoken, by a
member or the society committee about the rate, the quality grade, a deduction
or the payment amount for milk. Log all, whether or not linked to the pilot.

| Step | Who | Time |
|---|---|---|
| Write in the dispute log (date, society, farmer key if known to union, type, link to alert or sample if any) | Secretary | Same day |
| Offer a free repeat AMCU test on the next delivery and, if the member asks, a lab test of the retained aliquot | Secretary | Next delivery |
| Review | Union QA lead | Within 3 days |
| Unresolved after 7 days | Union MD or committee chairperson, with the project lead listening | Within 14 days |
| Any case that links to an alert: flag in the weekly review | Study lead | Weekly |

Rules: no rate, grade or payment change is caused by an alert or rapid test
during the pilot. If a rate was wrongly applied for any other reason, the union corrects it as usual.

## 8. Metrics and pass marks (proposals)

| Metric | Definition | Pass |
|---|---|---|
| M5-1 Lift | `R_alert / R_random`. `R_alert` = weighted fraction of alert follow-ups that are lab-confirmed (using rapid-positive lab results plus the verified 10% of rapid-negatives, with inverse-probability weights). `R_random` = fraction of random-arm samples (selected, unflagged, lab-tested) that are lab-confirmed. 95% CI by bootstrap over societies and weeks | Point estimate 3 or more. Also report lower CI bound. Provisional pass if the lower bound is above 1 `[CONFIRM: STATS]` |
| M5-2 Workload | Alerts produced by the frozen detector per society per day, on all days | Mean 5 or fewer, and no more than 10% of society-days above 5 `[CONFIRM: STATS, QA]` |
| M5-3 Disputes | Payment disputes per 1,000 active farmers per month in pilot societies during Phase 2, vs Phase 0/1 baseline and vs comparison societies. Poisson rate ratio, 95% CI | Upper CI bound of the rate ratio below 1.25 and no society with 2 times or more its baseline for 4 weeks `[CONFIRM: STATS]` |

Secondary metrics (always reported): alerts handled within 1 delivery and
within 3 days; share "not handled, load"; rapid-positive rate; PPV of rapid
vs lab; confirmed rate by milk class, season, society, and alert reason;
share of `instrument_or_process_issue`; time from sampling to lab result;
random-draw compliance; opt-out rate; missing data; secretary time per day;
complaints and incidents; farmer-level repeat-alert patterns. Do not report a single pooled "accuracy".

If M5-1 can only be computed with few confirmed cases (for example under 30 in
either arm), say so and do not conclude. Wide intervals are a result.

## 9. Stopping rules

Fixed in advance. The oversight group (section 10) may pause or stop; the
study lead must act on a pause within 24 hours.

| Trigger | Action |
|---|---|
| Any farmer penalised, threatened or publicly named because of a pilot alert | Stop alert handling in that society. Review. Restart only with the oversight group's approval |
| Complaint of harassment or intimidation | Pause that society and investigate |
| Dispute rate in a pilot society 2 times or more its baseline for 4 weeks, or 3 or more disputes linked to alerts in a month | Pause that society |
| Workload: more than 5 alerts per society per day on average for 2 consecutive weeks | Switch that society back to silent (shadow) mode. Do not change thresholds. Any threshold change is a new version and restarts counting |
| Random-draw compliance below 90% for 2 consecutive weeks in a society | Retrain; if not fixed in 2 weeks, drop the society from the primary analysis and say so |
| Opt-outs above 20% in a society, or evidence of pressure | Pause and review the notice process |
| Breach of data security | Follow the agreement (24-hour notice); pause until fixed |
| Safety hazard found (section 11) | Union food-safety procedure applies at once |
| Futility, planned look at week 8 of Phase 2 and again at week 16: if the 95% CI of the lift has an upper bound under 1.5 with at least 150 verified alert samples and 300 random samples | Stop and report as a failed experiment `[CONFIRM: STATS]` |
| Efficacy | Do **not** stop early for success; run to the planned end |

## 10. Roles and weekly cadence

| Role | Who | Responsibility |
|---|---|---|
| Study lead | Project | Runs the pilot. Owns the log and the weekly meeting |
| Union QA lead | Union | Decodes alerts for secretaries, receives lab results, talks to farmers, handles disputes, can pause a society |
| Society secretary | Society | Follows SOP, takes samples, fills forms |
| Field coordinator | Project or union | Visits each society at least every 2 weeks; spot checks; trains |
| Independent auditor | Outside the project and union QA | Holds `master_seed`; releases lists; weekly audit |
| Lab in-charge | NABL lab | Blind testing; results by code; reports problems |
| Statistician | Independent | Pre-registration, interim looks, final analysis |
| Veterinarian or dairy technologist | Union or outside | Season, milk class, animal health explanations of alerts |
| Oversight group | Union MD or deputy, QA lead, a society chairperson, vet, statistician, project lead | Meets monthly; may pause or stop |

Weekly review (30 minutes, same day each week), with a one-page dashboard:

1. Alerts produced, handled, not handled (by society).
2. Time from alert to test.
3. Rapid results; lab results received; pending.
4. Random-draw compliance; audit findings.
5. Disputes and complaints; opt-outs.
6. Safety or ethics events; data quality problems; AMCU drift flags from M4.
7. Decisions and owners. Written in the run log.

Monthly: oversight group meeting with the union MD. Interim analyses at weeks 8 and 16 follow section 9 only.

## 11. Ethics

1. **No penalties during the pilot.** Alerts, rapid tests and pilot lab
   results are never used for deductions, rate changes, suspension, warnings in
   writing, recovery, public naming or complaints to authorities.
2. **Notice and opt-out** as in file 03. Opt-outs carry no cost.
3. **Food safety is not suspended.** If a lab result or a secretary's
   observation shows a hazard (for example formalin, detergent, hydrogen
   peroxide, or milk unfit for consumption), the union's existing food-safety
   duties apply. Decide with the union and its lawyer **before the pilot** what
   happens in that case: who is told, how the milk lot is handled, and how
   this is explained to the farmer. The default aim is: protect consumers,
   handle the farmer fairly and privately, and do not use a screening alert alone as a basis for action `[CONFIRM: LEGAL, QA]`.
4. **Privacy.** The project holds only coded farmer keys. Only the union can
   decode them. Results about a named farmer are shared only with the union QA lead.
5. **Respect.** Scripts and training avoid blame. Secretaries are told that
   many alerts will be false alarms and that this is expected and normal.
6. **Independent review.** Seek review by an institutional ethics committee or
   a union-appointed independent group before the pilot `[CONFIRM: LEGAL]`.
7. **Grievances.** A phone number for farmers on the notice board, answered by
   the union, not the project.
8. **Honest reporting.** Publish the result whatever it is, including a fail.

## 12. Data recording

| File | Written by | Notes |
|---|---|---|
| `alert_followup_log.csv` | Secretary, entered by field coordinator | One row per alert |
| `rapid_test_results.csv` | Secretary | One row per kit read |
| `lab_log.csv` | Lab | One row per sample per analyte |
| Random-draw ledger | Auditor | Selected positions per society, date, shift; sampled or not; reason |
| Custody forms | Secretary and lab | Scans |
| Dispute log | Secretary and union QA | Date, society, type, link |
| Run log | Study lead | `templates/experiment_run_log.md` |

Add the fields `arm` (`alert`, `random`, `alert_rapid_neg_verify`, `other`),
`sampling_fraction` and `weight` to the analysis dataset the study lead builds by joining these files.

## 13. Budget lines (cost drivers; no prices quoted)

| Line | Driver |
|---|---|
| Lab tests | Fee per determination x panel size x (rapid-positive alerts + 10% of rapid-negative alerts + random-arm quota) |
| Rapid kits | Kit price x panel x (alerts + random samples + controls) |
| Cold chain and transport | Pick-ups per week x societies x months; boxes, ice, loggers |
| Labels, seals, forms | Per sample |
| Secretary incentive or time compensation | Minutes per day x days x societies `[CONFIRM: QA]` |
| Union QA time | Hours per week |
| Field coordinator | Visits x travel |
| Independent auditor and statistician | Days |
| Training and translation | Native-speaker translation, printing, sessions |
| Ethics review, legal | `[CONFIRM: LEGAL]` |
| Contingency | 10 to 15% |
