# Changelog

## 0.4.0 - AI layers: grounded reports, decision layer, phone-photo vision

Three optional layers around the unchanged statistical engines (methodology id `screening-v3-composite` is unchanged). Data flows: vision proposes data for a person to confirm, the
engines detect, the decision layer prioritises/routes, and reports explain with every digit taken from code (fact table or caller slot). Results for the
AI components are synthetic-only or fake-provider only; see "AI components and their validation status" in the README and
`docs/architecture.md`. `pyproject.toml` moves from 0.3.0 (it had not been bumped for 0.3.1) to 0.4.0.

### grounded report writer

- **New `reports/` package and docs/reports.md.** Monthly union report, single-case summary, farmer notice (en/hi/gu) and
  WhatsApp/SMS-length manager update (en/hi/gu), written as prose with `{{fact:ID}}` placeholders over a code-built fact
  table (every number, date, count, ID with a source reference). A validator rejects typed digits, unknown or out-of-scope
  fact IDs, accusatory language (configurable en/hi/gu blocklist, stricter for farmer text) and missing "screening signal,
  not proof" caveats; one retry with feedback, then a deterministic template, so a report is always produced.
- Providers: `template` (no model, default), `anthropic`, `openai-compatible` (vLLM/Ollama/local, defaults to a local
  endpoint). SDKs are in the optional `[llm]` extra; keys come from environment variables. Data-residency notes in the docs.
- Markdown and PDF output with an appendix of every fact used and its source ID. `milk-quality-report --bundle B --type
  monthly|case|farmer|manager --lang en|hi|gu --provider ...` (the old positional form still works).
- API: `POST /v1/reports/case` and `/v1/reports/monthly` (union_qa, tenant-scoped, audited; non-template providers must be
  enabled with `DCS_REPORT_PROVIDERS`).
- Free text never reaches a report or an LLM prompt: engine/DB reasons are replaced by controlled reason codes rendered from fixed
  per-language wording, resolutions/dispositions map to a controlled vocabulary (unknown becomes `other`), and remaining text/id facts
  are screened (accusations, e-mail, URLs, phone numbers, honorific names, long sentences) and replaced by `[withheld]`. The
  API `resolution` enum gains `farmer_unreachable` and `other`; the free-text `note` stays in the database for audit only. The
  validator also normalises NFKC and strips zero-width characters, expands English/Hindi/Gujarati number words, catches bare
  domains and placeholders inside URLs, and has a longer accusation list. Hindi and Gujarati wording is machine-generated.
  Honest limits: personal-name detection is heuristic, and farmer notices from a model have no positive approved-wording check
  (`GroundingConfig(farmer_template_only=True)` provides one).
- Hindi and Gujarati text is machine-generated and needs native-speaker review; reports in those languages say so.

### independent-review fixes (this release)

- Reports: free text excluded from reports and prompts (see above); validator bypasses closed (invisible characters, number words,
  bare domains, placeholders in URLs, more accusation terms); default output moved to `out/reports/` and `.gitignore` tightened so only
  the root `reports/` Python package is tracked.
- Decision layer: final priority/action can never exceed the engine's, per field (the PERSISTENT floor only limits lowering; explicit
  check instead of `assert`; `lowered` per field); invalid wire answers (NaN/inf, out of range, not summing to 1, score inconsistent with
  probabilities) are backend failures: rule fallback and escalate; NaN confidence escalates; audit chain is safe across processes
  (`flock`, tail hash re-read under the lock) and decision audit entries are written after the ingest transaction commits (or marked
  `rolled_back`); model inference inside ingest is bounded by `DCS_DECISION_BUDGET_S` (default 2 s), the rest gets the rule mapping and
  `rescore_pending`; `DCS_DECISION_SALT` documented, `DECISION_LAYER_SALT` accepted as an alias.

### decision layer (experiment M7)

New package `decision_layer/`: a "System One" layer **above** the statistical engines. It answers typed questions about a case an
engine has already flagged (`priority` 1-5, `next_action` re_test / lab_sample / monitor, `text_triage` for English / Hindi / Gujarati
messages plus a `needs_human_followup` yes/no) and never replaces detection. Methodology ids are unchanged. See `docs/decision-layer.md`.

