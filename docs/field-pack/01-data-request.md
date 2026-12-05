# 01 Data request to a dairy union

Purpose: tell the union exactly what we ask for, in what form, and how farmer
identity is protected. Items tagged `[CONFIRM: ROLE]` need a local expert (see README).

## 0. Summary of the request

| ID | Dataset | Period | Level | Contains personal data? | Needed for |
|---|---|---|---|---|---|
| D1 | Chilling-centre / plant collection workbooks | 12 to 24 months | Society (DCS) per shift | No (society, vehicle) | M1, M2, M4 |
| D2 | Plant lab rejection and adulteration-test log | Same 12 to 24 months | Consignment / sample | No, if tester names are coded | M2 |
| D3 | AMCU per-farmer exports, 10 to 20 societies | 12 to 24 months (min 3 months before any M5 start) | Farmer delivery | Yes, pseudonymised | M4, M5 |
| D4 | Analyser calibration and service records | Same period | Instrument event | No | M4 |

Ask in this order. D1 and D2 first (low sensitivity). D3 only after the data
sharing agreement (file 02) is signed and the farmer notice (file 03) is in use.

## 1. D1 Chilling-centre / plant collection workbooks

What: the monthly Excel reports the chilling centre or plant already produces
for milk received from each DCS. Send them **as they are**. Do not re-type,
merge, clean or rename columns.

The engine accepts two layouts today (column names as in the source reports).
Other layouts need a new adapter, so send one sample file early.

