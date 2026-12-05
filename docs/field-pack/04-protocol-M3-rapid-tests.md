# 04 Protocol M3: rapid test kits vs an NABL-accredited lab

Status: draft protocol for review. Not yet pre-registered. Items tagged
`[CONFIRM: ROLE]` need a local expert. Concentrations are **proposals based on
commonly reported adulteration practice**; the lab must confirm every one
(solubility, kit detection range, lab method range, natural background) before use.

## 1. Question and decision

Question: how well do the rapid test kits that a society or chilling centre
would use agree with an NABL-accredited lab, for six adulterants at known levels?

Decision this feeds: which kits are good enough to be the "first re-test" in
the M5 alert workflow, and at what level of adulteration each kit is reliable.

Pass mark (given): **agreement of 85% or more** between kit result and lab
result. This protocol makes that precise in section 9.

Scope limits:
- Single adulterants only in the main study. Mixtures are a later phase.
- Raw milk matrices only (cow, buffalo, mixed). Not heat-treated or powder.
- A kit result is a screen. A positive never proves intent or fraud.

## 2. Roles

| Role | Does | Must not |
|---|---|---|
| Study lead | Runs the study; owns the log | Prepare, read or analyse samples (keep separate from blind roles) |
| Randomiser (statistician) | Makes the coded randomisation list and sealed key | Know sample results |
| Preparer (1 to 2 people, trained) | Collects base milk, spikes, aliquots, labels with codes | Read kits; talk to readers or the lab about spike status |
| Kit reader (2 readers, trained) | Reads kits blind; records result and photo | See the key or the spiking records |
| Photo adjudicator | Reads photos blind when readers disagree | See the key |
| NABL lab | Tests coded samples with the full panel | Know spike status or levels |
| Safety officer | Approves SDS, PPE, waste route | |
| QA witness (union) | Audits sample collection and unblinding | |

## 3. Sample size and design

Target: **500 split samples** (minimum 300, with weaker conclusions).

| Item | 500-sample design | 300-sample minimum |
|---|---|---|
| Unspiked (vehicle control) | 332 | 200 |
| Spiked (one adulterant per sample) | 168 (one third) | 100 |
| Per adulterant (6) | 28 = 12 Low + 16 Typical | about 17 = 7 Low + 10 Typical |
| Blind duplicate pairs (extra aliquots, not extra samples) | 25 samples | 15 |
| Base milk lots | at least 20 | at least 12 |
| Matrix classes | cow, buffalo, mixed, each at least 25% of samples | same |

Why this is tight. The size of a confidence interval depends on the number of
spiked samples in each cell, which is small. Wilson 95% intervals for a
sensitivity measured on n spiked samples:

| Spiked n in the cell | Observed | 95% CI |
|---|---|---|
| 14 | 14/14 (100%) | 78.5% to 100% |
| 14 | 13/14 (92.9%) | 68.5% to 98.7% |
| 14 | 12/14 (85.7%) | 60.1% to 96.0% |
| 28 | 28/28 | 87.9% to 100% |
| 28 | 24/28 (85.7%) | 68.5% to 94.3% |
| 60 | 60/60 | 94.0% to 100% |

To show a lower bound of 85% or more even with zero misses, a cell needs at
least 22 spiked samples. A design with 12 cells (6 adulterants x 2 levels)
and 22 per cell needs 264 spiked, about 790 samples in total. We cannot afford
that in year 1, so level-specific results are labelled **indicative** unless n
is large enough, and the primary test is by adulterant (levels pooled, plus the
Typical level on its own). Statistician to confirm `[CONFIRM: STATS]`.

Spiked samples are one third of the set, as specified. This is a much higher
prevalence than in real collection (where it is likely a few percent). So
**overall agreement here is not the accuracy expected in the field**. Always
report sensitivity and specificity separately, and compute predictive values
for stated field prevalences (section 10).