- **Backends** behind one typed interface: `LayaBackend` (default model, on-premises, Laya 0.5.12 from PyPI, checkpoints
  `convaiinnovations/laya` `typed-decisions` and `multilingual`; run for real on CPU here), `PplxDeciderBackend` (optional, CUDA, adapter
  only, not run here), `JevBackend` (optional cloud API, off unless `DECISION_LAYER_ALLOW_CLOUD=1` and `TYPESAFE_API_KEY`; farmer data would leave
  the union's servers, a DPDP concern) and `RuleBackend` (deterministic fallback, always available).
- **Serialiser:** farmer alerts and society review cases become a compact identifier-free state (no names, phones, farmer codes, society
  names or dates); references are keyed hashes. Free text gets best-effort regex redaction of phone numbers, e-mails and long numbers (Hindi / Gujarati digits included); names inside free text are not detected.
- **Safety policy in code:** the layer can only lower the engine's priority / action (by a capped amount, with enough confidence) or route to a human;
  confidence below 0.60 (or NaN) escalates; PERSISTENT alerts have a floor that limits lowering and never raises above the engine; no reject or penalty action exists; every decision is written to a hash-chained
  audit log (backend, model version, inputs hash, answers, probabilities, outcome).
- **`decision-layer-eval` (M7):** compares each available backend with ranking by the engine's own score on synthetic farmer-level alerts (precision@k,
  R-precision, average precision, ECE, Brier, escalation rate, latency, plus a 30-message multilingual triage smoke test). Synthetic ground truth cannot
  validate real performance. First result: zero-shot Laya is not informative here (every case escalated); the rule backend is not better than the engine score either.
- **API (`apps/api`):** `DCS_DECISION_BACKEND` (default `rule`; `laya`, `pplx`, `jev`, `off`) annotates new alerts in `details.decision_layer` and returns `decision`
  on alerts; tenant scoping and the audit log are unchanged (the ingest audit row gains a summary); a backend failure falls back to rules and never fails ingest.
- New optional extra `decision-layer` (`laya`). Core code needs only the existing dependencies.

### phone-photo vision (`vision/`)

Turns phone photos taken at a village dairy society into structured, human-confirmable data. Everything is a **proposal**
for a person to confirm; rapid-test readings remain screening aids confirmed by an accredited lab.

- **OCR backends** behind one interface: `MirageBackend` (Cactus Compute Mirage, `pip install cactus-compute`, ~22 MB 2-bit
  `.cact`, run through the Cactus engine; reads Latin script only) and `RapidOCRBackend` (PP-OCR on ONNX Runtime, CPU fallback).
  Mirage pages with more than ~32 text regions are re-read in overlapping bands; telemetry is off by default.
- **Document extractors** with typed fields, per-field confidence and `ok / review / missing` status: AMCU receipt slip or screen,
  collection register page, lab result printout, sample tube label (barcode/QR via zxing-cpp, cross-checked with printed text).
  Configurable plausibility ranges (fat 2-10, SNF 7-10.5, CLR 20-35, ...), amount = quantity x rate cross-check, implausible or
  low-confidence values are flagged, never corrected or guessed.
- **Rapid-test strip reader**: strip and reference-card localisation, card-based white balance, CIELAB zone colour, CIEDE2000
  classification into positive / negative / unclear per test (urea, detergent, starch, sugar, neutraliser, salt), blur / glare /
  exposure / control-zone gates. **Bundled kit profiles are uncalibrated placeholders**; calibrate per kit against the lab in M3
  (`vision-calibrate` derives references from lab-labelled measurements).
- **Synthetic data + `vision-eval`**: seeded receipt, register, lab, label and strip generators with blur, noise, rotation,
  perspective, lighting and glare; field accuracy, silent-error rate, CER, strip accuracy, false-call and "unclear" rates per
  condition. Synthetic images do not validate real-world accuracy.
- **API**: `POST /v1/extractions` (secretary/device keys, tenant-scoped farmer check, upload cap, audit entry without values,
  photo not stored, 429 when busy); `POST /v1/rapid-tests` accepts `read_strip` and stores the proposal in the new
  `rapid_tests.strip_reading` column (migration 2) next to, never over, the human result. `DCS_VISION`, `DCS_VISION_BACKEND`,
  `DCS_VISION_CONFIG`, `DCS_STRIP_KIT`.
- **PWA**: "Scan slip" on the entry form pre-fills values for confirmation (en/hi/gu strings; hi/gu need native review);
  every flagged value stays highlighted and blocks Save until that field is confirmed with its own "Value is correct" button or edited (no "tap Save again" shortcut); the out-of-range warning is separate and still asks for one deliberate second tap.
