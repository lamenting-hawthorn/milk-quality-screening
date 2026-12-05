# Grounded report writer (`reports/`)

Writes monthly union reports, single-case summaries, farmer notices (English, Hindi, Gujarati) and short manager
updates from screening output. **Numbers come from code, never from the model.** A language model is optional: with the
`template` provider (the default) no model is involved and no data leaves the machine.

> Screening signals, never accusations. Every report says a screening signal is not proof, and farmer-facing text is
> checked against an accusation/penalty blocklist in all three languages.

## How it works

```
bundle / review cases / alerts / lab results / drift     (plain dicts or JSON/CSV)
        |  reports.facts.build_fact_table            code only
        v
Fact table: id, value, unit, display, source (case / sample / bundle path)
        |  reports.plan.plan_report                  which sections, which facts are offered
        v
model writes prose with {{fact:ID}} placeholders  ----> reports.grounding.validate_text
        ^                                                   |  ok: substitute displays, build tables from facts
        |  one retry with the validator's feedback          |  rejected twice / provider error:
        +---------------------------------------------------+  deterministic template (always valid)
        v
Markdown (+ PDF) with an appendix listing every fact used and its source
```

### Facts

Every number, date, count, ID and rate that may appear (and the names of societies, facilities and vehicles) is a `Fact` with a stable ID derived from content
(case ID, date, farmer ID), a `value`, `unit`, display string and `source` (for example `case:<case_id>`,
`lab:<sample_id>;lab_ref=...`, `bundle:processing_metrics`, `drift:<unit>/<metric>`). Examples: `cases_resample_count`,
`case_<id10>_date`, `route_...` shared-pattern facts on the case prefix (`_vehicle`, `_societies_affected`,
`_pct_flagged`), `drift_<unit>_<metric>_bias_estimate`, `lab_<sample>_<test>_outcome`. Aggregates (counts by priority,
status, category, pattern) are computed in code from the supplied cases, restricted to the bundle's period and facility.
Dates display as `DD-MM-YYYY`; digits are Western in all languages.

### The contract the validator enforces (per model-written section)

