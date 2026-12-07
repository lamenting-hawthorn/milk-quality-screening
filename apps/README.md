# DCS field software (scaffold)

Field software for village dairy cooperative societies (DCS) taking part in milk-quality screening.
A secretary records 100-400 farmers' collections in about two hours, twice a day, where power and
internet are unreliable. The PWA works fully offline and syncs when it can; the cloud API stores
records tamper-evidently and runs the screening scorer.

> **Alerts are screening signals, not verdicts.** They prompt a re-test or lab sample. Nothing here
> rejects milk or changes a farmer's payment automatically. See `../README.md` and `../docs/field-pilot.md`.

This is a **working scaffold**: the demo path works end to end, production hardening is marked `TODO(prod)`.

## Layout

| Path | What |
|---|---|
| `api/` | FastAPI + SQLAlchemy ingestion/review API (SQLite dev, Postgres-ready), pytest suite, `seed.py` |
| `dcs-pwa/` | Offline-first PWA (plain TypeScript + Vite, no UI framework), vitest suite |
| `console/` | Web console for union QA and lab staff (React, Vite, Tailwind), with a sample-data mode. See [`console/README.md`](console/README.md) |
| `shared/receipt_templates.json` | Single source of farmer-receipt text for API and PWA (en/hi/gu) |
| `scripts/dev.sh`, `Makefile`, `docker-compose.yml` | Dev tooling |

## Run locally

Needs Python 3.11+ and Node 20+.

```bash
cd apps
make dev        # creates .venv, installs, seeds demo data on first run, starts API :8000 + PWA :5173
```

Open http://localhost:5173. `make dev` seeds a synthetic demo union with two societies and writes
`dcs-pwa/.env.local` with the DCS-001 secretary key, so the PWA connects immediately. The seed
includes one deliberately deviating record today, so the Alerts tab has something to show.
Other keys (QA, lab, DCS-002) are printed once by `make seed`; only their hashes are stored.

Other targets: `make test`, `make build`, `make reset` (delete dev DB + photos).
Interactive API docs: http://localhost:8000/docs.

The demo API key in `dcs-pwa/.env.local` (`VITE_DEMO_API_KEY`) is read only by dev builds, and `npm run build`
fails if it is set (env or any `.env*` file): delete `.env.local` before a production build. The API image runs as
a non-root user, and `apps/.dockerignore` keeps `.env*`, databases, media and `node_modules` out of the build context.

**Reverse proxy.** The API enforces a per-photo size cap but does not limit overall request body size. Put it behind
a reverse proxy (nginx `client_max_body_size`, Caddy `request_body max_size`, or a cloud load balancer limit) sized
a little above the photo cap (`max_photo_bytes`, 5 MiB) and the largest batch you accept, and rate-limit at the same layer. Photo responses
carry `X-Content-Type-Options: nosniff`.

**Docker image and the repository packages.** The image builds from `apps/` only, so the repository packages that the API imports
optionally (`reports`, `decision_layer`, `vision`) are not inside it: report endpoints return 503, the decision hook is disabled with a
warning and `/v1/extractions` is unavailable until the build context is the repository root and the extras
(`.[llm,decision-layer,vision]`) are installed. In a checkout or an `pip install -e .` environment they are found automatically.

### Web console

```bash
cd apps/console && npm ci && npm run dev -- --port 5174 --strictPort   # the PWA uses 5173
```

The API allows only the origins in `DCS_CORS_ORIGINS`. Add the console origin to it (for example `http://localhost:5174`).
Sign in with a QA key from `make seed`, or push **Explore with sample data** to use it without the API.
Tests: `npm test`. Details: [`console/README.md`](console/README.md).

Optional Postgres: `docker compose up --build` (see comments in `docker-compose.yml`).
The Postgres path is configured but **not exercised by the tests** (they use SQLite).

### Demo walk-through
1. **Today > + Add**: type a farmer code (numeric keypad; Enter moves to next field), quantity, fat, SNF, CLR, save.
2. Turn the network off (DevTools > Network > Offline): keep adding. The bar shows "Offline / N waiting to sync".
3. Go back online: records sync (retry with backoff on failure) and the bar returns to "All synced".
4. **Alerts**: fetch alerts, tap Seen / Re-test / Lab sample taken. Actions queue offline and sync later.
5. **Rapid test**: pick farmer, test, result, take a photo (phone camera). **Receipt** from any entry in en/hi/gu.
6. **Today > Import AMCU CSV** with columns like `Member Code, Qty, Fat %, SNF %, CLR, Amount`.