- CLIs print `--help` and a one-line install hint (exit status 2) when Pillow, NumPy or OpenCV are missing. Images over `VISION_MAX_PIXELS` (default 24 MP, was 50 MP) are refused from the header before decoding; JPEGs are decoded at reduced size when a `max_side` is given. Run the API behind a reverse proxy that limits request bodies.
- Packaging: extras `vision` (OpenCV, Pillow, RapidOCR, zxing-cpp) and `vision-mirage` (cactus-compute); CLIs `vision-eval`,
  `vision-extract`, `vision-synth`, `vision-calibrate`. See `docs/vision.md`.

## 0.3.1 - review fixes

Fixes from an independent review of the v2 enterprise foundation branch. Methodology id unchanged.

- **Farmer screening:** the society common mode is now leave-one-out (median of the *other* established farmers on
  the shift), as the docs always said; the scored farmer no longer helps correct their own residual. The society-level
  check still uses the full median. Evaluation tables in `docs/farmer-screening.md` re-run (3 seeds x 200 farmers):
  detection moved by at most 4 points (water+solids 15-20%: 99% -> 96%; 6-10%: 25% -> 21%), clean false alarms 0.41% -> 0.40%.
  The evaluation framing now says the only comparator is fixed thresholds (no component ablation, tuning not reproducible here).
- **CUSUM resets after an alarm** (`pipeline._cusum_alarms`). Previously one big excursion kept the alarm on for ~13
  later normal records. A sustained shift now re-alarms about every second record instead of continuously. Re-measured
  (`tests/realistic_noise.py --seeds 10`, M1 `--seeds 10`): clean false alarms 0.013% (2 of 14,880), 10% water
  100 / 98.3 / 94.6% (cow / mixed / buffalo); M1 98.3 / 98.8 / 95.8%, PASS.
- `binomial_tail` computed in log space (no overflow for large n, accurate for tiny p); the thin-baseline bar uses
  `config.single_record_z`; stale null-rate comment fixed (measured clean rate ~0.00013).
- **PWA/API:** `unknown_farmer` rejections carry `retryable` and are re-queued after the next farmer-list pull (up to 5
  automatic retries), plus a "Send again" button for rejected records. New `GET /v1/device/seq` returns the calling device's
  highest accepted `device_seq`; the PWA seeds/raises its counter from it. `POST /v1/farmers` no longer accepts bare `device` keys
  (the PWA never creates farmers). Photo responses send `X-Content-Type-Options: nosniff`.
- **Build/deploy hardening:** `VITE_DEMO_API_KEY` is read only in dev builds and a production build fails if it is set;
  `apps/.dockerignore`; API container runs as a non-root user; README notes a reverse-proxy body-size limit.
- **Honest claims:** tamper-evidence wording (mid-chain edits, deletions and reordering; tail deletion needs external
  anchoring; DB write access can recompute the chain); tenant-isolation wording; recurring-pattern binomial test documented
  as anti-conservative (autocorrelation, shared baseline, no multiple-comparison correction).
- **Benchmark:** intervals are now cluster bootstrap over (seed, society) instead of record-level Wilson, and the
  "slightly optimistic" wording is replaced by an accurate caveat.

## 0.3.0 - methodology `screening-v3-composite`

Acts on the v2 research review: SNF and CLR are one measurement, and the shared-event filter hid the patterns
it should have surfaced.

- **Composite solids/density rules.** R1 (low SNF) and R7 (low CLR) merge into one low-solids/density signal
  (`RL_low_solids_density`); R2 and R5 into `RH_high_solids_density`. They fire when either representation
  crosses its own z-condition and class guardrail, but count once, so R1 + R7 no longer escalates to `RESAMPLE`.
  `RESAMPLE` needs independent corroboration (fat moving with density, R3/R6, or SNF and CLR both genuinely
  measured). The `R1`/`R2`/`R5`/`R7` columns remain and now mean which representation crossed. Categories
  unchanged; the single-representation categories are retired.
- **Measurement provenance.** Optional `Solids Provenance` column / `solids_provenance` argument
  (`snf_derived`, `clr_derived`, `independent`). Default `snf_derived` is an explicit assumption, recorded per
  flagged record (`solids_provenance`, `solids_provenance_source`) and in the bundle.
