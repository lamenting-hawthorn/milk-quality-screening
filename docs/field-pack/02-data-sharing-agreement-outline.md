# 02 Data sharing agreement: outline of terms

> **Outline for legal review, not legal advice.** This is a starting list of
> topics and positions for the union's lawyer and ours. It has not been checked
> by a lawyer. Statutory references are high level and must be verified against
> the current text of the law and rules `[CONFIRM: LEGAL]`.

Parties: the **Union** (data owner; "Data Fiduciary" in the Digital Personal
Data Protection Act, 2023 (DPDP Act) for farmer data) and the **Project**
(the open-source project team; acts as a processor or a recipient, to be
decided by counsel `[CONFIRM: LEGAL]`).

Datasets covered: D1 collection workbooks, D2 lab log, D3 AMCU per-farmer
exports, D4 calibration records (see file 01). Each dataset is listed in a
schedule with its period, fields and transfer date.

## 1. Terms

| # | Term | Proposed position | Notes for counsel |
|---|---|---|---|
| 1 | Definitions | "Union Data", "Pseudonymised Data", "Derived Outputs", "Project Software", "Permitted Purpose" | Define Derived Outputs (alerts, statistics, reports) separately from raw data |
| 2 | Purpose limitation | Data is used only to evaluate and improve open-source milk-quality screening in experiments M1 to M5, and to report results to the Union. No other use. No use to train models for sale, for ads, or for any other client | DPDP Act: personal data processed only for the purpose notified to the data principal |
| 3 | Ownership | The Union owns Union Data. The Project gets a limited, non-exclusive, revocable licence to use it for the Permitted Purpose. The Project owns its software (MIT licence). Results derived from Union Data are governed by term 9 | |
| 4 | Data stays in India | Storage and processing only on devices and servers physically in India. No transfer or remote access from outside India without the Union's written consent. Any hosted service must use an India region | DPDP Act s.16 allows transfer except to countries the Government restricts, but the Union may require a stricter rule. Sector rules and cooperative law may add limits `[CONFIRM: LEGAL]` |
| 5 | Pseudonymisation | The Union replaces farmer identifiers with a keyed hash before sharing (file 01 section 5). The Union keeps the key. The Project must not try to re-identify any person, and must report any accidental re-identification | |
| 6 | Data minimisation | Only the fields in the schedules. The Union must not send names, phone numbers, Aadhaar, bank details or addresses. If received by mistake, the Project deletes them and tells the Union within 48 hours `[CONFIRM: LEGAL]` | |
| 7 | Security | Encrypted disk; named users only; no shared accounts; no raw D3 on laptops that leave the workplace unencrypted; no email of raw data; access log kept; no use of public AI services or third-party analytics on raw data; SQLite or local storage by default. Hosted multi-user storage only when the controls in `docs/hosted-deployment.md` are met and tested | The repo's Supabase adapter uses a service-role key and is not multi-tenant. Keep it off for union data until fixed |
| 8 | Personnel and sub-processors | A named list of people with access. Confidentiality undertaking for each. No sub-processor (cloud, lab, annotator) without the Union's written consent. Labs used for M3/M5 receive only coded samples, never farmer identity | |
| 9 | Publication | Results may be published (open science), but: (a) the Union receives the draft 30 days before release `[CONFIRM: LEGAL]`; (b) no farmer-level or society-level identifiable result is published; society names are replaced with codes; (c) the Union may ask for removal of information that identifies it, or that is commercially sensitive, but may not block publication of aggregate method-performance results, including negative results; (d) the pre-registered pass marks and the frozen version are published whatever the result | Keeps the "honest results" principle |
| 10 | Derived Outputs | Per-farmer alerts and reports are given to the Union only. They are not shared with third parties. Aggregated, non-identifying statistics may be published | |
| 11 | Retention | Raw Union Data is kept only until the end of the project plus 6 months, or 24 months from receipt, whichever is earlier, unless the Union agrees to more `[CONFIRM: LEGAL]`. Paper chain-of-custody forms and lab reports: as the lab and Union require. Aggregated results can be kept | DPDP Act requires erasure when the purpose is served, unless law requires retention |
| 12 | Deletion | On termination, or on request, the Project deletes all copies (including backups) within 30 days and gives a signed deletion certificate. The Union can audit | |
| 13 | Data principal rights | The Union handles requests from farmers (access, correction, erasure, grievance). The Project helps within 7 days, for example by removing a farmer's records on request. Opt-outs are honoured from the next data refresh | DPDP Act chapter on rights of data principals |
| 14 | Notice and consent | The Union shows farmers the notice in file 03, in local language, before D3 is shared. The Union decides the legal basis (consent or another ground) with counsel. The Project does not process D3 until the Union confirms notice is done in writing | DPDP Act s.5 (notice), s.6 (consent), s.7 (certain legitimate uses). Research and statistical processing may have a specific exemption, but conditions apply. Do not rely on an exemption without counsel's view `[CONFIRM: LEGAL]` |
| 15 | Breach | The Project tells the Union within 24 hours of finding any suspected loss, theft or unauthorised access, and helps the Union report to the Data Protection Board and affected persons as required | DPDP Act: fiduciary reports breaches; check rule timelines `[CONFIRM: LEGAL]` |
| 16 | No resale, no other use | No sale, rental, licensing or sharing of Union Data or Derived Outputs. No linking with other datasets (for example credit, land or identity data). No use to rank, penalise or profile individual farmers | |
| 17 | No adverse action | Screening output is decision support only. The Project does not tell the Union to penalise, reject or accuse. The Union does not use pilot alerts for penalties during the pilot (file 05) | Aligns with the project's safety statement |
| 18 | Quality and warranty | Software is provided as-is under the MIT licence. Results are experimental. No warranty of detection. The Project gives the Union the exact software version used for every result | |
| 19 | Liability | Each party liable for its own breach. Consider a cap and an indemnity for breach of confidentiality `[CONFIRM: LEGAL]` | |
| 20 | Term and termination | Starts on signature. Either party may end with 30 days' notice, or immediately for material breach. On termination: stop use, delete (term 12), deliver a final report of work done | |
| 21 | Governance | A named contact for each party (Union QA lead; Project lead). Steering meeting monthly during M5. Written change control for schedules | |
| 22 | Dispute resolution | Governing law and forum chosen by counsel. Escalate first to the Union MD and Project lead. Consider arbitration `[CONFIRM: LEGAL]` | |
| 23 | Approvals | Union confirms that its board or the relevant authority (and any federation) has approved data sharing, if its by-laws require | Cooperative law differs by state `[CONFIRM: LEGAL]` |
| 24 | Food-safety duties | The Union stays responsible for its legal duties under food-safety law. Pilot rules do not delay action on a confirmed hazard (file 05, ethics) | Counsel to confirm how this interacts with the no-penalty rule |