## Console endpoints (API 0.2.0)

These endpoints feed the web console. Every query is tenant scoped; a cross-tenant id answers 404. The OpenAPI schema
is the contract: `npm run gen:api` in `console/` builds the TypeScript types from it. The workflow `console.yml` runs
`npm run check:api-types` on every change in `apps/api/` or `apps/console/`, and it fails when the committed
`schema.d.ts` is stale. Most existing endpoints keep their paths and shapes; they only gained response models.
Two changed: `GET /v1/collections` keeps the newest rows when `limit` cuts the list, and `POST /v1/extractions`
answers only the roles `device`, `dcs_secretary` and `lab` and has a fixed reply model.

| Endpoint | Roles | Use |
|---|---|---|
| `GET /v1/overview?days=&as_of=` | union_qa | Cases by priority and status, escalations, lab confirmation rate, median hours to resolve, cases per day, needs-attention list |
| `GET /v1/societies?days=&as_of=` | union_qa | Per society: milk class (supplied or inferred), analyser ids, member farmers, alert rate against its own baseline (the 60 days before the window), last collection |
| `GET /v1/devices` | union_qa, dcs_secretary, device (own society) | Devices, last sync, max `device_seq`, sequence gaps, hash-chain status |
| `GET /v1/drift?days=&society_id=&source=` | union_qa, lab | Analyser drift (method M4, `experiments/drift.py`) from AMCU readings against stored reference readings of one source (`lab`, the default, or `plant`), with the daily bias series. The two sources are never mixed |
| `POST /v1/reference-readings` | lab | Store a lab or plant fat/SNF value for the same milk as one collection record (by society code, farmer code, day and shift). Audited and idempotent by `id` |
| `GET /v1/reference-readings` | union_qa, lab | Recent reference readings |
| `POST /v1/screening-runs` | union_qa | Upload one monthly `.xlsx` workbook (10 MiB, name must contain `month of <Month> <Year>`). Answers 202; the engine (`pipeline.py`) runs in a background task. See the limits below |
| `GET /v1/screening-runs`, `GET /v1/screening-runs/{id}` | union_qa | Run status, rejected rows, review cases, facility clusters, route clusters, common-mode shifts, route table |
| `GET /v1/farmers/codes` | union_qa, dcs_secretary, device | Farmer ids, codes, language and message consent. No names, no phones |
| `GET /v1/me` | any | Now also lists `enabled_report_providers` (union_qa only; empty for other roles) |

Limits and notes:

- A screening run uses the earlier runs of the same union as history, so baselines build up as in `pipeline.run_pipeline`.
  The first months give `seed_only` runs without review cases. The same facility and month cannot be run twice.
- Rows that fail validation are listed with their source row and reason. They are not dropped silently (first 500 stored).
- A run that was queued or running when the server stopped is marked failed at the next start.
- A run that is still queued or running 30 minutes after it was created is stale (`DCS_RUN_STALE_AFTER_S`). The next upload for
  that union marks it failed and is accepted. If a run fails at any step, also when the result cannot be saved, it ends as `failed`.
- Upload limits: 10 MiB (`DCS_MAX_WORKBOOK_BYTES`), 200000 rows (`DCS_MAX_WORKBOOK_ROWS`), 2000 entries in the zip file and 120 MiB
  unpacked. A request whose `Content-Length` is more than the file limit plus 64 KiB gets 413 before the body is read. A request
  without `Content-Length` is not stopped at this point, so keep the limit of the reverse proxy.
- **Run the API with one worker** (one `uvicorn` process). The lock for the busy check and the engine lock are per process, and
  the start-up step `mark_interrupted` marks every queued or running run as failed. With two workers, a second worker can start a run
  at the same time, and a worker that starts late can mark the run of the first worker as failed.
- A screening case links to a console society when the digits of the society code, without leading zeros, equal the DCS number of the
  case. `DCS-001` and `1` both give `1`. If two societies of one union give the same number, none of them is linked.
