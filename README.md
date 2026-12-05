# Milk Quality Screening

An open-source, evidence-aware screening engine for dairy collection data. It
turns routine milk composition reports into reproducible statistical signals,
review queues, and auditable quality-control reports.

> [!IMPORTANT]
> This project identifies **statistical screening patterns** that can prioritize
> human review and confirmatory testing. It does not identify specific
> adulterants, establish intent, or prove fraud from routine collection data.

## Project status

The project is an alpha-quality screening engine with a tested analysis core,
PDF reporting, local SQLite output, and an optional Supabase persistence path.
Repository tests and examples use synthetic identities; no customer or
production data is included.

## Quick start

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[reporting]"
milk-quality-demo
```

The command creates deterministic synthetic Excel workbooks, analyzes four
months in chronological order, detects one controlled screening event, and
writes all outputs to `demo-output/`.

```json
{
  "synthetic": true,
  "periods_processed": 4,
  "records_processed": 1200,
  "latest_mode": "detection",
  "latest_screening_records": 1
}
```

Read the [demo walkthrough](docs/demo.md) for the generated scenario, output
files, reproducibility contract, and safety boundaries.

For contributor tooling and the full test suite:

```bash
pip install -e ".[reporting,dev]"
pytest
ruff check .
```

## Using your own reports

Run the local screening CLI against a directory of `.xls` or `.xlsx` collection reports:

```bash
milk-quality-screen --source-dir data/input --db data/screening.db
```

Validate one workbook before processing it. The command emits a versioned
schema fingerprint, accepted/rejected counts, and row-level rejection reasons;
screening stops rather than silently dropping invalid data rows.

```bash
milk-quality-validate "data/input/Facility milk collection for the month of April 2026.xlsx" \
  --output validation-report.json
```

Each reportable signal opens a durable local review case. Shared patterns
(a common-mode shift, a facility cluster, or societies moving together on one
vehicle) open facility- and route-level cases (`case_scope` `FACILITY` or
`ROUTE` in `review_cases`) alongside the individual records; none is suppressed. Track the human
workflow and link the controlled resample or laboratory disposition:

```bash
milk-quality-cases --db data/screening.db list --status OPEN
milk-quality-cases --db data/screening.db update CASE_ID \
  --status LAB_PENDING --confirmation-reference "COC-2026-0042"