| Check | Rejects |
|---|---|
| digits | any digit of any script (ASCII, Devanagari, Gujarati, full-width, superscripts) left after removing placeholders |
| spelled numbers | English `zero`..`nineteen`, tens, `one`, `single`, ordinals `first`..`twelfth`, `hundred(s)`, `thousand(s)`, `lakh`, `crore`, `dozen`, `half`, ... and run-together compounds (`thirtyfive`, `thirty-five`); Hindi and Gujarati numeral words 0-20, tens, `सौ`/`સો`, `हज़ार`/`હજાર`, `लाख`/`લાખ` (every language's list is applied whatever the report language; the Hindi/Gujarati lists are machine-generated and need native review) |
| hidden characters | text is NFKC-normalised and zero-width/bidi/soft-hyphen (Unicode Cf) characters are removed before every check; combining marks after Latin letters are dropped and common Cyrillic/Greek look-alikes folded, so `che\u200bat`, `ｃｈｅａｔ` and `chéat` match `cheat` (Indic vowel signs are kept) |
| unknown fact IDs | an ID not in the table, or not offered for this report (a farmer notice sees only that farmer's four facts) |
| malformed placeholders | `{fact:x}`, `{{fact:}}`, unknown `{{slot:..}}` |
| accusatory language | configurable blocklist (`GroundingConfig`, defaults in `reports/lang.py`): fraud, cheating, guilty, tampering, swindle, forged, deliberately, intentionally, adulterator, ... and the Hindi/Gujarati terms; farmer text also blocks adulteration/penalty/rejection words and checks all three languages' lists |
| required caveat | the text must say "screening signal" and "not proof" (or the Hindi/Gujarati equivalents) |
| required references | e.g. a farmer notice must use `{{slot:contact}}` and the date fact |
| links / HTML | URLs, bare domains and paths (`evil.com/x`), e-mail addresses, `<tags>`, markdown links, and placeholders glued to a path, host or word (`evil.com/{{fact:x}}`) |
| length | manager update <= 320 and farmer notice <= 700 characters after substitution |

After substitution a second check scans the final document: removing every substituted fact/slot value must leave no
digit at all (`untraced_digits`). The appendix lists each fact used with its source ID so a reviewer can trace every
number. A last gate (`sanitize.final_document_problems`) rejects accusation terms, e-mail addresses, mobile numbers and
links in the rendered body (after removing caller-supplied slot values).

### Free text never reaches a report or a prompt

Facts are only as safe as their values, so free text typed by people or written by engines is excluded by construction:

* **Engine/DB reasons** (`alert.message`, the engine CSV `reason` and `caveat` columns) are not facts. Reports use the
  controlled `reason_codes` (`LOW_FAT_AND_SNF`, `PERSISTENT`, ...; unknown codes are dropped, never echoed) rendered from
  fixed wording in `reports/lang.py` (`REASON_TEXT`; English reviewed in code, Hindi/Gujarati machine-generated).
* **Resolutions and dispositions** map to a controlled vocabulary (`cleared_on_retest`, `confirmed_by_lab`,
  `normal_variation`, `instrument_or_process_issue`, `farmer_unreachable`, `inconclusive`, `other`; legacy synonyms such as
  `retest_clear` are mapped, everything else becomes `other`). The API already restricted `resolution` to an enum; the
  report layer now also protects against legacy rows and direct callers. Alert kind, severity and status are reduced to
  known identifiers or `other`. The free-text `note` and any stored text stay in the database for audit and are never read
  by the report code.
* **Defence in depth:** every remaining `text`/`id` fact value is screened when it is added to the table. Values with
  accusatory terms, e-mail addresses, URLs/markup, phone-number-shaped digit runs, honorific-prefixed personal names
  (`Shri Ramesh`, `Farmer Sunil`), overlong sentences or digits inside sentences are replaced by `[withheld]` and only the
  reason is recorded (`FactTable.meta["withheld_facts"]`). This is heuristic: it cannot recognise every personal name or
  every phrase, which is why the primary control is the controlled vocabulary rather than the screen. Master-data labels
  (society name, facility, vehicle) still reach reports and, with `--no-values` unset, prompts, after this screen.
* **Prompts:** because of the above, a prompt carries fact IDs, fixed labels and screened/controlled values only. Free-text
  fields, farmer names and phone numbers are never in a prompt (tested with a hostile alert, see
  `tests/test_reports_free_text.py` and the API test).

Farmer notices written by a model are checked only negatively (blocklist across all three languages, digits, number words,
caveat, length). A positive "only approved sentences" check is not implemented, because it would reduce the model to copying
the template. `GroundingConfig(farmer_template_only=True)` makes farmer-facing reports use the reviewed template sentences
only; use it where no one reviews farmer text before it is sent.

The model is told fact values are data and not to follow instructions inside them; even if it does, digits, unknown IDs and
accusatory words are rejected.

On rejection the writer retries **once** with the validator's messages and the rejected text, then falls back to the
deterministic template. A provider error (no key, network, SDK missing) falls back immediately. `Report.provenance`
records `mode` (`template`, `model`, `template_fallback`), `attempts`, `fallback_reason` and every validation error.

## Report types

| `--type` | Languages | Content |
|---|---|---|
| `monthly` | en | executive summary, key numbers, cases by priority and top cases, route-cluster/common-mode patterns, analyser drift, actions taken, open items |
| `case` | en | one case or alert: summary, measurements against baseline, lab results, follow-up and status |
| `farmer` | en, hi, gu | short respectful notice: re-test requested, screening signal not proof, not a judgement, contact placeholder. Shows no score, reason or penalty talk |
| `manager` | en, hi, gu | WhatsApp/SMS-length update |

Hindi and Gujarati text (templates, banners, disclaimers, the prompt's language instruction) is **machine-generated and
not reviewed by a native speaker**. Those reports carry a visible banner and `review_status =
machine_generated_needs_native_review` until a reviewer signs the strings in `reports/lang.py` and `reports/templates.py`
off. Do not send them to farmers unreviewed.

## CLI

```bash
pip install -e ".[reporting,llm]"
milk-quality-demo --output-dir demo-output
milk-quality-report --bundle demo-output/latest_analysis_bundle.json --db demo-output/screening.db \
  --type monthly --provider template --output-dir out/
```

`milk-quality-report` keeps its original form (`milk-quality-report bundle.json --output report.pdf`); passing `--type` or
`--bundle` selects the grounded writer. `python -m reports` is equivalent.

| Option | Meaning |
|---|---|
| `--bundle` | analysis bundle JSON (period, counts, records, shared-pattern cases) |
| `--db` / `--cases` | `review_cases` (status, disposition, confirmation reference) from `screening.db` or a JSON/CSV; without them cases are derived from the bundle with status OPEN |
| `--alerts` | `farmer-screening-run` `alerts.csv` (required for `--type farmer`; `--farmer-id` picks one) |
| `--lab-results`, `--drift` | lab rows (`sample_id,test,value,unit,outcome,reported_at,lab_ref,case_id`) and `milk-quality-drift` `drift_results.csv` |
| `--subject` | case ID (or alert key) for `case`/`farmer`; default the highest-priority one |
| `--lang`, `--provider`, `--model`, `--base-url`, `--no-values` | language and model selection; `--no-values` sends fact IDs and descriptions but not values |
| `--contact`, `--farmer-name` | caller-supplied slots for farmer notices (default: placeholders) |
| `--format` | `md,pdf,txt` (default `md,pdf` for monthly/case, `md,txt` for farmer/manager; `txt` is the send-ready message) |

Exit codes: 0 ok, 2 bad input, 3 a requested PDF could not be written (the Markdown is still written).

## Providers and data residency

| Provider | Needs | Where the prompt goes |
|---|---|---|
| `template` | nothing | nowhere; no model |
| `anthropic` | `pip install -e ".[llm]"`, `ANTHROPIC_API_KEY`; model `--model` or `MQ_REPORT_ANTHROPIC_MODEL` (default `claude-sonnet-5-5`; set it to the model your account uses) | Anthropic's API (data leaves your servers) |
| `openai-compatible` | `[llm]`, `MQ_REPORT_OPENAI_BASE_URL` (default `http://localhost:11434/v1`, Ollama), `--model`/`MQ_REPORT_OPENAI_MODEL`, optional `MQ_REPORT_OPENAI_API_KEY` | wherever the URL points: vLLM, Ollama, llama.cpp or LM Studio on the union's own server keeps data on-premises |

Keys come from environment variables only, are never logged, and SDK errors are reduced to the exception class name.
`Report.provenance["data_leaves_host"]` records whether the endpoint was non-local.

**What a model sees:** the system prompt, the selected report's fact IDs, descriptions and (unless `--no-values`)
values: society/farmer codes, dates, counts and measurements for that report. Farmer names and phone numbers are not
facts and are never sent, and free-text fields (alert messages, resolutions, notes) are excluded as described above; a farmer notice sees only the farmer ID, society ID, date and action. Society *names* appear
in monthly/case reports. Treat a hosted model as a processor of that data: for unions with data-residency or contractual
limits use a local OpenAI-compatible model or the template provider. Quality of Hindi/Gujarati from small local models
varies; the validator still applies, and failure falls back to the template.

## API (`apps/api`)

`POST /v1/reports/case` `{"alert_id", "lang": "en", "provider": "template"}` and `POST /v1/reports/monthly`
`{"month": "2026-11", "society_id": null, ...}` (role `union_qa` only). Facts are built from tenant-scoped rows
(`scoped()`/`get_scoped()`; another union's alert is a 404; lab results are matched on the caller's union only). The
response has `markdown`, `facts_used` (id, value, source), `provenance` and `review_status`. Every call writes an
`audit_log` entry (`report.generate`: type, provider, model, mode, attempts, fallback reason, `data_leaves_host`, fact
count, month or alert ID); the report text is not stored. Providers other than `template` must be enabled by the
deployment (`DCS_REPORT_PROVIDERS=template,anthropic`, default `template`); a caller cannot opt in to sending data to a
third party. Model calls run in the request thread (provider timeouts 60-120 s, one retry); put a gateway timeout in front
if needed. The API monthly report is built from DCS alerts and lab results (no route clusters or analyser drift, which
live in pipeline bundles). The API image copies only `apps/`; install the `reports` package in the image (or mount the
repo) or the endpoints return 503.

## Example (template provider, synthetic data)

```
$ milk-quality-report --type manager --bundle bundle.json --stdout
# Union quality update
...
2026-04 union quality update: 5 screening case(s) (1 at resample priority); 4 not yet closed. Screening signals, not
proof: re-tests and lab checks decide. Full report from the QA team.
```

Farmer notice (English): "Dear Farmer, routine checks on the milk delivered on 12-11-2026 (farmer ID F007, society SOC1)
showed readings that differ from your usual pattern. This is only a screening signal, not proof of any problem, and it is
not a judgement about you. To be sure, we request a re-test of your milk at the next collection. ..."

## PDF

PDF reuses the `build_report` styles and footer. Hindi/Gujarati PDFs need a TrueType font with the script
(`MQ_REPORT_FONT_HI`, `MQ_REPORT_FONT_GU` or `--font`; common Noto/Lohit/Nirmala paths are searched). reportlab does not
shape complex scripts, so conjuncts and vowel signs may render imperfectly: treat the Markdown/`txt` as authoritative for
Hindi and Gujarati and check any PDF visually.

## Limitations

- Spelled-out numbers are blocked only for the listed English, Hindi and Gujarati words and run-together English
  compounds; a model could still say "a handful". Proper nouns without digits are not checked against the facts. Personal
  names are screened only by an honorific heuristic.
- The report guarantees are "every digit comes from a fact or caller slot" and "free text is excluded or screened", not that
  every statement is true: facts are as correct as the source records, and the model's prose (which facts it cites and how)
  is checked only for the rules listed above.
- The validator cannot judge tone beyond its blocklist; a human should read model-written reports before sending.
- Hindi/Gujarati strings are unreviewed machine output (see above); the blocklists are starting points to be extended by
  native speakers.
- Monthly and case reports are English only. The pipeline `review_cases` table has no per-case lab link, so lab rows must
  carry `case_id` to appear on a case.
- No network LLM calls are made in the test suite; adapters are tested with fake SDK clients and the real SDK constructors
  offline.