- `GET /v1/collections` now keeps the newest rows when `limit` cuts the list (it used to keep the oldest).
- `DCS_CORS_ORIGINS` sets the allowed browser origins. The defaults include the console dev server (`http://localhost:5174`).
- The engine, drift method and report writer come from the repository packages. They are not in the Docker image yet, so
  those endpoints answer 503 there (see the Docker note above).

## Decision layer hook

`DCS_DECISION_BACKEND` (`rule` default, `laya`, `pplx`, `jev`, `off`) annotates new alerts with a suggested priority and next action
(`decision` on `GET /v1/alerts`), stored under `details.decision_layer`. Its final priority/action never exceed the scorer's suggestion (it may lower them within limits, or flag the alert for a human); the
alert itself is unchanged. Set `DCS_DECISION_SALT` (stable pseudonymous references) and optionally `DCS_DECISION_AUDIT` (JSONL). Like the farmer
adapter it imports the repository's package (`decision_layer`); the Docker image only contains `apps/`, so there the hook is disabled with a
warning. See `../docs/decision-layer.md`.

## Photo extraction and strip reading (optional)

`POST /v1/extractions` reads a photo of a receipt slip, register page, lab printout or sample label and returns **proposed**
field values with per-field confidence and review flags; nothing is saved as a record (the PWA's **Scan slip** button
pre-fills the entry form and keeps unchecked values highlighted until the secretary edits or confirms them). The rapid-test
upload accepts `read_strip=true` to store a machine **proposal** beside the human-entered result. It needs the repository's
`vision` package (`pip install -r api/requirements-vision.txt`; `DCS_VISION=0` turns it off; `DCS_VISION_BACKEND=mirage` selects the
Cactus on-device model). The Docker image does not include `vision/` yet: extend the build context to the repository root to
enable it there. Details, limits and the calibration protocol: [`../docs/vision.md`](../docs/vision.md).

## Architecture

```mermaid
flowchart LR
    subgraph Phone["DCS secretary phone / tablet (PWA)"]
        UI["Screens: collection, rapid test,<br/>alerts, receipts"] --> IDB[("IndexedDB<br/>records, tests, alert actions,<br/>cached farmers + alerts")]
        IDB --> Q["Sync engine<br/>pending -> synced/rejected<br/>retry + backoff"]
        SW["Service worker<br/>app shell precache"] -.-> UI
    end
    AMCU["AMCU CSV export"] --> UI
    Q -- "HTTPS + X-API-Key<br/>batch / multipart / actions" --> API
    subgraph Cloud["Cloud"]
        API["FastAPI<br/>auth + tenant scoping"] --> ING["Ingest service<br/>idempotent, hash chain"]
        ING --> DB[("SQL DB<br/>SQLite dev / Postgres")]
        ING --> SC{{"Scorer (pluggable)"}}
        SC -->|"default stub: per-farmer deviation<br/>opt-in: farmer_screening adapter"| AL["Alerts"]
        AL --> DB
        API --> MEDIA[("Photo store (disk)")]
        API --> AUD["Audit log"]
        API --> NOTI["Notifier (stub, nothing sent)"]
    end
    QA["union_qa / lab users"] -- "review, lab results" --> API
```

### Key design points
- **Offline-first:** IndexedDB is the source of truth until the server accepts an item. Every record has a
  client UUID and a per-device sequence number. Retrying is always safe.
- **Idempotent, late-sync tolerant ingest:** `POST /v1/collections/batch` processes records in device
  sequence order, not arrival order. Same id + same content = `duplicate`; same id + different content =
  `conflict` (never overwritten). Bad rows are rejected individually, not the whole batch.
- **Tamper-evident chain:** each record stores `prev_hash` and `record_hash` (SHA-256 over canonical fields) chained
  per device in acceptance order. `GET /v1/collections/verify-chain` recomputes it and flags mid-chain edits,
  deletions and reordering, and reports gaps in the device's own sequence (= not yet synced). Limits: deleting the
  *tail* of the chain is not detectable unless the head hash is anchored externally, and anyone with database
  write access can recompute the whole chain, so it is evidence against accidental or casual changes, not against
  a privileged attacker. It covers *post-ingest* changes only. Device signing and external anchoring are TODO.