```

Re-running an already completed period leaves it unchanged. New periods use
persisted prior monthly statistics for their baseline; SQLite remains a local
single-user workflow, not a multi-center hosted deployment.

Render a previously generated canonical analysis bundle:

```bash
milk-quality-report analysis_bundle.json --output report.pdf
```

The accepted workbook layouts and analytical boundaries are documented in
[Methodology](docs/methodology.md).

## Farmer-level screening (v2 core)

The `farmer_screening` package screens individual farmers from routine AMCU
records (fat, SNF, CLR, volume per farmer per shift): walk-forward per-farmer
baselines, EWMA/CUSUM, a society-wide-shift check, capped daily alert lists with
plain-language reasons and a re-test or lab-sample action, and a synthetic
evaluation against fixed-threshold rules. See
[docs/farmer-screening.md](docs/farmer-screening.md). All reported numbers are
synthetic.

```bash
pip install -e ".[reporting,ml]"
farmer-screening-eval --out-dir eval/        # synthetic evaluation: CSV + markdown + PNG
farmer-screening-run collection.csv          # validate a CSV/Excel export and write alerts
```

## Grounded reports (optional LLM)

`milk-quality-report --bundle bundle.json --type monthly|case|farmer|manager --lang en|hi|gu --provider
template|anthropic|openai-compatible` writes Markdown/PDF reports where every digit is substituted from a
code-built fact table (or a caller-supplied slot) and the model (optional) only writes prose that a validator checks. Free-text
fields (alert messages, resolutions, notes) are never rendered or sent to a model; only controlled codes and screened values are. See
[docs/reports.md](docs/reports.md) (including data residency for hosted vs local models).

## Decision layer (experimental)

`decision_layer` is an optional "System One" layer above the engines: given a case an engine has already flagged, it answers typed questions
(priority 1-5, re-test / lab sample / monitor, and triage of English, Hindi and Gujarati messages) with probabilities and a confidence, using an
on-premises Laya model by default, an optional GPU model, an optional cloud API (off by default, data would leave the union's servers) or a
deterministic rule fallback. It is built so the final priority and action never exceed the engine's own (it can lower them, within limits, or route to a human), it has no
reject or penalty action, and every decision is audited.
See [docs/decision-layer.md](docs/decision-layer.md); `decision-layer-eval` runs experiment M7 on synthetic data.

## Phone-photo vision (optional)

`vision/` reads photos of AMCU receipt slips, register pages, lab printouts and sample labels, and rapid-test strips, into
**proposed** typed fields with confidence and review flags for a person to confirm (`vision-extract`, `vision-synth`, `vision-eval`,
`vision-calibrate`; API `POST /v1/extractions`; PWA "Scan slip"). Install with `pip install -e ".[vision]"` (CPU RapidOCR on
Python < 3.13) or `".[vision-mirage]"` for Cactus Mirage. See [docs/vision.md](docs/vision.md).

## AI components and their validation status

The AI layers are optional and sit around the statistical engines (see [docs/architecture.md](docs/architecture.md)). Treat every
result below as engineering evidence, not field validation.

| Component | What was actually run | Status |
| --- | --- | --- |
| Statistical engines (`pipeline.py`, `farmer_screening`) | Synthetic benchmarks and unit tests | Not validated on prospective field data |
| Decision layer (`decision_layer/`, experiment M7) | Real Laya 0.5.12 zero-shot on CPU, rule backend, synthetic alerts only | Real Laya zero-shot did **not** beat ranking by the engine score (it escalated every case); the rule backend did not either. PPLX and Jev adapters were not run. Keep the default `rule` backend; fine-tuning and a real-data M7 are open |
| Vision OCR (`vision/`) | Cactus Mirage and RapidOCR both ran on synthetic and sample images | Synthetic images only; real slip/register accuracy unmeasured; Mirage reads Latin script only (Hindi/Gujarati not covered) |
| Rapid-test strip reader (`vision/strips`) | Synthetic strips | Bundled kit thresholds are uncalibrated placeholders; they need calibration against the lab in M3 (`vision-calibrate`) before any use |
| LLM report writer (`reports/`) | Anthropic and OpenAI-compatible providers exercised with fakes only; template provider and validator run for real | No live model output reviewed; Hindi/Gujarati need native-speaker review |

## Capabilities

- Parses two common Excel milk-collection report layouts into a canonical schema.
- Establishes facility- and producer-level seasonal baselines.
- Generates explainable composition and volume screening signals.
- Preserves methodology version, input provenance, and analysis audit trails.
- Produces PDF reports and machine-readable analysis bundles.
- Supports local SQLite execution and optional Supabase persistence.
- Rejects unsupported or malformed workbooks with a schema fingerprint and
  row-level diagnostics instead of silent record loss.
- Preserves local historical baselines across incremental runs and creates
  idempotent reporting-period records.
- Surfaces recurring screening patterns and durable review cases for resample
  and confirmatory-test follow-up.
- Controls false alarms with per-society CUSUM and large-deviation evidence, and
  uses milk-class-aware guardrails relative to each society's own baseline
  (optional `Milk Class` column: cow, mixed or buffalo; inferred when absent).
- Treats SNF and CLR as one piece of evidence (composite low/high solids-density
  rules, with optional measurement provenance), removes the facility-shift
  common-mode movement before testing, and reports systemic, facility and
  vehicle-cluster patterns as review cases instead of suppressing records.

## Known limitations

- This is statistical process control, not a learned model, and it screens
  society-level records: one farmer's dilution inside a pooled society record is
  averaged away.
- On synthetic realistic-noise data (24 societies, 10 seeds) the engine flags
  0.013% of clean records and detects at least 94% of 10% water dilution in cow,
  mixed and buffalo societies, but only about 2 to 15% of 5% dilution and
  about 2 to 5% of "balanced" adulteration that restores CLR. Reproduce with
  `python tests/realistic_noise.py --seeds 10` (and `--shared` for common-mode
  and route-cluster behaviour). These numbers are synthetic and unvalidated on
  field data; see [Methodology](docs/methodology.md).
- Guardrail defaults are per milk class and inferred from baseline fat and CLR
  when no class is supplied; supply the class where it is known.
- SNF is often formula-derived from CLR and fat, so SNF and CLR are treated as
  one piece of evidence and do not escalate each other. Which one is derived is
  assumed (`snf_derived`) unless the workbook has a `Solids Provenance` column.
- Common-mode removal needs at least 6 active societies per facility shift. A
  shift in more than half the societies is removed and reported as a systemic
  case only, and a vehicle cluster of 2 societies at 5% dilution is reported
  about one time in six. Detection of 5% water is lower than in v2 (a cost of
  the stricter R6 and of removing shift offsets); see the methodology.
- Hosted multi-tenant use is not ready; see the
  [hosted deployment boundary](docs/hosted-deployment.md).

## Changelog

See [CHANGELOG.md](CHANGELOG.md). Version 0.4.0 adds the optional grounded report writer,
decision layer and phone-photo vision (see below); methodology is unchanged. Version 0.3.0 (methodology
`screening-v3-composite`) merges the duplicate SNF/CLR rules, removes the
facility-shift common mode before testing, and reports route and facility
clusters instead of suppressing them. Version 0.2.0 (`screening-v2-controlled`)
fixed the clean-month "insufficient history" label, milk-class-dependent
guardrails, false-alarm load, and hidden coordinated events.

## Why this project exists

Milk collection operations often have composition data but lack a reproducible
way to decide which records deserve additional review. This project bridges
that gap while keeping the analytical boundary explicit: statistical signals
are triage evidence, not laboratory confirmation.

## Safety and privacy

- Never upload customer workbooks, databases, reports, or identifiers.
- Use synthetic or explicitly licensed data in issues and pull requests.
- Do not use screening output as the sole basis for adverse action.
- Confirm material findings with an appropriate validated reference method.

See [SECURITY.md](SECURITY.md) for private vulnerability reporting and
[CONTRIBUTING.md](CONTRIBUTING.md) for contribution requirements.

## Documentation

- [Architecture](docs/architecture.md) — components, data flow, boundaries, and deployment model
- [Demo walkthrough](docs/demo.md) — deterministic synthetic scenario and generated artifacts
- [Methodology](docs/methodology.md) — rules, baseline policy, intended use, and limitations
- [Validation experiments](docs/experiments.md) — detection benchmark, lab-record retrospective, analyser drift
- [Field-pilot guide](docs/field-pilot.md) — prospective validation and evidence requirements
- [Grounded reports](docs/reports.md) — fact table, validator, providers, data residency
- [Decision layer](docs/decision-layer.md) — System One layer, safety policy, experiment M7
- [Phone-photo vision](docs/vision.md) — slip/register/lab/label extraction, rapid-test strip reader, Cactus Mirage and CPU backends, synthetic evaluation
- [Hosted deployment boundary](docs/hosted-deployment.md) — multi-tenant security prerequisites
- [Contributing](CONTRIBUTING.md) — contributor workflow and privacy requirements
- [Security](SECURITY.md) — vulnerability reporting and deployment responsibilities

## Roadmap

1. Add versioned public schemas and configurable input adapters.
2. Add prospective validation tooling and reference-test labels.
3. Build a seeded dashboard and multi-tenant API behind the stable core.
4. Publish a field-pilot guide, demo video, and tagged release after external validation.

## License

Released under the [MIT License](LICENSE).