- **R4 and R6.** R4 evaluates density through the same representations. R6 now needs a relative volume rise
  (10%), the class-aware composition guardrail and fat-kg conservation, instead of z-scores alone.
- **Common-mode removal.** For each facility shift the robust centre of all active societies' relative residuals
  is removed from every society's record before the rules run (`cm_*_pct` columns record it), so weather, feed
  and analyser shifts do not flag everyone.
- **Shared-event filter retired.** Nothing is suppressed (`seasonal_likely` is always 0). Instead: systemic
  `COMMON_MODE_SHIFT` cases, `FACILITY_CLUSTER` cases (records stay in the report) and `ROUTE_CLUSTER` cases from
  a Stouffer test on every vehicle, flagged or not. Shared cases gain `pattern_type`, `channel`, `statistic`,
  `common_mode_shift_pct`.
- **Measured (synthetic, 10 seeds):** clean records flagged 0.027% -> 0.013%; honest societies with a signal
  1.7% -> 0.8%; 10% water detected cow / mixed / buffalo 100 / 99.6 / 97.1% -> 100 / 98.3 / 94.6% (M1: 97.1 /
  97.9 / 97.5% -> 98.3 / 98.8 / 95.8%); a uniform 3% union-wide shift flags 2 records of 14,880 instead of 243;
  3 societies on one vehicle at 10% water open a route case 100% of the time, at 5% 74%. Cost: 5% water and balanced
  adulteration are detected less often (5% water 23.8 / 10.4 / 8.8% -> 15.4 / 5.8 / 1.7%).
- **API.** `apps/api` can use the `farmer_screening` engine as its scorer through an opt-in adapter
  (`DCS_SCORER=dcs_api.farmer_screening_adapter:build`); the stub remains the default.
- **Housekeeping.** `ruff check .` is clean repo-wide; CI also runs the apps API tests and the PWA tests and build
  (Node 20); `pytest` at the repo root does not collect `apps/`.

Behaviour changes to know about: a record previously suppressed as a shared event is now in `report` (with a case
alongside); `diagnose()` returns `REVIEW` for SNF + CLR without corroboration; `build_shared_event_cases` takes the
prepared records; `seasonal_filter` is a deprecated alias of `annotate_flag_context`.

## 0.2.0 - methodology `screening-v2-controlled`

Fixes five defects found by an independent audit and stress test.

- **Mode label.** `mode` is now `detection` whenever a society in the period has an
  eligible baseline, whatever was flagged. A clean month with full history says
  "No screening records this period" instead of "history is not yet sufficient".
  `seed_only` remains for periods with no eligible baseline.
- **Milk-class dependence.** The fixed absolute guardrails (SNF < 8.0, SNF > 9.2, CLR >= 29,
  CLR < 25) are replaced by per-class minimum changes from each society's baseline
  mean. Optional `Milk Class` input column / `milk_classes` argument; inferred from
  baseline fat and CLR otherwise. All thresholds are in `ScreeningConfig`.
- **False-alarm control.** A rule needs |z| >= 3.5 on a metric it uses, or a within-month
  CUSUM alarm on it, in addition to its z condition and guardrail. The recurring indicator
  uses a binomial test against the expected per-record false-alarm rate. Measured on the
  realistic-noise stress model: clean records flagged 3.17% -> 0.027%; honest societies
  tagged recurring 36% -> 0%; 10% water detected in cow/mixed/buffalo 98/32/24% -> 100/99.6/97%.
- **Hidden coordinated events.** Suppressed shared events open `FACILITY` and `ROUTE`
  (vehicle) review cases, included in the bundle, PDF (section 6A), audit trail and SQLite
  `review_cases`.
- **Tests.** `tests/realistic_noise.py` and `tests/test_realistic_noise.py` add unclipped-noise
  scenarios asserting false-alarm rate, per-class detection, the clean-month label and
  shared-event cases.

Behaviour changes to know about: single records between |z| 2 and 3.5 are no longer
reported unless a CUSUM alarm supports them; R3/R4/R5/R7 guardrails are relative;
`review_cases` gains `case_scope`, `vehicle`, `societies_affected`, `pct_flagged`;
flagged records gain `milk_class`, `milk_class_source`, `evidence_basis`;
recurring indicators gain `records_in_period` and `chance_probability`.

## 0.1.0

Initial alpha (`screening-v1-safety`).