- **Multi-tenant:** union -> society. Every table carries `union_id`/`society_id`; all reads go through
  `security.scoped()`. Society keys are pinned to their society, `union_qa`/`lab` to their union.
  Reads of another tenant's ids return 404. A write that reuses another tenant's id is refused with a generic
  `id_unavailable` (HTTP 409, or a `rejected` result inside a batch) that reveals nothing about what is stored.
- **Roles:** `device`/`dcs_secretary` (society), `union_qa` (union-wide review, reopen), `lab` (post lab results).
- **Alert workflow:** `open -> acknowledged -> retest_pending -> lab_pending -> resolved` (resolve needs a resolution;
  only QA can reopen). Each action carries a client `action_id` (idempotent) and writes an audit row.
- **Scorer plug-in point:** see `api/SCORER_INTERFACE.md`.

### API summary (all under `/v1`, header `X-API-Key`)
`GET /me`, `GET|POST /farmers` (create: `dcs_secretary`/`union_qa` only), `GET /device/seq` (highest accepted `device_seq` of the calling device; the PWA seeds its counter from it), `POST /collections/batch`, `GET /collections`, `GET /collections/verify-chain`,
`GET /alerts`, `GET /alerts/{id}`, `POST /alerts/{id}/actions`, `POST /rapid-tests` (multipart, optional `photo`),
`GET /rapid-tests`, `GET /rapid-tests/{id}/photo`, `POST|GET /samples`, `POST|GET /lab-results`,
`GET /receipts`, `GET /receipts/{record_id}?lang=`, `POST /receipts/{record_id}/send` (stub), `GET /audit`.

### Receipts
`shared/receipt_templates.json` drives both sides; text is <= 160 characters in en/hi/gu (long names are shortened).
Hindi/Gujarati SMS are Unicode, so a carrier splits them at 70 characters per segment (the API reports an estimate);
WhatsApp is unaffected. **Hindi and Gujarati strings (receipts and `dcs-pwa/src/locales/{hi,gu}.json`) are
machine-generated and flagged `machine_generated_needs_native_review`; they need review by native speakers before any pilot.**

## What is real vs stubbed

| Real, tested | Stub / not done |
|---|---|
| Ingest, idempotency, late sync, hash chain, tenant isolation, alert workflow, audit, rapid tests + photos, lab results, receipts | Notifier sends nothing (`notify.StubNotifier`, outbox row only) |
| PWA offline queue, backoff sync, re-queue of `unknown_farmer` rejections after a farmer pull (and a manual "Send again" button), `device_seq` recovery, CSV import, i18n, precached shell (build verified) | Default scorer is a simple robust-z stub; `farmer_screening` is wired as an opt-in adapter (`DCS_SCORER=dcs_api.farmer_screening_adapter:build`, needs ~3 weeks of society history) but has no field calibration |
| | PWA UI not yet exercised in a real browser/device in this scaffold (unit tests + build only) |
| | Postgres path untested; schema "migrations" are a baseline `create_all` |

## TODO(prod) hardening
- **Auth:** replace static API keys with SSO/OIDC for QA/lab users and enrolled, rotatable, revocable device credentials; rate limiting; key storage on the phone (not plain IndexedDB).
- **Data integrity:** device-side signing of records (the server chain cannot prove what happened before upload); anchor chain heads externally; hash-chain the audit log; WORM export.
- **SMS/WhatsApp gateway:** DLT-registered templates, delivery receipts, retries, opt-out.
- **DPDP:** real consent records (purpose, notice version, timestamp, withdrawal), data-principal rights flows, retention policy, encryption of phone numbers, breach process. `Farmer.notify_consent` is only a placeholder gate.
- **Backups:** automated Postgres backups + PITR, tested restore, photo-store replication (use object storage, not local disk).
- **Migrations:** move to Alembic; add Postgres to CI.
- **Rates/payments:** amount is client-supplied and optional; add the union's rate chart and payment reconciliation.
- **Offline alerts:** scoring happens server-side, so alerts only appear after sync; consider an on-device sanity check.
- **Robustness:** isolate scorer exceptions per record; pagination on list endpoints; photo virus/EXIF scrubbing; AMCU vendor-specific CSV profiles; accessibility and field usability testing with secretaries.
