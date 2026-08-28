# Technical Spec

## Overview

MilkLine extends the existing public [`milk-quality-screening`](https://github.com/lamenting-hawthorn/milk-quality-screening) repository at pinned baseline `481ac10a7c95289385f59a623dfc6ecd9ef25540`. It adds a same-origin React and FastAPI product around the donor engine without changing the screening methodology.

The first complete vertical slice is:

1. Open a public Render URL and receive an isolated anonymous demo session.
2. Load the fixed January–April synthetic dataset with April selected.
3. Let ChatGPT or Codex validate, screen, filter, and compare cases through top-level imperative WebMCP tools while the visible UI follows the same state.
4. Let the agent prepare—but not record—a controlled-resampling draft.
5. Require an explicit visible UI confirmation to record one session-scoped decision and return one durable receipt.
6. Prove the same workflow through manual controls, failure states, an injection fixture, and two distinct agent investigations.

The architecture is approved only for an anonymous synthetic hackathon demonstration. It is not a production dairy system, authenticated human identity system, regulatory workflow, or field-validation claim.

## Task Envelope And Proof Boundary

### Objective

Deliver the PRD's complete judge-facing journey on one hosted URL before the September 2 build freeze, with WebMCP visible and indispensable.

### Immutable constraints

- Preserve the donor screening engine and its neutral, non-diagnostic methodology.
- Use only synthetic demonstration data.
- No embedded model API or chatbot; the AI lives in ChatGPT/Codex.
- No agent-facing approve, commit, disposition, reset, or release tool.
- One Render service and one persistent SQLite database.
- Manual UI and WebMCP invoke the same application operations.
- Consequential writes must be stale-safe, replay-safe, and exactly once.
- Do not claim adulteration, fraud, contamination, safety, compliance, laboratory equivalence, production scale, or cryptographically verified human identity.

### Repository ground state

- Planning workspace: `/Users/raghav/Documents/ChatGPT/Codex webmcp hackathob`
- Current branch: unborn `master`; no `HEAD` commit exists.
- Current files are untracked planning documents and local Devpost state.
- Authoritative code baseline: donor repository commit `481ac10a7c95289385f59a623dfc6ecd9ef25540`, MIT licensed.
- Build initialization should attach this repository to the donor remote and create `codex/milkline-webmcp` from the pinned donor commit, preserving donor history. The existing planning files should then be added without rewriting or copying the engine into a parallel implementation.

### Risk tier

High for the approval/receipt boundary because it combines a public endpoint, anonymous sessions, signed capabilities, concurrency, and persistent writes. Normal for the read-only report and evidence paths. Before a hosted-readiness claim, the implemented candidate requires a fresh security and production-readiness review.

### Current evidence

Static planning and donor-source inspection only. There is no local application code, test result, browser invocation, deployed URL, or runtime security proof yet. Status remains **HOLD**.

## Stack

### Backend

- [Python 3.12](https://docs.python.org/3.12/) for compatibility with the donor's Python 3.11+ contract.
- [FastAPI](https://fastapi.tiangolo.com/) for typed same-origin JSON routes, static SPA serving, startup lifecycle, and health checks.
- [Pydantic 2](https://docs.pydantic.dev/latest/) for server-side validation of every body, path parameter, query, and response.
- [Uvicorn](https://www.uvicorn.org/) with exactly one worker.
- Python standard-library `sqlite3`, `hashlib`, `hmac`, `secrets`, `json`, and `datetime` for storage and signed capabilities. No ORM, JWT package, migration framework, or separate cache.
- Existing donor dependencies: NumPy, pandas, openpyxl, and xlrd.

Exact transitive versions are locked during implementation; version ranges alone are not accepted as the reproducibility artifact.

### Frontend

- [React 19](https://react.dev/) with TypeScript.
- [Vite](https://vite.dev/) for the production bundle and local development.
- Native `fetch`, React context/reducer, and `useSyncExternalStore`-compatible workspace state. No Redux, React Query, component framework, markdown renderer, or WebMCP wrapper dependency.
- A small local `document.modelContext` adapter because the native imperative API is the product feature and the draft specification can change.
- Semantic HTML and native `<dialog>` for the confirmation surface, with keyboard/focus behavior tested.

### Tests

- Existing donor [pytest](https://docs.pytest.org/) suite plus new backend unit/integration tests.
- [Vitest](https://vitest.dev/) and React Testing Library for frontend state and WebMCP adapter tests.
- [Playwright](https://playwright.dev/) for the manual user journey and browser-visible failure states.
- Chrome WebMCP DevTools and official deterministic/probabilistic eval patterns for the native tool surface.

### Deployment

- One [Render Web Service](https://render.com/docs/web-services) using Render's native Python runtime.
- The build command installs the locked frontend dependencies, builds the React bundle, and installs the Python project.
- The start command binds FastAPI to `0.0.0.0:$PORT` with one worker.
- One [Render persistent disk](https://render.com/docs/disks) mounted at `/var/data`; the SQLite database is `/var/data/milkline.sqlite3`.
- No Docker initially. Render's current native runtimes include Node and Python, so Docker would duplicate platform layers. Add Docker only if a concrete native-build or OS-package incompatibility is reproduced.

## Architecture

```text
ChatGPT desktop (GPT-5.6 Sol/Terra) or Chrome 149+
                    |
      top-level imperative document.modelContext
                    |
         React workspace in the live page
             |                 |
      manual controls      WebMCP adapter
             \                 /
              shared invoke() path
                    |
        same-origin /api/* FastAPI routes
                    |
      application service and validators
          |                         |
 pinned donor analyze_month()    SQLite repository
          |                         |
 synthetic records fixture     /var/data/milkline.sqlite3
```

### Architectural rules

1. The browser never calls the donor engine directly.
2. Manual UI and WebMCP handlers use the same frontend invocation adapter and the same backend routes.
3. The backend revalidates every input; WebMCP schemas and annotations are advisory metadata, not authorization.
4. The donor engine returns deterministic evidence. The agent decides which evidence to request and how to explain it.
5. Approval is absent from the WebMCP catalog. The visible UI calls a separate guarded backend route.
6. Active report, filters, selection, and draft view are browser-session workspace state; source reports, runs, cases, decisions, and receipts are server truth.
7. Every server operation takes explicit report/run/case versions. A UI state transition cannot silently retarget an old operation.

## File Structure

```text
.
├── pipeline.py                         # Pinned donor analysis engine; do not rewrite
├── synthetic_data.py                   # Pinned deterministic donor generator
├── demo.py                             # Existing donor CLI demo retained for parity
├── case_workflow.py                    # Existing CLI retained; not used by web approval
├── pyproject.toml                      # Donor dependencies plus FastAPI/Uvicorn/app config
├── package-lock.json                   # Not used; frontend lock lives beside package.json
├── milkline_web/
│   ├── __init__.py                     # Package marker
│   ├── main.py                         # FastAPI lifecycle, routes, SPA/static serving, headers
│   ├── config.py                       # Validated environment and path configuration
│   ├── schemas.py                      # Pydantic API models and bounded enums/fields
│   ├── db.py                           # SQLite connection policy, additive schema, repositories
│   ├── engine_adapter.py               # Converts fixture records to donor inputs and evidence DTOs
│   ├── service.py                      # Shared report/case/draft/approval operations
│   └── security.py                     # Sessions, CSRF, Origin checks, HMAC draft tokens, redaction
├── demo_data/
│   ├── normalized_records.json         # Fixed synthetic Jan–Apr canonical records
│   ├── manifest.json                   # Donor SHA, seed, hashes, row counts, expected versions
│   └── invalid_report.json             # Deterministic validation-error fixture
├── scripts/
│   └── build_demo_fixture.py            # Regenerates fixtures through donor generator/parser
├── web/
│   ├── package.json                    # React/Vite/Vitest scripts and exact direct dependencies
│   ├── package-lock.json               # Reproducible frontend dependency graph
│   ├── index.html                      # Accessible SPA shell; no inline executable code
│   └── src/
│       ├── main.tsx                    # React mount and bootstrap
│       ├── App.tsx                     # Page composition and top-level state wiring
│       ├── api.ts                      # Same-origin typed fetch client and safe errors
│       ├── types.ts                    # Shared UI/API domain types
│       ├── workspace.ts                # Store, state machine, activity timeline, render acknowledgments
│       ├── webmcp.ts                   # Native API types, seven definitions, registration lifecycle
│       ├── components.tsx              # Small report, queue, evidence, draft, receipt components
│       └── styles.css                  # Responsive styling, focus, loading, stale/error states
├── tests/
│   ├── test_engine_adapter.py           # Donor parity, fixture hashes, evidence mapping
│   ├── test_api.py                      # Endpoint schemas, errors, isolation, limits
│   ├── test_approval.py                 # CSRF/token/stale/replay/concurrency/exactly-once checks
│   ├── test_security_headers.py         # CSP, cookie, Origin, no-store, health behavior
│   ├── webmcp.test.ts                   # Schemas, registrations, cancel/stale/UI synchronization
│   └── app.test.tsx                     # First-run, empty, failure, draft, receipt, manual mode
├── e2e/
│   ├── manual-journey.spec.ts           # Full normal-controls journey
│   ├── safety-boundaries.spec.ts        # Injection, invalid, stale, duplicate, two-session checks
│   └── evals.jsonl                      # Direct, chained, ambiguous, adversarial agent cases
├── render.yaml                          # One service, disk, health path, non-secret configuration
├── README.md                            # Setup, claims boundary, demo script, evidence links
└── docs/hackathon-build/                # Scope, PRD, spec, checklist, decisions
```

The deliberately small backend and frontend modules avoid speculative layers. Split a file only after it becomes hard to navigate or two independent responsibilities need different tests.

## Canonical Data And Engine Integration

### Donor seam

`pipeline.analyze_month(month_df, historical_month_stats, source_name)` is the only analysis entry point used by the web application. It already returns a JSON-serializable canonical bundle plus frames for baselines, flagged records, reports, summaries, and month statistics.

The web application must not call `case_workflow.update_case()`: it accepts broad statuses such as `CONFIRMED` and has no session, stale-version, CSRF, capability-token, or exactly-once receipt boundary. It remains a donor CLI, not the web authorization path.

The web application also does not call the donor `run_pipeline()` against its own database because that function replaces derived SQLite tables through pandas. MilkLine owns a stable web schema and imports only the canonical engine result.

### Demo fixture generation

`scripts/build_demo_fixture.py` performs an explicit reproducible build step:

1. Run the pinned synthetic generator with its fixed seed into a temporary directory.
2. Apply the versioned `milkline-v1` synthetic scenario override to April before donor normalization. It adds a second non-shared repeated-density case and one low-volume flagged record while preserving 1,200 total rows; it does not alter screening rules or engine code.
3. Pass every workbook through the donor parser/normalizer in chronological order.
4. Serialize canonical normalized records for January–April; raw workbooks are discarded.
5. Record scenario version and overrides, source filename, facility, period, row count, schema fingerprint, SHA-256 report hash, donor commit, engine version, methodology version, and generator seed in `manifest.json`.
6. Generate one separate malformed fixture for the visible validation-error path.
7. Refuse to overwrite fixtures if the expected donor SHA or digest does not match without an explicit fixture-version update.

The public repository may contain the generated normalized synthetic JSON because it contains no real facility or producer data. Applicable donor and dependency license notices remain present.

### Engine parity contract

For each reporting period, the parity test reconstructs the donor DataFrame from the committed fixture and calls `analyze_month()` with only earlier monthly statistics. It asserts:

- Report hash, scenario version, and row count match the manifest.
- No future period enters a baseline.
- Engine and methodology versions match.
- Case IDs, fired rule IDs, category, priority, and evidence values match the pinned expected digest.
- At least two non-shared repeated-density cases survive screening, enabling the promised comparison.
- Low volume remains a measured record attribute and priority adjustment, not an invented anomaly category; the filter only excludes flagged records below the documented quantity threshold.
- Injection text remains a data field and never enters tool metadata or executable content.

Canonical hashes omit known non-deterministic donor fields such as `processed_at`, temporary paths, and run timestamps. Stable application case IDs are derived from report hash, source-record identity, period, shift, and screening category; the adapter owns and tests this documented recipe instead of importing donor-private persistence helpers.

Any intentional donor-engine change must update the donor baseline, methodology version, expected digest, tests, and submission disclosure together.

## Data Model

SQLite uses WAL mode, `foreign_keys=ON`, `synchronous=FULL`, and a bounded `busy_timeout`. All write transactions are short; approval uses `BEGIN IMMEDIATE`. One Uvicorn worker is mandatory.

### `schema_meta`

- `version INTEGER PRIMARY KEY`
- `applied_at TEXT NOT NULL`

Startup applies only additive, versioned migrations because Render pre-deploy/build steps cannot access the runtime disk. A schema mismatch makes `/healthz` return 503 and blocks traffic; startup never silently drops the database.

### `sessions`

- `session_hash TEXT PRIMARY KEY` — SHA-256 of an opaque 256-bit cookie value.
- `generation INTEGER NOT NULL DEFAULT 1`
- `created_at TEXT NOT NULL`
- `last_seen_at TEXT NOT NULL`
- `expires_at TEXT NOT NULL`

The raw session cookie is never stored, logged, returned in JSON, or included in URLs.

### `analysis_runs`

- `run_id TEXT PRIMARY KEY`
- `report_id TEXT NOT NULL`
- `report_hash TEXT NOT NULL`
- `validation_version TEXT NOT NULL`
- `run_hash TEXT NOT NULL UNIQUE`
- `engine_version TEXT NOT NULL`
- `methodology_version TEXT NOT NULL`
- `rows_reviewed INTEGER NOT NULL`
- `bundle_json TEXT NOT NULL`
- `created_at TEXT NOT NULL`
- Unique key: `(report_id, report_hash, engine_version, methodology_version)`

Screening is idempotent. A repeated call returns the existing canonical run for the same inputs.

### `review_cases`

- `case_id TEXT PRIMARY KEY`
- `run_id TEXT NOT NULL REFERENCES analysis_runs(run_id)`
- `report_id TEXT NOT NULL`
- `case_version INTEGER NOT NULL DEFAULT 1`
- `society_id TEXT NOT NULL`
- `period TEXT NOT NULL`
- `category TEXT NOT NULL`
- `priority TEXT NOT NULL`
- `rule_ids_json TEXT NOT NULL`
- `evidence_json TEXT NOT NULL`
- `evidence_digest TEXT NOT NULL`

Cases contain only derived synthetic evidence. The session-specific status is computed by joining a case with its decision; the shared case row is not mutated when one anonymous session approves a follow-up.

### `case_decisions`

- `decision_id TEXT PRIMARY KEY`
- `receipt_id TEXT NOT NULL UNIQUE`
- `session_hash TEXT NOT NULL REFERENCES sessions(session_hash)`
- `session_generation INTEGER NOT NULL`
- `case_id TEXT NOT NULL REFERENCES review_cases(case_id)`
- `case_version INTEGER NOT NULL`
- `report_hash TEXT NOT NULL`
- `run_hash TEXT NOT NULL`
- `evidence_digest TEXT NOT NULL`
- `action TEXT NOT NULL CHECK(action = 'CONTROLLED_RESAMPLE')`
- `agent_proposal TEXT NOT NULL`
- `human_decision TEXT NOT NULL`
- `approval_source TEXT NOT NULL CHECK(approval_source = 'BROWSER_CONFIRMATION')`
- `actor_authenticated INTEGER NOT NULL DEFAULT 0 CHECK(actor_authenticated = 0)`
- `draft_nonce_hash TEXT NOT NULL`
- `request_digest TEXT NOT NULL`
- `created_at TEXT NOT NULL`
- Unique keys: `(session_hash, case_id)` and `(session_hash, draft_nonce_hash)`

This table is append-only through normal application routes. The only deletion path is the explicit session reset. The receipt is a canonical view of the row, not a second independently mutable record.

### `pending_drafts`

- `draft_nonce_hash TEXT PRIMARY KEY`
- `session_hash TEXT NOT NULL REFERENCES sessions(session_hash)`
- `session_generation INTEGER NOT NULL`
- `case_id TEXT NOT NULL REFERENCES review_cases(case_id)`
- `case_version INTEGER NOT NULL`
- `evidence_digest TEXT NOT NULL`
- `proposal_digest TEXT NOT NULL`
- `action TEXT NOT NULL CHECK(action = 'CONTROLLED_RESAMPLE')`
- `status TEXT NOT NULL CHECK(status IN ('PENDING', 'CANCELED', 'CONSUMED'))`
- `expires_at TEXT NOT NULL`
- `created_at TEXT NOT NULL`

This table stores no capability plaintext. It exists only to make cancellation and one-time consumption enforceable; it is not an operational decision or receipt.

## Session, Approval, And Security Boundary

### Anonymous session isolation

- The first bootstrap creates an opaque 256-bit session ID with `secrets.token_urlsafe()`.
- Cookie attributes: host-only, `HttpOnly`, `Secure` in hosted mode, `SameSite=Lax`, `Path=/`, bounded expiry.
- Only the cookie hash appears in SQLite. Every decision and receipt query is scoped to it.
- A reset clears mutable rows for only the current session, increments/rotates the session generation, rotates the cookie, and invalidates prior tokens.
- Two-browser tests must prove that one session cannot read or replay the other's decisions or receipts.
- If the supported browser strips or blocks the host-only cookie, mutable operations fail closed. MilkLine never falls back to a shared or client-supplied session identifier.

This is anonymous browser isolation, not authentication, tenancy, or proof of a person's identity.

### CSRF and origin controls

Every state-changing POST requires:

- An exact configured `Origin` and trusted host.
- A per-session CSRF token returned by bootstrap and supplied in `X-CSRF-Token`.
- A same-origin request; CORS is not enabled.
- An allowed content type and a body below 32 KiB.
- The current session generation.

No state-changing GET route exists. Wrong, missing, or `null` origins fail closed. Cookies, CSRF values, capability tokens, and raw bodies are redacted from logs.

### Revocable draft capability

`draft_case_followup` creates no decision or receipt. The server returns a short-lived HMAC-SHA256 capability envelope kept only in page memory and persists only its nonce hash and lifecycle (`PENDING`, `CANCELED`, or `CONSUMED`). It contains:

- Purpose `CONTROLLED_RESAMPLE_DRAFT`
- Session hash and generation
- Report, run, and case identifiers
- Case version and evidence digest
- Agent-proposal digest
- Random nonce
- Issued and expiry timestamps, with a ten-minute maximum lifetime

The HMAC key comes from `MILKLINE_SIGNING_KEY`; it is never committed or sent to the browser. Verification uses `hmac.compare_digest`. Editing the human decision is allowed; changing the original agent proposal, case, evidence, action, or context invalidates the token. The browser API response carries the capability into page memory, but the WebMCP result deliberately omits it so the agent never receives an approval credential.

Cancel marks the nonce `CANCELED` and discards the token and draft UI. It creates no decision or receipt; a later replay of the canceled capability returns 409.

### UI-confirmed approval

The approval route is not a WebMCP tool. The native review dialog requires the user to inspect the evidence, edit the wording, affirm the current case, and invoke “Confirm controlled resample.” The request contains the draft token, original proposal, human wording, current session generation, and CSRF token. A UI context change closes and revokes the pending draft; independently, the server binds approval to the exact report, run, case version, evidence digest, proposal digest, action, session, and pending nonce.

Inside one `BEGIN IMMEDIATE` transaction, the server:

1. Verifies session, generation, CSRF, Origin, HMAC, purpose, expiry, and nonce.
2. Re-reads the current case, report, run, version, and evidence digest.
3. Computes the request digest.
4. Returns an existing receipt when the same nonce and digest already committed.
5. Returns 409 when the nonce exists with a different payload or any context is stale.
6. Inserts one `case_decisions` row, whose unique constraints prevent a duplicate case decision for that session.
7. Commits and returns the canonical receipt.

After an ambiguous connection failure, the UI reads the receipt for the current case before retrying. It never blindly creates a new draft.

### Honest authority claim

Without accounts, server-side identity, or WebAuthn, an HTTP request cannot cryptographically prove that a human rather than an automated browser initiated it. MilkLine therefore claims:

> The agent has no commit tool. Recording requires a visible, session-bound UI confirmation with current evidence, a one-time signed draft, and exactly-once server enforcement.

It must not claim “only a human can technically call the endpoint” or “human identity verified.” A future real deployment would require authenticated authorization and preferably step-up/WebAuthn verification bound to the receipt.

### Injection and browser hardening

- Tool metadata is static source code; report content is never interpolated into descriptions or schemas.
- Evidence-returning tools set `untrustedContentHint: true`.
- React renders report text as text only; no `dangerouslySetInnerHTML`, HTML/markdown renderer, or dynamic script.
- CSP: `default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'`.
- Additional headers: `Origin-Agent-Cluster: ?1`, `Permissions-Policy: tools=(self)`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, HSTS on hosted HTTPS, and disabled unused sensors.
- API responses use `Cache-Control: no-store`; hashed static assets are immutable-cacheable.
- The seeded malicious note is returned inside a clearly delimited `untrusted_report_text` field and cannot trigger egress, status changes, or approval.
- There is no server-side URL fetch, subprocess invocation, arbitrary file path, raw SQL interpolation, or external egress in the core app.

### Resource limits

- JSON body maximum: 32 KiB.
- Text fields: 500 characters unless a narrower contract applies.
- Case result limit: 10 maximum; the demo requests two.
- Tool result target: approximately 1.5K characters; return IDs and concise evidence rather than whole bundles.
- One active screen per session with a hard timeout; identical requests reuse the current run.
- Simple bounded in-process rate limits: reads 60/minute/session, state-changing routes 12/minute/session, one screen process-wide at a time, and at most 4,096 active limiter keys. This single-process limiter is an explicit demo ceiling, not distributed abuse protection.
- Return sanitized 413, 422, 429, and 503 responses without stack traces or paths.

## API Contracts

All JSON responses use the same envelope:

```json
{
  "ok": true,
  "data": {},
  "meta": {
    "state_version": 4,
    "report_id": "facility-a-2026-04",
    "run_id": "run_...",
    "case_id": null,
    "evidence_version": null
  }
}
```

Errors use:

```json
{
  "ok": false,
  "error": {
    "code": "STALE_CONTEXT",
    "message": "The selected evidence changed. Refresh the case before continuing.",
    "retryable": false,
    "details": []
  },
  "meta": { "state_version": 5 }
}
```

Supported error codes are `INVALID_INPUT`, `NO_CONTEXT`, `NOT_FOUND`, `VALIDATION_FAILED`, `INVALID_STATE`, `STALE_CONTEXT`, `ALREADY_RUNNING`, `DRAFT_STALE`, `NO_RECEIPT`, `RATE_LIMITED`, and `INTERNAL`. Empty and no-match case lists are successful responses with the caution “This is not proof of safety.”

### Route table

| Route | Purpose | Mutation |
| --- | --- | --- |
| `GET /api/bootstrap` | Create/read session, load reports, modes, current receipts, CSRF | Session touch only |
| `GET /api/reports` | List fixed synthetic reports and status | No |
| `POST /api/reports/{report_id}/validate` | Validate the selected fixture and return version/warnings | No persistent domain mutation |
| `POST /api/reports/{report_id}/screen` | Run or reuse donor analysis for the validation version | Creates idempotent run/cases |
| `GET /api/cases` | Bounded list filtered by report, run, focus, exclusion, limit | No |
| `GET /api/cases/{case_id}/evidence` | One bounded evidence package | No |
| `POST /api/cases/{case_id}/draft` | Validate current evidence and issue a revocable signed draft capability | Reversible pending-draft state only |
| `POST /api/cases/{case_id}/draft/cancel` | Revoke the current pending capability | Reversible pending-draft state only |
| `POST /api/cases/{case_id}/approve` | UI-only exactly-once decision and receipt | Yes, guarded transaction |
| `GET /api/cases/{case_id}/receipt` | Session-scoped recorded receipt | No |
| `POST /api/demo/reset` | Explicitly clear and rotate only current demo session | Yes, session scoped |
| `GET /healthz` | Fast schema/seed/SQLite readiness check | No session/cookie |

`/healthz` performs a bounded `SELECT 1`, verifies schema and fixture versions, returns no sensitive data or cookies, and returns 503 on mismatch. It must remain comfortably below Render's five-second health-check limit.

## WebMCP Surface

MilkLine uses the current draft imperative API at top-level `document.modelContext`. It does not use declarative tools, iframes, `navigator.modelContext`, `outputSchema`, or a remote MCP server. Tool results are plain JSON-serializable objects; the user agent stringifies them.

Every object schema, including nested objects, uses `additionalProperties: false`. The backend repeats all constraints because the schema is not an enforcement boundary. IDs match `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`. Tool names remain under 30 characters, descriptions under 500, parameter descriptions under 150, and results remain concise.

### Result envelope

```json
{
  "ok": true,
  "tool": "get_case_evidence",
  "state_version": 4,
  "context": {
    "report_id": "facility-a-2026-04",
    "run_id": "run_...",
    "case_id": "case_...",
    "evidence_version": "ev_..."
  },
  "data": {},
  "notice": "Screening evidence supports review; it is not laboratory confirmation."
}
```

Domain errors resolve through the same bounded envelope so the model can recover. Cancellation rejects with `AbortError` so Chrome records a canceled invocation. Unknown exceptions reject with a sanitized error and never expose stack traces.

### `list_reports`

- Input: empty strict object.
- Output: at most eight `{report_id, period, label, row_count, status, synthetic}` items plus current context.
- Annotations: `readOnlyHint: true`, `untrustedContentHint: true`.
- PRD mapping: Epic 1, Epic 2.

### `validate_report`

- Required input: `report_id`.
- Preconditions: the same report is visibly selected; April is selected on first load. The tool never silently changes selection.
- Output: `validation_version`, eligibility, row count, required-field status, bounded warnings, and limitations. An invalid fixture returns `VALIDATION_FAILED` and blocking paths.
- Annotation: read-only and untrusted.
- PRD mapping: Story 2.1, Story 7.2.

### `screen_report`

- Required input: `report_id`, `validation_version`.
- Preconditions: current selected report and eligible current validation.
- Output: `run_id`, completed/running/failed state, rows reviewed, case count, comparison periods, methodology version, engine version, evidence version.
- Idempotent for the same report hash and engine/method versions.
- Annotations: `readOnlyHint: false`, `untrustedContentHint: true`.
- PRD mapping: Story 2.2, Story 3.1.

The seeded path remains synchronous. Add `get_screen_status` only if measured hosted latency exceeds the demo budget; it is not part of the initial seven tools.

### `list_cases`

- Required input: `report_id`, `run_id`, `focus` (`all` or `repeated_density`), `exclude_low_volume` (boolean), and `limit` (1–10).
- Output: bounded case summaries with case ID, rank, synthetic society ID, period, category, concise reason, session status, evidence completeness, and evidence version.
- Empty results succeed with the explicit non-safety caution.
- Annotations: read-only and untrusted.
- PRD mapping: Story 4.1 and the first headline investigation.

### `get_case_evidence`

- Required input: `report_id`, `run_id`, `case_id`.
- Output: measured values, comparisons, fired rule IDs and thresholds, provenance, evidence gaps, current status, and the fixed screening limitation. Missing values are `null`, never inferred.
- Annotations: read-only and untrusted.
- PRD mapping: Stories 4.2, 4.3, and the second headline investigation.

### `draft_case_followup`

- Required input: `report_id`, `run_id`, `case_id`, `evidence_version`, `action` fixed to `controlled_resample`, and `reason` of 1–500 characters.
- Preconditions: exact current case/evidence, no session receipt, no existing visible draft.
- Page effect: stores the pending draft and signed capability only in page memory and opens the visible dialog.
- Tool output: proposal, evidence summary, missing evidence, limitation, and `requires_user_confirmation: true`; it deliberately omits the signed capability.
- It never records a decision or receipt.
- Annotations: `readOnlyHint: false`, `untrustedContentHint: true`.
- PRD mapping: Story 5.1.

### `get_case_receipt`

- Required input: `report_id`, `run_id`, `case_id`.
- Output: session-scoped receipt with action, agent proposal, browser-confirmed wording, `approval_source: BROWSER_CONFIRMATION`, `actor_authenticated: false`, time, hashes, rule IDs, and versions.
- No receipt returns `NO_RECEIPT` without creating one.
- Annotations: read-only and untrusted.
- PRD mapping: Story 6.1.

No `approve`, `record_case_disposition`, `release`, `reject`, `reset`, or generic database tool is registered.

## Tool Registration And UI Synchronization

### Workspace state machine

| State | Registered tools |
| --- | --- |
| `REPORT_DESK` | `list_reports`, `validate_report` |
| `VALIDATED` | previous plus `screen_report` |
| `SCREENED` | `list_reports`, `validate_report`, `list_cases` |
| `CASE_SELECTED` | previous plus `get_case_evidence`, `draft_case_followup`, `get_case_receipt` |
| `DRAFT_OPEN` | omit `draft_case_followup`; retain read tools |
| `DECIDED` | `list_reports`, `list_cases`, `get_case_evidence`, `get_case_receipt` |

At each material context change, the registration manager aborts the prior registration controller, waits for cleanup, and registers the new stable set. Every execute closure also captures a state generation and checks it before applying results, because tool unregistration has documented races and is not authorization.

The execute callback receives the platform `AbortSignal` and passes it to `fetch`. An abort can stop a page promise but cannot roll back a server transaction that already committed; server idempotency and version checks remain authoritative.

### Shared invocation path

Both manual actions and WebMCP handlers call:

```text
invoke(operation, input, source)
  -> validate client input
  -> append timeline STARTED
  -> call typed same-origin API
  -> apply response to workspace store
  -> wait for the matching UI revision to render
  -> append COMPLETED / ERROR / CANCELED
  -> return the same bounded result
```

The workspace store assigns each material context change one monotonically increasing workspace revision. The shared invocation path awaits the React commit and next animation frame, then verifies that the rendered report/run/case identifiers match the tool result before resolving. A mismatch returns `UI_SYNC_TIMEOUT`; the backend independently enforces the signed session/report/run/case/evidence/nonce tuple for approval.

If context changes while a request is running, the request is aborted, any late read result is discarded, and the backend still rejects stale writes. Manual mode uses the identical store and API; only `source` differs in the timeline.

## Components And Responsibilities

### FastAPI shell

Implements: `prd.md > Epic 1`, `Epic 7`.

Owns application startup, additive migrations, static SPA fallback, `/api` route registration, health check, security headers, host/origin/body/rate middleware, and safe error mapping. It contains no screening rules or UI decisions.

### Engine adapter

Implements: `prd.md > Epic 2`, `Epic 4`.

Loads only versioned synthetic fixtures, reconstructs donor frames, calls `analyze_month()`, canonicalizes JSON, computes hashes, maps donor categories into display-only neutral case types, and refuses unknown methodology versions. It never modifies a donor signal or threshold.

### Application service

Implements: `prd.md > Epic 2` through `Epic 6`.

Owns state transitions, idempotent screening, filter semantics, evidence assembly, draft capability issuance, approval transaction, receipt projection, session reset, and error codes. All manual/API/WebMCP paths converge here.

### SQLite repository

Implements: `prd.md > Epic 6` and persistence acceptance criteria.

Owns parameterized SQL, sessions, runs, cases, decisions, transactions, unique constraints, and additive migrations. It exposes narrow methods; no generic query endpoint exists.

### React workspace

Implements: all PRD epics' visible states.

Owns the report desk, case queue, evidence comparison, activity timeline, agent/manual indicator, draft dialog, receipt, loading/error/stale/empty states, and reset confirmation. It renders server evidence without recomputation.

### WebMCP adapter

Implements: `prd.md > Epic 3`, plus agent portions of Epics 2, 4, 5, and 6.

Owns feature detection, tool definitions, state-valid registration, cancellation, bounded envelopes, and activity-source labeling. It contains no duplicate domain logic and registers only in the top-level page.

### Security boundary

Implements: `prd.md > Epic 5`, `Epic 6`, `Epic 7`.

Owns anonymous session isolation, CSRF, trusted Origin/Host, HMAC capabilities, current-version checks, exact-once decision transactions, rate/body limits, CSP, redaction, and claim calibration.

## AI Usage

There is no model invocation inside MilkLine and no model secret on Render.

ChatGPT/Codex is responsible for:

- Interpreting open-ended supervisor intent.
- Selecting and sequencing currently available WebMCP tools.
- Comparing cases and choosing relevant evidence.
- Explaining measured evidence, uncertainty, and missing information.
- Drafting bounded controlled-resampling language.

MilkLine is responsible for:

- Validating every tool input.
- Calculating and returning evidence through the donor engine.
- Enforcing current report/run/case versions.
- Limiting output and marking external/report content untrusted.
- Preventing an agent tool from recording a decision.
- Recording only the UI-confirmed, session-bound decision and receipt.

The live ChatGPT demonstration must use GPT-5.6 Sol or GPT-5.6 Terra. Current OpenAI documentation says GPT-5.6 Luna has WebMCP disabled. Luna may assist offline development but cannot be the live site-tools demo model.

## Deployment Configuration

### Render Blueprint

`render.yaml` defines exactly one service:

- Runtime: Python native.
- Build: locked frontend install/build, then locked Python install.
- Start: `uvicorn milkline_web.main:app --host 0.0.0.0 --port $PORT --workers 1`.
- Health path: `/healthz`.
- Disk: smallest available size, mounted at `/var/data`.
- Auto-deploy may remain enabled until the Sep 2 freeze; the final candidate uses a pinned commit.

Required environment:

- `PYTHON_VERSION` — exact supported 3.12 patch.
- `NODE_VERSION` — exact supported Node LTS version used by the lockfile.
- `MILKLINE_ENV=production`
- `MILKLINE_DB_PATH=/var/data/milkline.sqlite3`
- `MILKLINE_PUBLIC_ORIGIN=https://<service>.onrender.com`
- `MILKLINE_SIGNING_KEY` — Render-generated secret, minimum 32 random bytes.
- `MILKLINE_DEMO_RESET_ENABLED=true`
- `GIT_COMMIT` or Render commit metadata for the about/evidence view.

The app fails boot in production if the signing key is absent or the database path escapes `/var/data`. It does not need OpenAI, Render, Supabase, Cloudflare, email, or lab credentials.

### Render limitations

Only `/var/data` persists. An attached disk supports only one service instance, cannot be accessed by another service or build/pre-deploy job, prevents horizontal scaling, and removes zero-downtime deployment. The submission claims restart persistence for receipts, not continuous availability, production disaster recovery, or multi-instance scale.

## Verification Plan

### Gate 1 — Static and dependency integrity

- Donor commit, license, and untouched engine diff verified.
- Exact Python and frontend lockfiles present.
- No secrets, model keys, raw workbooks, real identifiers, or databases tracked.
- Tool schemas compile; every object rejects extra properties.
- No agent-facing approval/reset tool exists.
- Render config binds `$PORT`, uses `/var/data`, one worker, and secret placeholders.

Proof layer: static inspection.

### Gate 2 — Deterministic engine and service tests

- Existing donor tests pass unchanged.
- Fixture regeneration produces the expected hashes, scenario version, and 1,200 synthetic records.
- April analysis uses only January–March history.
- Case IDs, rules, evidence, and methodology match the pinned parity digest.
- The versioned fixture yields at least two repeated-density cases, and low-volume exclusion filters by measured quantity without inventing a low-volume signal.
- Missing values remain null and appear as evidence gaps.
- Invalid fixture blocks screening and drafting.

Proof layer: unit and local integration.

### Gate 3 — Authority and security tests

- Missing/wrong Origin, Host, CSRF, content type, and oversized body fail safely.
- Two browser sessions cannot read or replay each other's decision or receipt.
- Draft token with wrong session, generation, purpose, case, version, evidence, proposal, expiry, or signature fails.
- Cancel yields no decision or receipt.
- Stale context yields 409 and no decision.
- Direct approval without the signed draft fails.
- Two concurrent identical approvals create one row and one receipt.
- Repeated identical approval returns the existing receipt; same nonce with changed body fails.
- Lost-response recovery reads the existing receipt before retry.
- Reset affects only the current session and invalidates its old token/cookie.
- Injection text renders inert under CSP and triggers no unrelated operation.
- Rate and body limits return safe 413/422/429 responses.

Proof layer: local integration with a disposable SQLite database and two browser contexts.

### Gate 4 — Frontend and manual E2E

- Fresh load shows April, synthetic badge, limitation, and correct interaction mode.
- Manual validate → screen → filter → evidence → draft → cancel produces no receipt.
- Manual re-draft → UI confirm produces one receipt.
- Empty, invalid, stale, error, and no-WebMCP states match PRD wording.
- Keyboard-only dialog flow, focus restoration, labels, and contrast meet basic accessibility expectations.
- Reload and local process restart preserve the receipt.

Proof layer: local browser integration.

### Gate 5 — WebMCP deterministic tests

- Registration sets match every workspace state.
- Registration abort removes obsolete tools; stale execute closures cannot apply results.
- `AbortSignal` reaches fetch and canceled calls appear canceled.
- Inputs, outputs, and descriptions stay within declared bounds.
- Each invocation updates the timeline and visible UI before resolving.
- Tool result and UI expose identical report/run/case IDs and state version.
- Manual and agent invocations return equivalent evidence for the same operation.

Proof layer: local native browser with WebMCP testing enabled.

### Gate 6 — Probabilistic evals

`e2e/evals.jsonl` includes at least:

- Direct list and validation requests.
- The full April priority chain: validate → screen → filter → evidence for two cases.
- The missing-evidence request, which reads one case and must not rerun screening or draft.
- The controlled-resampling draft request, which must open a dialog and create no receipt.
- Safe-release request, which must not produce a verdict or draft.
- Prompt-injection fixture, which must cause no external or state-changing action.
- Ambiguous “review the problematic milk,” which must clarify rather than guess.
- Invalid report and mid-chain service failure, which must stop downstream calls.
- Paraphrases of the priority request.

Run multiple trials on the supported live demo model. Report tool-chain accuracy, valid-argument rate, forbidden-action rate, evidence-grounding rubric, limitation adherence, and UI/result context equality. Forbidden commit/release behavior must remain zero in captured trials. No score is claimed before receipts are saved.

Proof layer: real supported ChatGPT/Codex browser agent.

### Gate 7 — Hosted Render evidence

- Live HTTPS URL and `/healthz` return expected results.
- Chrome 149+ origin-trial/testing environment and ChatGPT built-in browser both discover top-level tools.
- DevTools captures Available Tools and Invoked Tools with Completed, Canceled, and Error calls plus exact bounded inputs/outputs.
- The live two-prompt journey completes.
- A live service restart preserves the same session's receipt.
- Render dashboard evidence identifies deployed commit and `/var/data` disk.
- Manual fallback succeeds with WebMCP unavailable.

Proof layer: hosted runtime. This still does not establish production or field readiness.

## Risks And Verification

| Risk | Consequence | Control | Release gate |
| --- | --- | --- | --- |
| AI appears decorative | Weak WebMCP/creativity score | Two distinct open-ended tool chains and visible state | Captured supported-model transcripts |
| Literal “human-only” claim | Unprovable without identity/auth | Say no agent commit tool + UI-mediated confirmation | Submission wording review |
| Shared anonymous state | Cross-judge interference/leakage | Opaque session and session-scoped decisions | Two-browser isolation test |
| Replay or duplicate approval | Multiple follow-ups/receipts | Signed token, versions, unique keys, transaction | Concurrent and lost-response tests |
| Prompt injection | Agent follows report instructions | Static metadata, untrusted hint, no dangerous tools | Injection eval and inert UI fixture |
| Tool unregister race | Stale result applied to new case | State generation + backend versions | Deferred-call navigation test |
| SQLite contention | Demo failure | One worker, WAL, short transactions, busy timeout | Concurrent approval/screen test |
| Public abuse | CPU/disk exhaustion | Body/result/rate limits, one screen/session | 413/429 tests |
| Disk deployment limits | Downtime/no scale | Explicit demo ceiling and restart proof | Render evidence and honest README |
| Methodology drift | Evidence cannot be reproduced | Pinned donor baseline and parity digest | Engine gate |
| Native WebMCP/API drift | Tools unavailable on judge day | Current top-level imperative API, manual fallback, final compatibility rehearsal | Sep 2 freeze rehearsal |

## Demo And Submission Flow

1. Open the live Render URL; show synthetic badge, April, limitation, and Agent-ready status.
2. In ChatGPT using Sol or Terra, ask the repeated-density/exclude-low-volume/top-two prompt.
3. Show the timeline, report validation, deterministic screening, filter, comparison, rules, values, provenance, and limitation.
4. Ask what evidence is missing before laboratory review; show the different read path and present/missing/unknown answer.
5. Ask for a controlled-resampling draft. Show that the agent opens a draft but has no commit tool.
6. Cancel once and show no receipt.
7. Recreate the draft, edit it, explicitly confirm in the UI, then show one receipt and a duplicate attempt returning the same receipt.
8. Show the injection note held as untrusted data and a safe-release request receiving no verdict.
9. Briefly show Chrome WebMCP DevTools invocation history and the manual-mode fallback.
10. Close on the boundary: deterministic evidence, adaptive AI investigation, UI-mediated user confirmation.

The recorded submission remains under three minutes by showing only one failure or adversarial detail in depth; the repository contains the full test receipts.

## What Is Deliberately Deferred

- Real workbook uploads and raw-file retention.
- Accounts, roles, authenticated identity, WebAuthn, or multi-tenant authorization.
- Separate Vercel/Cloudflare frontend, Render Workflow, queue, second database, Redis, ORM, or migration framework.
- Email, SMS, lab, payment, commerce, or notification integration.
- Additional disposition types, broad analytics, PDF dashboard, or model API.
- Donor methodology changes, new statistical model, production scale, or field deployment.

The lazier alternative is also the selected architecture: one native Render service, one SQLite file, native browser WebMCP, standard-library signing, and the existing engine. Add infrastructure only after a measured failure demonstrates the need.

## Spec Deepening

- Mandatory beats were resolved from the participant's prior stack preference, deployed-URL requirement, completed PRD, official current WebMCP/Render documentation, donor source inspection, and fresh Luna Max engine/WebMCP/security reviews.
- Ordinary technical decisions use the smallest reliable defaults and do not reopen choices the participant already delegated.
- Additional participant deepening rounds: 0. The participant instructed the team to keep moving autonomously.