## 2. Schedules to attach

| Schedule | Content |
|---|---|
| A | Dataset list: D1 to D4, fields, period, transfer date, format |
| B | Named personnel with access and confidentiality undertakings |
| C | Security measures (storage location, encryption, access control, backup, logging) |
| D | Pseudonymisation procedure (file 01 section 5) and who holds the key |
| E | Farmer notice (file 03) in English, Hindi and Gujarati, once checked by a native speaker |
| F | Retention and deletion plan |
| G | Experiment list and pre-registered pass marks (files 04 to 06) |

## 3. DPDP Act 2023 alignment at a glance (high level)

| Principle | Where handled in this outline |
|---|---|
| Lawful ground and consent | Terms 14 and 13; notice in file 03 |
| Notice in plain language, in local language | Term 14; Schedule E |
| Purpose limitation | Terms 2 and 16 |
| Data minimisation | Terms 5 and 6 |
| Accuracy and completeness | Union is source of truth; Project reports data-quality issues (file 01 section 1) |
| Reasonable security safeguards | Term 7; Schedule C |
| Breach reporting | Term 15 |
| Erasure when purpose is served | Terms 11 and 12 |
| Rights of data principals (access, correction, erasure, grievance) | Term 13 |
| Children's data | Not collected. If any farmer is under 18, counsel to advise `[CONFIRM: LEGAL]` |
| Cross-border transfer | Term 4 (stricter than the Act) |
| Significant data fiduciary duties | Check whether the Union is notified as one (unlikely) `[CONFIRM: LEGAL]` |

Open questions for counsel:

1. Who is the Data Fiduciary for farmer data collected at DCS level: the
   society, the union, or both? Is there a need for society-level sign-off?
2. Is pseudonymised D3 "personal data" in the Project's hands? (We assume yes.)
3. Can the Union rely on a lawful ground other than consent for D3, or must it
   take consent from each farmer? How do we record consent where farmers have
   low literacy (thumbprint, group reading, witness)?
4. Status and timing of the DPDP Rules and their phased commencement. Which
   obligations apply on the date of signature?
5. Is a physical milk sample from a farmer personal data when it is linked to a code?
6. Is the pilot (M5) "research" for any exemption purpose?
