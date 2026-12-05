# Field documentation pack

Documents for taking the milk-quality screening project into a dairy union
(Amul-pattern: farmer, village dairy cooperative society (DCS) with an
automatic milk collection unit (AMCU), bulk milk cooler (BMC), chilling
centre or union plant with a lab).

Status: draft for review. Nothing here has been used in a live pilot yet.

## The framing we keep in every meeting

- The software gives **screening signals**. A signal means "look again". It does
  not name an adulterant, prove intent, or prove fraud.
- A signal leads to a **re-test or a lab sample**. It never leads to automatic
  rejection, a rate cut, or an accusation.
- During the pilot, **no farmer is penalised** because of an alert.
- Current software (v0.1.0) works at **society level** on monthly workbooks. It
  is a statistical screen, not AI. Its known weaknesses are listed in
  `/home/claude/wt/AUDIT.md` (false-alarm load, weak detection in buffalo and
  mixed milk, balanced adulteration is largely invisible). Say this to the union
  before they find it themselves. The year-1 experiments exist to measure
  these limits on real data.

## Contents

| File | What it is | Use it when |
|---|---|---|
| `01-data-request.md` | What data we ask for, data dictionaries, formats, anonymisation, one-page summary for the union MD | First meeting, and again when the union's IT team starts exporting |
| `02-data-sharing-agreement-outline.md` | Outline of agreement terms, aligned at a high level with the DPDP Act 2023 | After the union agrees in principle. Give to the union's lawyer |
| `03-farmer-consent-notice.md` | Farmer notice and consent text (English; Hindi and Gujarati left for native speakers) | Before any farmer-level data or milk sample is used |
| `04-protocol-M3-rapid-tests.md` | Experiment M3: rapid test kits vs an NABL-accredited lab | Planning the lab study |
| `05-protocol-M5-farmer-pilot.md` | Experiment M5: prospective farmer-level pilot | Planning the field pilot |
| `06-protocols-M1-M2-M4.md` | Experiments M1, M2, M4 (data-only) | As soon as data arrives |
| `templates/` | CSV templates and the experiment run log. Example rows are fictitious, for format only | Every experiment |

## Year-1 experiments at a glance

| ID | Question | Data needed | Needs farmers or samples? | Pass mark |
|---|---|---|---|---|
| M1 | How well does the engine detect known problems, and how many alerts does it raise on real data? | D1 (plant workbooks) | No | Proposed in file 06 (to be pre-registered) |
| M2 | Do alerts line up with what the plant lab already found? | D1 + D2 | No | Proposed in file 06 |
| M3 | Do rapid test kits agree with an NABL lab? | New split samples | Samples only | Agreement 85% or more |
| M4 | Can we spot analyser drift (0.2 fat-point bias) within 7 days? | D3/D4 + reference readings | No new samples if paired data exist | Flag a 0.2-point bias within 7 days |
| M5 | Do alerts confirm more often than chance, without overloading societies or raising disputes? | D3 + live pilot | Yes | Alerts confirm 3 times or more than random; 5 alerts or fewer per society per day; no rise in payment disputes |

Datasets: D1 chilling-centre/plant collection workbooks; D2 plant lab
rejection and adulteration-test log; D3 AMCU per-farmer exports; D4 analyser
calibration records.

## Suggested order of work

1. M1 and M2 first. They need only D1 and D2 and no farmer data.
2. M4 once D3/D4 or paired readings exist.
3. M3 in parallel (needs a lab partner and a budget decision).
4. M5 only after M1 and M3 results are known. Do not start M5 with a detector
   that failed M1.

## How to use the pack in a first meeting with a union (45 to 60 minutes)

Who to ask for: the MD or GM, the head of quality assurance (QA), the lab
in-charge, the IT/MIS lead, and the company secretary or legal adviser.

| Min | Item | Material |
|---|---|---|
| 0-10 | What we are and are not. Say the framing above in your own words. | This README |
| 10-20 | What the union gets: a free, independent check of its own data; early warning on analyser drift; a better way to choose which samples to send to the lab | One-page summary in `01-data-request.md` |
| 20-35 | The smallest first ask: 12 to 24 months of collection workbooks (D1) and the plant lab log (D2). No farmer data yet | `01-data-request.md` section 1 and 2 |
| 35-45 | How the data is protected: union owns it, stays in India, farmer IDs are hashed by the union with a key we never see | `01-data-request.md` section 5; `02-...` outline |
| 45-55 | Questions for the union (below). Agree next step and a named contact | |

Questions to ask in the meeting:

1. Which workbook layouts do your chilling centres use? Can we see one blank
   copy? (The engine accepts two layouts today; others need an adapter.)
2. How are fat, SNF and CLR measured at the DCS and at the plant? Is SNF
   measured or calculated?
3. Does the lab log record why a sample was tested (routine, suspicion,
   complaint)? Which adulterants does the plant test for, and how?
4. Who approves data sharing (MD, board, federation)? Is a board resolution needed?
5. What does the union do today when a farmer's milk fails a test? We must not
   conflict with that process during M5 (see file 05, ethics).
6. Which societies have working AMCUs with per-farmer export? Which have
   milk of which class (cow, buffalo, mixed)?

What not to promise: detection of specific adulterants from composition data,
a fixed detection rate before M1 is done, or any change to how farmers are paid.

## Expert-confirmation register

Every number or rule that a local expert must confirm is tagged in the text as
`[CONFIRM: ROLE]`. Roles:

| Tag | Who |
|---|---|
| QA | Union quality-assurance head |
| LAB | NABL lab or plant lab in-charge (methods, volumes, limits, fees) |
| LEGAL | Union's lawyer or company secretary |
| VET | Veterinarian or dairy technologist (milk class, season, animal health) |
| IT | Union IT/MIS (exports, hosting, security) |
| STATS | Independent statistician (sample size, pre-registration) |

Before any meeting, search the pack for `CONFIRM:` and make sure the right
person is in the room.

## Conventions

- Dates are ISO 8601 (YYYY-MM-DD). Times are 24-hour local time (IST).
- Money is Indian rupees (INR). No prices are given in this pack because none
  have been quoted. Budget tables list cost drivers only.
- "Sample" in M3 means one split sample. In M5 it means one farmer delivery
  (one farmer, one shift), unless stated.
- Confidence intervals are 95% Wilson intervals for proportions.
- Every experiment is run on a **frozen version** of the engine (git commit
  hash, methodology version, thresholds) recorded in `templates/experiment_run_log.md`.