Data dictionary (names in the engine's canonical schema; source headers in brackets):

| Field | Type | Unit | Example | Required | Notes |
|---|---|---|---|---|---|
| serial_no [S.NO. / Sl No] | integer | none | 14 | Required | Row number in the source report |
| vehicle [VCH. / Veh No.] | text | none | GJ-02-AB-1234 or "R7" | Optional | Route or vehicle. Useful for in-transit analysis. A route code is fine; a driver name is not wanted |
| date [DATE / Date] | date | YYYY-MM-DD (source format kept) | 2025-07-14 | Required | Collection date |
| shift [SHIFT. / Shift] | text | AM/PM or M/E as used | M | Required | Tell us the coding used `[CONFIRM: QA]` |
| dcs [DCS / DCS No.] | integer | none | 1042 | Required | Society code. May be pseudonymised by the union (section 5) |
| society_name [SOCIETY NAME / Society Name] | text | none | "Rampura Milk Producers" | Required | Institutional name, not a person. Can be replaced with a code |
| qty [QTY / Qty] | decimal | kg (or litres; state which) | 412.5 | Required | State the unit `[CONFIRM: QA]` |
| fat_pct [Fat %] | decimal | % w/w | 4.1 | Required | |
| snf_pct [Snf %] | decimal | % w/w | 8.6 | Required | Tell us whether SNF is measured or calculated from fat and CLR `[CONFIRM: QA]` |
| clr [CLR / Clr] | decimal | CLR units | 27.5 | Required | Corrected lactometer reading |
| kg_fat [Kg, Fat] | decimal | kg | 16.9 | Optional | |
| kg_snf [Kg. Snf] | decimal | kg | 35.5 | Optional | |
| rate [Rate] | decimal | INR per unit as in source | 38.20 | Optional | Link to payment effects |
| amount [Amount] | decimal | INR | 15 757 | Optional | |

Extra file-level information we ask for in an email or a one-line text file
(not in the workbook):

| Item | Example |
|---|---|
| Facility name or code | "Chilling Centre 3" |
| Milk class of each society (cow / buffalo / mixed) | Table: dcs, class `[CONFIRM: VET]` |
| Instrument and method used at the plant for fat, SNF, CLR | "Ekomilk, calibrated weekly" `[CONFIRM: QA]` |
| Any months missing and why | "Feb 2025 not saved" |

Quality checks we run on arrival (all reported back to the union): row counts
per file, accepted and rejected rows, schema fingerprint, missing months. The
engine rejects bad rows with a reason rather than silently dropping them.

## 2. D2 Plant lab rejection and adulteration-test log

What: the plant lab's record of tests on incoming milk and of rejections.
Often a register or a spreadsheet. Photographs of paper registers are
acceptable for a first look, but typed data is needed for analysis (we can
help with entry under a confidentiality term).

| Field | Type | Unit | Example | Required | Notes |
|---|---|---|---|---|---|
| log_id | text | none | L-2025-004512 | Required | Unique row ID in the union's system |
| test_date | date | YYYY-MM-DD | 2025-07-14 | Required | |
| sample_time | time | HH:MM, 24 h | 06:35 | Optional | |
| facility_id | text | none | CC3 | Required | |
| sample_point | enum | none | tanker_arrival | Required | One of dcs_can, bmc, tanker_arrival, silo, other |
| consignment_id | text | none | T-0714-AM-02 | Required | Tanker or can-lot ID. This is how we join to D1 |
| vehicle | text | none | R7 | Optional | Join key to D1 if no consignment ID |
| source_dcs_list | text | codes separated by ; | 1042;1043;1050 | Required if known | Which societies were in the consignment. If unknown, say so |
| shift | text | as in D1 | M | Required | |
| test_name | enum | none | urea | Required | e.g. MBRT, COB, alcohol, titratable_acidity, fat, snf, freezing_point, urea, starch, detergent, neutraliser, sugar, salt, h2o2, formalin, antibiotic, other `[CONFIRM: LAB]` |
| method | text | none | "Rapid kit brand X" or "IS 1479 method" | Required | Kit or reference method, with kit brand and lot if known |
| result_type | enum | none | qualitative | Required | qualitative or quantitative |
| result_value | text/decimal | as in result_unit | positive / 0.35 | Required | |
| result_unit | text | e.g. g/100 mL, % | g/100 mL | If quantitative | |
| outcome | enum | none | rejected | Required | accepted, rejected, diverted, downgraded, retest, inconclusive |
| qty_affected | decimal | kg | 1 200 | Optional | Quantity rejected or diverted |
| reason_for_test | enum | none | suspicion | **Required** | routine_schedule, suspicion (smell, look, rate), complaint, random, other. Without this we cannot correct for selection bias in M2 |
| tester_code | text | none | T04 | Optional | Code, not name |
| remarks | text | free | "Frothy, soapy smell" | Optional | May be removed by the union if it contains names |

Also ask for the **testing policy**: what share of consignments is tested, which
tests are routine, and how tankers are selected. One paragraph is enough.

## 3. D3 AMCU per-farmer exports (10 to 20 societies)

What: the per-delivery record the AMCU keeps for each farmer. The export format
differs by AMCU maker; send the native export (CSV/XLS) and tell us the make and model.

| Field | Type | Unit | Example | Required | Notes |
|---|---|---|---|---|---|
| society_code | text | none | 1042 | Required | Same code as D1 `dcs` (or the same pseudonym) |
| farmer_key | text | none | 9f2c1ab7e04d5c36 | Required | Salted hash made by the union (section 5). Never the real member number |
| date | date | YYYY-MM-DD | 2025-07-14 | Required | |
| shift | text | as in D1 | M | Required | |
| time | time | HH:MM 24 h | 06:12 | Optional | Needed to study delivery order and sampling |
| delivery_seq | integer | none | 37 | Optional but wanted | Order of the delivery within the shift. Needed for M5 random sampling |
| qty | decimal | litres or kg (state) | 8.5 | Required | |
| fat_pct | decimal | % | 4.3 | Required | |
| snf_pct | decimal | % | 8.5 | Required | State measured or calculated `[CONFIRM: QA]` |
| clr | decimal | CLR units | 27.0 | Optional | Some AMCUs do not report it |
| temperature_c | decimal | degrees C | 31.5 | Optional | |
| conductivity | decimal | mS/cm | 4.9 | Optional | If the AMCU measures it |
| milk_type | enum | none | buffalo | Required | cow, buffalo, mixed. Per farmer if the AMCU records it, otherwise per society `[CONFIRM: VET]` |
| rate | decimal | INR per unit | 41.10 | Optional | |
| amount | decimal | INR | 349.35 | Optional | |
| amcu_serial | text | none | AMCU-0231 | Required | Instrument ID. Needed for M4 |
| entry_mode | enum | none | auto | Optional | auto or manual (manual entry has a different error pattern) |
| dcs_action | text | none | accepted | Optional | accepted, rejected at DCS, with reason code if any |

Do **not** include: farmer name, phone number, Aadhaar, bank account, address,
photograph, caste or any other identity detail. We do not need them.

## 4. D4 Analyser calibration and service records

| Field | Type | Unit | Example | Required | Notes |
|---|---|---|---|---|---|
| instrument_id | text | none | AMCU-0231 | Required | Same as `amcu_serial` in D3 |
| instrument_type | enum | none | amcu_analyser | Required | amcu_analyser, plant_milk_analyser, gerber, cryoscope, other |
| make_model | text | none | "Maker X, model Y" | Required | |
| location_code | text | none | 1042 | Required | Society code or facility code |
| event_date | date | YYYY-MM-DD | 2025-05-02 | Required | |
| event_type | enum | none | calibration | Required | calibration, service, firmware_update, part_replacement, reference_check, breakdown |
| method | text | none | "Gerber vs analyser, 10 samples" | Optional | |
| reference_used | text | none | "Plant analyser, same-day split" | Optional | |
| fat_offset_before | decimal | fat points | +0.18 | Optional | AMCU minus reference before the event |
| fat_offset_after | decimal | fat points | +0.02 | Optional | After the event |
| snf_offset_before | decimal | SNF points | -0.10 | Optional | |
| snf_offset_after | decimal | SNF points | 0.00 | Optional | |
| next_due_date | date | YYYY-MM-DD | 2025-08-02 | Optional | |
| performed_by_role | text | none | "service engineer" | Optional | Role, not name |
| notes | text | free | | Optional | |

If the union already compares AMCU readings against a plant or lab reference,
also ask for those paired readings (format: `templates/amcu_vs_reference.csv`).

## 5. How farmer IDs are anonymised (done by the union, before sharing)

Principle: **the union keeps the key; we never see it.** The union can always
link an alert back to a farmer, because it holds the key. We cannot.

Rules:

1. Use a keyed hash (HMAC-SHA-256), not a plain hash. Member numbers are short
   and sequential, so a plain hash can be reversed by trying every number.
2. The key is a random secret of at least 32 bytes, generated by the union and
   stored by the union (for example, in a sealed envelope held by the MD and in
   the IT lead's password manager). Never email it. Never give it to us.
3. Use the **same key for the whole project**, so a farmer has the same
   `farmer_key` across months and across files.
4. Hash the farmer's real member number as text, trimmed, with a fixed society
   prefix, e.g. `"1042|0317"`. Keep the first 16 hex characters.
5. Remove every other personal column before sharing.
6. Keep the mapping table (member number to `farmer_key`) inside the union.
   Do not share it.
7. Society codes: by default share the real code. If the union prefers,
   replace `dcs` and `society_code` with a pseudonym using a **second, different** key,
   and keep that mapping. (Pseudonymising societies makes follow-up harder.)
8. Small-cell check: if a society has fewer than 15 active farmers, tell us.
   Very small groups are easy to re-identify from volumes.
9. Run a self-check: count of distinct real IDs must equal count of distinct
   `farmer_key` (no collisions), and no real ID may appear in any file.

Example script the union's IT lead can run offline (Python 3). It reads one CSV
and writes a pseudonymised copy. Review it with the union's IT team
`[CONFIRM: IT]` before use.

```python
# pseudonymise.py  -- run by the union, offline. Never share KEY.
import csv, hmac, hashlib, sys, os

KEY = os.environ["UNION_HASH_KEY"].encode()      # 32+ random bytes, set by the union
SOC_COL, ID_COL = "society_code", "member_no"    # source column names (union edits)
DROP = {"member_no", "farmer_name", "phone", "aadhaar", "bank_account", "address"}

def farmer_key(society, member):
    msg = f"{society.strip()}|{member.strip()}".encode()
    return hmac.new(KEY, msg, hashlib.sha256).hexdigest()[:16]

src, dst = sys.argv[1], sys.argv[2]
with open(src, newline="", encoding="utf-8") as f, open(dst, "w", newline="", encoding="utf-8") as g:
    r = csv.DictReader(f)
    cols = [c for c in r.fieldnames if c not in DROP] + ["farmer_key"]
    w = csv.DictWriter(g, fieldnames=cols)
    w.writeheader()
    for row in r:
        row["farmer_key"] = farmer_key(row[SOC_COL], row[ID_COL])
        w.writerow({c: row.get(c, "") for c in cols})
```

Generate the key once, for example with `python -c "import secrets;print(secrets.token_hex(32))"`,
and keep it out of the files, the chat and email.

Whether pseudonymised data is still "personal data" under Indian law depends on
whether the recipient can identify a person with the means reasonably available.
We treat it as personal data anyway `[CONFIRM: LEGAL]`.

## 6. Accepted formats and hand-over

| Item | Rule |
|---|---|
| File types | `.xlsx`, `.xls`, `.csv` (UTF-8). Hindi and Gujarati text is fine |
| Not accepted | Scanned PDFs of printed tables (unless it is all that exists; tell us first), password-protected files, screenshots |
| Naming | Keep the original file names. Add a folder per dataset: `D1/`, `D2/`, `D3/`, `D4/` |
| Manifest | A text file listing each file, row count and SHA-256 checksum, made by the union |
| Transfer | Union-managed encrypted drive handed over in person, or the union's own secure file-transfer link. **No email attachments for D3.** Details in the agreement `[CONFIRM: IT]` |
| Storage by us | Encrypted disk in India only. No cloud copy outside India. The optional Supabase path in the repo stays off for union data until the hosted-deployment prerequisites are met and the region is in India |
| Re-sends | Sent as new dated folders. Never overwrite |

## 7. One-page plain-language summary for the union MD

**What this is.** A free, open-source tool that reads the milk collection
reports you already make. It marks days, societies or analyser readings that
look unusual compared with that society's own history. It helps your quality
team decide where to look, and which samples to send to the lab.

**What it is not.** It does not name an adulterant. It does not prove that
anyone did anything wrong. It does not reject milk or change any farmer's
payment. A flag means "check again", nothing more.

**What we are asking for.**
1. Your last 12 to 24 months of collection workbooks from the chilling centre(s).
2. The plant lab's log of tests and rejections for the same period.
3. Later, and only after a signed agreement and notice to farmers: delivery
   records from 10 to 20 societies, with farmer numbers replaced by codes that
   only you can decode.
4. Calibration and service records for the milk analysers.

**What you get.**
- A written report on your own data: how many alerts the tool would raise, how
  many your lab had already found, and where analysers drift.
- An early warning if an AMCU starts reading fat 0.2 points off.
- A fair test of rapid test kits against an accredited lab, so you know which
  kits to trust.
- Open results. Nothing is hidden from you, and you can review any
  publication before it is released.

**What you keep.** You own the data. It stays in India. You can ask us to
delete it at any time. We never sell it, and we use it only for this project.
We never see farmer names or numbers.

**Risks and how we handle them.**
- False alarms. We measure them first, and set a limit of 5 alerts per society per day in the pilot.
- Farmer worry. Farmers get a plain-language notice in their own language, and can opt out.
- Disputes. No one is penalised during the pilot. We track disputes weekly.

**Time we need from your team.** About 2 days of IT time to export files; 1
hour per month from the QA head for review; for the pilot, a few minutes per
day from each society secretary. `[CONFIRM: QA, IT]`

**First step.** Share the workbooks and lab log. We report back in 4 to 6 weeks.
