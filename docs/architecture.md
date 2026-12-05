# Architecture

## Goals

Milk Quality Screening converts monthly dairy collection workbooks into
reproducible screening evidence. The design prioritizes traceability, neutral
language, privacy, and the ability to replace storage or presentation layers
without rewriting analytical rules.

The current alpha is intentionally a compact Python application. Its canonical
analysis bundle is the boundary between computation, reporting, and storage.

## System flow

```mermaid
flowchart LR
    A["Excel collection reports"] --> B["Parser and normalizer"]
    B --> C["Canonical collection records"]
    C --> D["Monthly statistics"]
    H["Historical monthly statistics"] --> E["Seasonal baseline builder"]
    D --> E
    C --> F["Screening rules"]
    E --> F
    F --> G["Analysis bundle"]
    G --> I["PDF report"]
    G --> J["SQLite output"]
    G --> K["Optional Supabase adapter"]
    L["Deterministic synthetic generator"] --> A
```

## AI layers (optional)

Three optional packages sit around the statistical engines. None of them changes the engines, the methodology id
(`screening-v3-composite`) or the canonical bundle; each can be removed without affecting detection.

```mermaid
flowchart LR
    P["Phone photos: slip, register, lab printout, label, rapid-test strip"] --> V["vision/ (OCR + strip reader)"]
    V -->|"proposed fields, human confirms"| R["Collection records (PWA / API)"]
    R --> E["Statistical engines: pipeline.py, farmer_screening"]
    E --> A["Alerts and review cases"]
    A --> D["decision_layer/ (priority, next action, triage; built so its final priority/action never exceed the engine's; it lowers within limits or routes to a human)"]
    D --> AU["Hash-chained audit log"]
    A --> W["reports/ (grounded report writer)"]
    D --> W
    E --> B["Analysis bundle"] --> W
    W --> O["Markdown / PDF reports"]
```

1. **Statistical engines first.** `pipeline.py` and `farmer_screening` detect and score. Everything downstream consumes their output.
2. **Vision feeds data in.** `vision/` turns photos into typed field proposals with confidence and review flags. A person confirms before
   anything becomes a record, and strip readings are stored next to (never over) the human result (`rapid_tests.strip_reading`, API
   migration 2). It sits upstream of the engines and only supplies candidate inputs.
3. **Decision layer above the engines.** `decision_layer/` receives an identifier-free state for an alert the engine already raised and may
   lower its priority/action (capped, confidence-gated) or route it to a human; by construction (explicit check in code, tested) its final priority/action never exceed the engine's, and it has no penalise or reject action. API hook:
   `DCS_DECISION_BACKEND`, result in `details.decision_layer` and `decision` on alerts. Every decision is audited.
4. **Reports last.** `reports/` writes prose over a code-built fact table (every digit is a `{{fact:ID}}` or caller-slot substitution; free text is never rendered) and validates it. Proper nouns without digits are not checked.
   With the default `template` provider no model is involved. It reads the bundle and, optionally, the decision output.
5. **API integration.** `apps/api` exposes `/v1/reports/*`, `/v1/extractions`, the alert `decision` field and the rapid-test `read_strip`
   option. Each loads its package lazily and degrades (503, hook disabled with a warning, or `DCS_VISION=0`) when the package is absent,
   which is the case inside the Docker image that only contains `apps/`. Schema migrations are ordered (1 baseline, 2 `strip_reading`).

Statuses of each component's validation are in the README table "AI components and their validation status".

## Components

### Analysis engine

`pipeline.py` owns parsing, normalization, monthly aggregation, historical
baseline construction, common-mode removal, screening rules, confidence
adjustments, shared-pattern (systemic, facility, route) cases, summaries, and canonical bundle generation.

Its main programmatic entry point is `analyze_month(month_df,
historical_month_stats)`. Inputs and intermediate values are pandas data frames;
the returned bundle is JSON-serializable.

### Report renderer

`build_report.py` consumes only the canonical bundle. It does not read raw
workbooks or recompute screening decisions. This separation prevents report
formatting changes from silently changing analytical outcomes.

### Local persistence

`run_pipeline` writes derived tables to SQLite. The database preserves completed
facility-periods and their historical monthly statistics, so an incremental run
uses earlier persisted periods and leaves an already completed period unchanged.
It remains a local single-user workflow; the database is an output and is
excluded from version control. Raw workbooks are never part of the repository.

### Hosted persistence adapter

`supabase_pipeline.py` persists compact monthly statistics, baselines,
screening records, summaries, audit rows, and the canonical bundle through the
Supabase REST API. Credentials come from environment variables and must remain
server-side.

The hosted adapter is optional. The analysis engine and report renderer do not
require Supabase.

### Synthetic demonstration

`synthetic_data.py` generates four chronological `.xlsx` workbooks from a fixed
seed. `demo.py` passes those files through the public parser and local pipeline,
then writes the SQLite database, latest analysis bundle, summary, and PDF report.
The demo does not bypass or mock analytical behavior.

## Canonical data flow

1. `parse_filename` extracts facility and reporting period from a workbook name.
2. `inspect_collection_frame` validates a versioned supported layout, emits a
   schema fingerprint and row-level diagnostics, then `normalize_collection_frame`
   accepts only a fully valid workbook.
3. `compute_society_month_stats` creates compact historical summaries.
4. `build_baselines_from_month_stats` uses only periods before the target month.
5. `prepare_records` removes the per-facility-shift common-mode shift; `apply_rules` produces neutral screening signals.
6. Confidence adjusts review priority; `build_shared_event_cases` reports common-mode, facility-cluster and route-cluster patterns without suppressing records.
7. `build_analysis_bundle` records methodology, provenance, results, and actions.
8. Local persistence creates durable review cases for reportable signals.
9. Output adapters consume the bundle without changing the result.

## Key invariants

- No future period may contribute to a target period's baseline.
- Screening categories never identify a substance, intent, or fraud.
- Insufficient history produces calibration mode rather than invented certainty.
- The deprecated repeated-spike rule remains disabled and always emits zero.
- Raw workbooks, databases, generated reports, and credentials remain untracked.
- Report generation consumes derived data only.

## Trust boundaries

| Boundary | Required control |
|---|---|
| Workbook to parser | Validate required columns and numeric coercion; reject unusable schemas |
| Engine to report | Consume the versioned bundle; do not recompute decisions |
| Engine to persistence | Persist only expected derived fields and sanitize missing values |
| Server to Supabase | Keep privileged keys server-side and apply least privilege |
| Repository to contributors | Synthetic or explicitly redistributable fixtures only |

## Current limitations

- Source modules remain flat while the public API stabilizes.
- Input schema detection supports two known layouts and lacks a formal schema registry.
- The local workbook contract supports two layouts; additional vendor exports
  still require a reviewed adapter.
- Supabase requests are synchronous and use a privileged server-side credential.
- There is no user authentication, tenant isolation, job queue, or hosted API yet.
- The compatibility schema still contains legacy field names such as `diagnosis`
  and `confidence`; their values now contain neutral screening categories and
  priorities and are explicitly marked deprecated in the bundle.

## Evolution path

The next architectural boundary is an installable `src/` package with explicit
domain, ingestion, application, and adapter modules. Hosted deployment should
then add an authenticated API, queue-backed workers, private object storage,
PostgreSQL row-level isolation, idempotency keys, and immutable run provenance.
Those additions should preserve the canonical bundle contract and keep the
screening engine independent from infrastructure providers.