Base lots are the real unit of independence. Many samples from one lot are
correlated. Sample at least 20 lots and analyse with lot as a cluster (section 10).

## 4. Base milk and sample preparation

### 4.1 Base milk
1. Source: fresh raw milk from at least 20 lots across at least 3 societies or
   BMCs. Stratify by class (cow, buffalo, mixed) `[CONFIRM: VET]`.
2. Take milk at the BMC or DCS after normal mixing. Record time, temperature,
   fat, SNF, CLR, and the lot code.
3. Cool to 2 to 4 degrees C within 2 hours. Carry in an insulated box with ice
   packs and a temperature logger. Reach the preparation lab within 4 hours.
4. **Background screen**: before spiking, the lab tests each lot for the six
   adulterants and for natural urea, to know the baseline. A lot with a
   positive background result for any panel analyte is excluded or noted as such.
   (Natural urea in milk is not zero. The lab must give its own range
   `[CONFIRM: LAB]`.)
5. Reject lots that are sour (titratable acidity above the lab's limit),
   clotted, or colostrum `[CONFIRM: LAB]`.

### 4.2 Unit and split
- One **unit** = about 600 mL of base milk prepared as one batch (spiked or vehicle control).
- After spiking and mixing it is split into aliquots:

| Aliquot | Volume | Goes to |
|---|---|---|
| A (kit) | about 100 mL | Kit readers (all kits tested on this aliquot) |
| B (lab) | about 250 mL | NABL lab, full panel `[CONFIRM: LAB: volume per panel]` |
| C (reserve) | about 150 mL | Frozen or chilled reserve, for re-test and disputes |
| D (QC) | about 100 mL, for 10% of spiked units only | Lab check that the intended level was achieved |

- Containers: new, clean, food-grade or lab-grade, single use. Same container
  type for every aliquot. Label with code only.
- Prepare each unit within one working session. Keep units at 2 to 4 degrees C
  until spiking, then at 2 to 8 degrees C.

### 4.3 Vehicle control
Every unspiked unit receives a **vehicle control**: the same volume of the same
diluent (for example potable water, or the same solvent) that spiked units
receive, handled the same way, so spiked and unspiked units look alike in
every way except the adulterant.

## 5. Spiking recipes

Final concentrations are in grams (or mL) of the substance per 100 mL of
final milk. Prepare spikes as strong stocks or as weighed solids dissolved
directly in the milk unit, so the added volume stays at or below 1% of the
unit (except the water spike, which is the point of that test). All substances
analytical or laboratory grade unless a common commercial product is named.
**Every figure below must be confirmed by the lab and the QA lead** `[CONFIRM: LAB, QA]`.

| Adulterant | What to add | Low level (final) | Typical level (final) | How to add | Common reason (practice) | Notes to confirm |
|---|---|---|---|---|---|---|
| Added water | Potable tap or RO water, same source throughout | 5% v/v | 10% v/v (optional Gross: 20%) | Measure by volume, mix by gentle inversion 10 times | Increase volume | Check freezing-point depression before and after. Typical natural range is lab-specific `[CONFIRM: LAB]`. Kit read-outs may rely on lactometer or conductivity |
| Urea | Urea, analytical grade | 0.1 g/100 mL | 0.5 g/100 mL | Weigh solid or add a 20 g/100 mL stock. Mix 5 minutes | Raise apparent SNF or protein (non-protein nitrogen) | Natural level is a few tens of mg per 100 mL. Low level must be above kit and lab detection limit and clearly above natural level `[CONFIRM: LAB]` |
| Detergent | Common Indian laundry detergent powder, named brand and lot recorded. Optional second product: liquid dish-wash | 0.05 g/100 mL | 0.2 g/100 mL | Dissolve in 10 mL water first, add to the unit, mix gently (avoid foam) | Emulsify oil and water to mimic body | Use the product actually seen in the region `[CONFIRM: QA]`. Anionic surfactant method must suit the product `[CONFIRM: LAB]` |
| Starch | Soluble or maize starch (named) | 0.1 g/100 mL | 0.5 g/100 mL | Make a 5 g/100 mL paste in boiling water, cool to 30 degrees C, add by weight | Add body | Cooked starch reacts with iodine. Raw starch may not. Say which was used |
| Sugar (sucrose) | Commercial table sugar | 0.5 g/100 mL | 2.0 g/100 mL | Dissolve solid in the unit with gentle stirring | Raise SNF and CLR | Kits often detect sucrose via a colour reaction. Check if invert sugar needs a second panel `[CONFIRM: LAB]` |
| Neutraliser | Sodium bicarbonate. Optional second agent: sodium carbonate | 0.05 g/100 mL | 0.2 g/100 mL | Dissolve in 5 mL water, add, mix | Mask developing sourness | Realism needs milk with some acidity; fresh milk is not. Decide whether to include some mildly acidified lots `[CONFIRM: VET, LAB]`. Do not use sodium hydroxide |

Preparer's recipe sheet per unit: unit code, base lot, volume of base milk
(measured), adulterant, mass or volume added, balance ID and calibration date,
time, preparer ID. This sheet stays with the preparer and is **never** shown to readers or the lab.

QC of the recipe: for 10% of spiked units (aliquot D) the lab measures the
actual concentration. If the measured value is outside plus or minus 20% of
target (limit to be set by the lab `[CONFIRM: LAB]`), re-make that recipe.

Optional extras (not in the 6-adulterant main study): hydrogen peroxide and
formalin as preservatives. They are **hazardous**. Only the lab may spike them,
only in a fume hood, only at the levels the lab and safety officer approve,
and only if the kit panel includes them. See section 12.

## 6. Randomisation and blinding

1. The randomiser lists all unit slots (500) with stratification by lot and
   class, and assigns each slot: unspiked, or one adulterant at Low or Typical.
   Use block randomisation within each lot so that every lot has a mix.
   Seed and code recorded; the sealed key goes to the study lead.
2. Each unit gets a code `S-0001` to `S-0500` in random order, unrelated to
   the spiking order. The preparer gets a prep list by slot number, **not**
   the codes of other roles. Labels are printed by the preparer with code only.
3. Readers see only the code. The lab sees only the code and the aliquot type.
4. The lab runs the **full six-analyte panel on every sample**, so the panel
   itself does not hint at what was spiked.
5. Duplicate pairs: the preparer makes a second aliquot A from 25 randomly
   chosen units with a new code. Readers do not know it is a duplicate. Used for repeatability.
6. The key is opened only after all kit and lab data are locked (section 8). Record the unblinding date and who attended.
7. If a reader or the lab learns the spike status, record it as a blinding
   break. Analyse with and without those samples.

## 7. Kit reading

Kits: the kits to be tested are chosen **before** the study and listed in the
run log (brand, model, lot, expiry, price, analyte, detection principle).
One kit per analyte per brand; if several brands are tested, each is read on the same aliquot A. `[CONFIRM: QA]`

Procedure per kit (follow the maker's instructions exactly, written into a checklist for each kit):

1. Bring aliquot A to the temperature required by the kit (state it).
2. Reader 1 and Reader 2 each run the kit independently, in separate places or at different times, without discussing.
3. Use the same milk volume, reagent volume and timing as in the kit leaflet. Use a timer.
4. Read **within the time window** in the leaflet. Record the read time.
5. Record the result as: negative, positive, invalid (control failed), or
   indeterminate (reader cannot decide). If the kit has a colour scale, record the grade as well.
6. **Photograph** every kit result: same phone model, fixed distance (tripod,
   about 20 cm), white background, daylight-balanced lamp or lightbox, no flash, the kit, the sample code label, and a printed colour reference card in the same frame. File name: `S-0001_kitX_R1.jpg`. Keep original files; EXIF time on.
7. Record kit lot, expiry, storage temperature, and room temperature.
8. Include a **kit positive and negative control** at the start of each day and each new kit lot (using the maker's control, or a prepared control not in the study set).
9. Readers sign the daily sheet. Corrections are made by a new row, never by overwriting.
10. If Reader 1 and 2 disagree: a third reader reads the photo blind. The
    primary analysis uses Reader 1's result. Sensitivity analysis uses the adjudicated result. Report Cohen's kappa between readers.

Indeterminate and invalid results are counted as **not matching** the lab in the
primary analysis (conservative), and are reported separately.

## 8. Lab methods, transport and chain of custody

Reference methods: NABL-accredited lab's own validated methods, for example the
methods in the FSSAI Manual of Methods of Analysis of Foods (Milk and Milk
Products) and the relevant Indian Standards. The lab states, for each analyte,
the method, the unit, the limit of detection (LOD), the limit of quantification
(LOQ) and the **positive threshold** used to call a sample positive `[CONFIRM: LAB]`.

| Analyte | Candidate reference approach (lab to confirm) |
|---|---|
| Added water | Freezing-point depression (cryoscope). Cross-check with fat/SNF |
| Urea | Colorimetric (for example DMAB) or enzymatic method with milk-specific calibration |
| Detergent | Anionic surfactant colorimetric method (methylene-blue type) |
| Starch | Iodine test, qualitative; quantitative if the lab has one |
| Sugar | Colorimetric (resorcinol or similar) with chromatographic confirmation where available |
| Neutraliser | Alkalinity of ash or pH plus rosolic-acid test, quantitative where possible |

Chain of custody:
- Hand-over form per box: codes, count, pack time, temperature at packing,
  carrier name, receipt time, temperature at receipt, receiver name, condition. Signed at each step.
- Transport at 2 to 6 degrees C with a data logger. Maximum time from spiking to lab receipt: 6 hours `[CONFIRM: LAB]`. Lab begins analysis the same day. Maximum hold before analysis: 24 hours at 2 to 6 degrees C `[CONFIRM: LAB]`.
- No preservative is added unless the lab confirms it does not interfere with
  the kit and reference methods `[CONFIRM: LAB]`.
- The lab reports results by code, in a table, with units and uncertainty if available.
- If the lab re-tests a sample, both results are recorded and the reason given.
- Cold chain failures (temperature outside range, delay beyond limit): record
  in the log. Keep the sample in the dataset, flagged. Do not delete.

Timing: kit readings are done within 2 hours of spiking, before samples travel.
Lab tests happen after. Because composition can change with time, record both times.

## 9. Pass criteria

Reference standard: the lab's final adjudicated result against its stated
positive threshold. Samples where the lab result disagrees with the design
(spiked but lab-negative, or unspiked but lab-positive) are re-tested by the lab
on aliquot C and listed. The primary analysis follows the lab's final result; a
sensitivity analysis uses design truth.

Define for each kit (one analyte):

| Term | Meaning |
|---|---|
| TP | Kit positive, lab positive |
| FN | Kit negative, lab positive |
| FP | Kit positive, lab negative |
| TN | Kit negative, lab negative |
| Agreement | (TP + TN) / (all valid samples) |
| Sensitivity | TP / (TP + FN) |
| Specificity | TN / (TN + FP) |

All samples that are lab-negative for the analyte count toward specificity,
including units spiked with other adulterants. This measures cross-reactivity.

Pre-registered pass rule (to be confirmed before data collection `[CONFIRM: STATS, QA]`):

| Criterion | Pass if |
|---|---|
| P1 Overall agreement, per kit | Point estimate 85% or more |
| P2 Sensitivity at the Typical level, per kit | Point estimate 85% or more |
| P3 Specificity, per kit | Point estimate 85% or more (a kit with many false alarms is not usable as a first re-test) |

Result categories for each kit:
- **Pass**: P1, P2 and P3 met, and the lower bound of the 95% CI for agreement is at least 80%.
- **Pass, indicative**: point estimates met but the lower bound is below 80%, or fewer than 22 spiked samples support P2.
- **Fail**: any of P1 to P3 not met.
- **Not usable**: invalid or indeterminate rate above 10% (for example).

The study is called a pass if the kits chosen for M5 (one per analyte) are
"Pass" or "Pass, indicative", and every analyte has a usable kit. Every number
in this section is a proposal. Do not change it after seeing results.

## 10. Analysis plan

All analysis scripts are written and frozen before unblinding. Every figure
goes into `templates/experiment_run_log.md`.

1. Data checks: duplicate codes, missing results, blinding breaks, cold-chain flags, QC of recipes.
2. For each kit and each analyte, build the 2 x 2 table, overall and by:
   adulterant x level (Low, Typical), matrix class (cow, buffalo, mixed), reader, kit lot, base lot.
3. Compute sensitivity, specificity and agreement with **Wilson 95% confidence intervals**:

   `p_hat = k / n`, `z = 1.96`
   `centre = (p_hat + z^2 / (2n)) / (1 + z^2 / n)`
   `half-width = z * sqrt(p_hat (1 - p_hat) / n + z^2 / (4 n^2)) / (1 + z^2 / n)`
   `CI = centre plus or minus half-width`

   When k = 0 or k = n, the Wilson interval still works. State exact numerator and denominator in every table.
4. Cluster check: repeat the intervals with a bootstrap that resamples base
   lots (not samples), at least 2,000 resamples. If the bootstrap interval is
   much wider, report it as the main interval.
5. Level and class results: report as separate rows with n. Do not pool
   Low and Typical in a way that hides a failing Low level; show both.
6. Predictive values at field prevalence: for prevalence values the union
   chooses (for example 1%, 5%, 10%), compute PPV = sens x prev / (sens x prev + (1 - spec) x (1 - prev)) and
   NPV similarly. Report the range implied by the CI limits.
7. Repeatability: agreement between duplicate pairs; kappa between readers.
8. Failures and anomalies: list every invalid result, blinding break, recipe
   QC failure, cold-chain breach, and how each was handled.
9. Sensitivity analyses: (a) design truth instead of lab truth; (b) adjudicated reading; (c) excluding blinding breaks and cold-chain flags; (d) treating indeterminate as negative.
10. Never report one pooled "accuracy" across analytes. Report each kit.

Software: any tool, but keep the script in the repository (outside the engine
code) with a version tag. A statistician reviews it `[CONFIRM: STATS]`.

## 11. Data recording

| File | Held by | Content |
|---|---|---|
| `split_sample_register.csv` | Preparer, **restricted** (contains spiking key). Locked file | One row per unit: code, lot, class, aliquots, spike details, recipe QC |
| `rapid_test_results.csv` | Readers, then study lead | One row per kit read: code, kit, reader, result, photo file, times |
| `lab_log.csv` | Lab, then study lead | One row per sample and analyte: method, result, unit, threshold call |
| Photos | Study lead | Original files, checksums listed |
| Hand-over forms | Study lead | Scanned |
| Run log | Study lead | `templates/experiment_run_log.md` |

Rules: append only; corrections by new row with reason; every file has a
version and a checksum; data entered twice (or checked by a second person) for
a random 10% of rows; the key file is separated until unblinding.

## 12. Safety notes

Obtain and keep the safety data sheet (SDS) for every chemical. The safety
officer signs off the plan `[CONFIRM: LAB]`. All figures below are general
cautions, not a replacement for the lab's safety rules.

| Hazard | Where it appears | Controls |
|---|---|---|
| **Formalin (formaldehyde solution)** | Only in the optional preservative extension, and in some kit reagents. Toxic, irritant, sensitiser, suspected carcinogen | Lab staff only. Fume hood. Nitrile gloves, splash goggles, lab coat. Never in the field or a vehicle. Smallest volume. Spill kit nearby. Waste in labelled chemical waste, not drain, not food waste. Two-person rule for stock handling. Incident log |
| **Hydrogen peroxide** | Optional extension; some kits. Stock (for example 30%) is corrosive and a strong oxidiser; it can burn skin and eyes and can react violently with organic matter and metals | Handle stock only in the lab. Goggles and gloves. Add stock to water, never water to concentrated stock in bulk. Keep away from heat and organic solvents. Vent containers, do not seal tightly after dilution. Store cool and away from the other chemicals |
| Detergents, neutralisers (bicarbonate, carbonate) | Main study | Irritants. Gloves and goggles. Avoid inhaling powders. Do not use sodium hydroxide |
| Kit reagents | Main study | Read each kit's leaflet. Some contain acids or other irritants. Keep kit waste together and dispose as chemical waste |
| Urea, sugar, starch | Main study | Low hazard. Normal hygiene |
| Biological | Raw milk | Raw milk can carry pathogens (for example Brucella, Listeria). Gloves; wash hands; treat spills with disinfectant; do not taste or smell-test. Staff with open cuts or illness do not handle |

**No spiked milk enters the food chain.** All units are labelled "NOT FOR CONSUMPTION
(STUDY SAMPLE)". After the study, spiked milk is rendered unusable (for example
treated and disposed as the lab's biowaste or chemical-waste rules require) and
is not given to animals or people. Disposal is recorded.

Training: all staff have a short briefing and a signed read-and-understood
sheet. At least one person trained in first aid is present. An eyewash and
shower are available where chemicals are handled.

Ethics: no human subjects data in M3. Base milk is bought at normal price from
BMC or DCS with the union's consent; the union is told the milk is for
destructive testing.

## 13. Timeline (indicative)

| Weeks | Activity |
|---|---|
| 1 to 2 | Choose kits, agree lab, finalise recipes, safety sign-off, pre-register protocol |
| 3 | Pilot run of 20 units to practise preparation, photos and logistics; do not include in the analysis |
| 4 to 9 | Main run: about 10 to 15 units per working day, 3 to 4 days per week |
| 10 | Close data, lock files, unblind, analyse |
| 11 to 12 | Report, review with union QA and lab, publish |

## 14. Budget lines (cost drivers; no prices quoted)

Obtain written quotes. Do not use these as estimates.

| Line | Driver | Quantity for 500 samples |
|---|---|---|
| Rapid kits | Kit price x tests x brands x (samples + controls + duplicates + 10% spare) | About 6 analytes x 1 brand x 600 tests, more for more brands |
| NABL lab testing | Fee per determination x 6 analytes x 500 samples, plus background screen of lots, plus recipe QC (aliquot D), plus re-tests | About 3,000 main determinations plus about 20 lots x 6 plus about 17 QC x 1 to 2 |
| Reagents and reference materials | Analytical-grade urea, sugar, sodium bicarbonate, starch, detergent (named brand); balance calibration | Per recipe sheet |
| Base milk | Litres x price paid | About 600 mL x 500 units, plus overage, about 350 L |
| Containers, labels, printing | Per unit | 4 aliquot containers x 500 |
| Cold chain | Insulated boxes, ice packs, data loggers, fridge or freezer time | Per trip |
| Transport | Km x trips to lab | About 40 to 60 trips |
| Photo equipment | Phones, tripods, lightbox, colour reference cards | One set per reader |
| Personnel | Preparers, readers, data entry, study lead, statistician | By days |
| Safety | PPE, eyewash, spill kit, waste disposal | Per lab day |
| Insurance and permits | If required | `[CONFIRM: LEGAL]` |
| Contingency | 10 to 15% of the above | |

Savings options and their cost to the science (decide before starting, not after):
- Run the lab panel on all spiked samples but only on a random subset of the unspiked. This weakens the blinding and specificity estimates. Not recommended.
- Reduce lots or samples. This widens intervals; see section 3.
- Reduce brands. Choose the one or two kits the union would really use.
