# Build Notes

## 2026-08-26 — Ideation inventory

- Participant asked to analyze all live GitHub projects and local agent-oriented projects before choosing an idea.
- Refreshed the authenticated GitHub inventory: 58 repositories, 45 originals, 13 forks.
- No existing WebMCP implementation was found. Reliant/Chorus contains a conventional MCP tool surface that may be adapted.
- Wrote `reuse-audit.md` with ownership boundaries, ranked directions, and the recommended MilkLine concept.
- Active shaping: participant rejected generic hackathon ideas and asked for reuse grounded in their actual projects.

## 2026-08-27 — MilkLine selected and supporter research

- Participant selected MilkLine and emphasized deep reading of the official specification, Chrome/OpenAI guidance, examples, and supporter resources.
- Reviewed the WebMCP specification/API lifecycle, Chrome security/evals/DevTools guidance, OpenAI site-tools behavior and showcase patterns, and the Cloudflare, Render, Vercel, Shopify, and Netlify materials.
- Chosen product boundary: deterministic dairy screening and evidence-backed human review; the agent cannot diagnose, release, accuse, or commit the final disposition.
- Initial recommendation (superseded the next day): ChatGPT + Chrome WebMCP with Cloudflare/Render split hosting. The later Render-first decision is authoritative.
- Added `milkline-strategy.md` with the tool surface, architecture, safety invariants, eval plan, three-minute demo, and deadline-driven build order.

## 2026-08-27 — Active shaping: hybrid AI and Render-first deployment

- Participant rejected wording that made MilkLine sound fully deterministic and required GPT/Codex to have a substantial, visible role.
- Clarified the hybrid boundary: calculations, evidence, permissions, and receipts remain deterministic; GPT/Codex performs open-ended intent interpretation, tool sequencing, comparison, explanation, uncertainty handling, and follow-up drafting.
- Participant confirmed Render credits and preferred Render, with Vercel as a possible alternative.
- Simplified the platform plan to one Render-hosted React/FastAPI service around the existing Python engine. Render Workflows and a separate Vercel frontend are deferred unless measured need appears.

## 2026-08-28 — Onboarding completed

- Participant did not select a first persona and authorized the team to determine it from evidence.
- No direct domain expert is currently available; participant approved using research papers, official sources, and appropriately licensed open-source tools.
- Time budget recorded as continuous autonomous work through the deadline rather than a fixed daily-hour cap.
- Optional aesthetic round skipped by “go on.”
- Fresh Luna Max subagents were requested for independent domain research, architecture/scope, and judge-level critique.

## 2026-08-28 — Scope completed

- Selected the primary persona from NDDB-backed workflow evidence: a milk-procurement or quality supervisor at a dairy union/chilling center overseeing multiple collection societies.
- Domain research found defensible workflow evidence in NDDB, FSSAI/ISO references, one peer-reviewed Nairobi value-chain study, and a Karnataka cooperative evaluation. These sources support the workflow problem, not MilkLine outcome claims.
- Render architecture review pinned donor baseline `481ac10a7c95289385f59a623dfc6ecd9ef25540` and selected one paid Render Web Service with same-origin React/FastAPI, unchanged Python engine, transient `/tmp` files, and SQLite on a persistent disk.
- Judge review issued HOLD at the planning layer and identified the acceptance evidence: two distinct open-ended tool chains, exact UI/tool synchronization, no agent commit tool, UI-mediated confirmation, idempotent receipt, prompt-injection hold, manual fallback, live URL, licensed public repo, and sub-three-minute narrated demo.
- Cut Workflows, Vercel, Cloudflare, embedded model API, accounts, real retained uploads, external notifications/labs, broad analytics, and engine rewrites from the core scope.
- Scope deepening rounds: 0; participant asked for continuous autonomous progression.

## 2026-08-28 — PRD completed

- Converted the scoped concept into an explicit first-run, investigation, evidence, drafting, human-approval, receipt, failure, and manual-fallback product contract.
- Standardized the agent draft action as `draft_case_followup`; removed the earlier `draft_resample` / `prepare_case_followup` naming drift and rejected `record_case_disposition` because no agent-facing commit action is permitted.
- Fresh Luna Max PRD reviews sharpened visible acceptance criteria for two distinct investigations, shared UI state, stale drafts, cancel/no-mutation, exactly-once approval, prompt injection, manual parity, restart persistence, and judge evidence.
- Chose the smallest coherent defaults without repeating questions already answered by the scope: April selected on first run, one obvious review action, explicit agent/manual mode, cautious empty-state language, and a reproducible seeded reset.
- Narrowed the only recorded MVP action to a controlled-resampling request; monitoring and laboratory review can be discussed but do not add separate disposition workflows.
- Preserved planning truth: no app code or runtime proof exists yet, so the project remains HOLD at the static-planning layer.
- PRD deepening rounds: 0; participant explicitly authorized continuous autonomous progression.

## 2026-08-28 — Technical specification completed

- Inspected the public donor repository at exact commit `481ac10a7c95289385f59a623dfc6ecd9ef25540`. Selected `pipeline.analyze_month()` as the only analysis seam; rejected the broad CLI `case_workflow.update_case()` and donor-owned SQLite replacement flow for web authorization/persistence.
- Chose to preserve the donor Git history and build `codex/milkline-webmcp` directly from the pinned public baseline rather than copying the engine into a parallel project.
- Chose one native Render Python Web Service. Current Render native runtimes already include Node tooling, so Docker, Vercel, Cloudflare, Render Workflows, queues, and a second database remain unnecessary.
- Defined the same-origin React/FastAPI architecture, exact files, APIs, SQLite schema, anonymous session isolation, CSRF/Origin/CSP controls, stateless signed draft, stale/version checks, one-worker transactions, exactly-once receipt, and session-scoped reset.
- Defined exact contracts and lifecycle for the seven canonical top-level imperative `document.modelContext` tools, a shared manual/WebMCP invocation path, bounded output/error envelopes, state generations, and UI-render acknowledgment.
- Current OpenAI documentation requires GPT-5.6 Sol or Terra for live site tools; Luna is disabled for WebMCP. Luna remains suitable only for offline subagent review.
- Security review corrected the product claim: without authentication/WebAuthn, MilkLine cannot prove human identity. The defensible claim is that the agent has no commit tool and recording requires visible, session-bound UI confirmation plus signed current evidence and exactly-once server enforcement.
- Verification remains proof-layered: static, unit, local integration, native browser, real supported agent, then hosted Render. Current status is HOLD because no application or runtime proof exists.
- Spec deepening rounds: 0; participant asked for continuous autonomous progression.
- Donor review found the original fixed seed produces only one April final case and treats low volume as a priority adjustment, not an independent anomaly. The WebMCP demo fixture will add a deterministic second density case at the input layer, preserve 1,200 rows, keep the donor engine unchanged, and use the accurate filter label “exclude low-volume records.”

## 2026-08-28 — Build checklist locked and goal mode started

- Participant explicitly requested one persistent goal and continuous execution until the project is done.
- Created a goal covering implementation, verification, hosted WebMCP evidence, Render deployment where authorized, and truthful Devpost preparation.
- Selected autonomous speed-run mode with continuous automated verification and no routine look-at-it pauses.
- Locked the wow moment without reopening answered decisions: two distinct WebMCP investigations, an agent-created but agent-unapprovable draft, and one browser-confirmed replay-safe receipt.
- Sequenced 12 implementation and proof items. The risky donor-parity and approval boundaries come before polish; Render remains one service; infrastructure without measured need remains deferred.
- Checklist deepening rounds: 0. The participant explicitly delegated planning and asked execution to continue.

## 2026-08-28 — Checklist item 1 completed

- Attached `origin` to the public `lamenting-hawthorn/milk-quality-screening` repository and fetched the exact pinned donor commit.
- Created `codex/milkline-webmcp` directly at `481ac10a7c95289385f59a623dfc6ecd9ef25540`; donor history, source, tests, and MIT license are intact with no tracked donor diff.
- Preserved all planning documents. Kept `.devpost-hackathon-state.json` local by ignoring it rather than publishing participant workflow state.
- Created an isolated Python 3.12 environment. The first baseline test attempt exposed the missing optional reporting dependencies; after installing the donor-declared `reporting` and `dev` extras, the untouched donor suite passed `45 passed` and Ruff passed.
- Proof layer: local dependency/runtime verification only; no MilkLine application code or hosted proof yet.

## 2026-08-28 — Checklist item 2 completed

- Added `milkline_web.engine_adapter` as the only web-facing seam around unchanged `pipeline.analyze_month()`; donor CLI persistence and case-update functions remain outside the app path.
- Added `scripts/build_demo_fixture.py` and committed normalized synthetic JSON instead of raw workbooks. The `milkline-v1` input-layer override preserves 1,200 records and adds one regular-volume and one low-volume low-density signal on different date/shift contexts.
- Preserved the donor's default April event, yielding three review cases total; excluding the measured low-volume case leaves the promised two regular-volume density cases.
- Kept the malicious instruction fixture in manifest sidecar data because the donor parser intentionally drops unknown workbook columns. It never enters tool metadata or executable content.
- Recomputed quantity-dependent synthetic fields after the low-volume override and proved byte-stable regeneration with matching SHA-256 values across consecutive runs.
- Verification: full local suite `51 passed`; Ruff clean. Adapter tests prove donor pin/scenario/digest, January-March-only April history, stable IDs/evidence hashes, direct donor parity, explicit invalid report, and inert injection text.
- Proof layer: unit and local deterministic integration. Web/API/browser/hosted behavior remains unproven.

## 2026-08-28 — Checklist items 3–5 completed

- Added a same-origin FastAPI shell with fail-closed production configuration, a versioned initial SQLite schema and compatibility checks, required-table/column/index health checks, session-free `/healthz`, opaque anonymous cookies, derived CSRF, exact Origin/Host/content-type/generation enforcement, 32 KiB actual-body limits, bounded in-process rates, security headers, and sanitized error envelopes.
- Added report validation, idempotent donor screening, bounded neutral case filtering, evidence retrieval, and explicit no-case/non-safety behavior. The service calls only the pinned adapter; donor CLI persistence and broad case status paths remain untouched.
- Replaced the originally specified stateless draft with a revocable pending nonce lifecycle. The signed capability remains in page memory and will be omitted from WebMCP results; cancel marks it canceled, replay returns 409, and no decision or receipt is written.
- Added one `BEGIN IMMEDIATE` approval transaction binding session/generation, report, run, case/evidence versions, proposal, action, nonce, and request digest. Concurrent identical approvals return one receipt; changed replay, stale evidence, cross-session use, missing capability, canceled capability, and reset-old-cookie/token paths fail closed.
- Tightened the static spec to match the implemented revocable capability and honest anonymous browser-confirmation boundary. No claim of authenticated human identity is made.
- Verification: full local suite `91 passed`; Ruff clean. Negative coverage includes malformed/signed-scalar/non-canonical/expired/overlong capabilities, production config, missing/wrong Origin/Host/CSRF/generation/content type, oversized body with headers, invalid report, schema loss health failure, two-session isolation, exact-once concurrency, cancellation, stale evidence, and reset revocation.
- Hardened the fixture contract with per-report schema fingerprints plus engine/methodology/partition validation, and exposed the seeded malicious note only as explicitly labelled untrusted report data. Canonical receipts now include report/run/case/evidence versions and fired rule IDs.
- Security scan found only expected variable names for `token`/`signing_key`; no committed credential value. Pinned `pipeline.py`, `synthetic_data.py`, and `case_workflow.py` have no diff.
- Proof layer: unit and local API/SQLite integration. The React UI, native WebMCP browser surface, Render runtime, and real agent behavior remain HOLD.

## 2026-08-28 — Checklist items 6–7 completed and candidate frozen

- Built the complete React investigation desk with April-first validation/screening, bounded queue filters, one/two-case evidence, shared activity history, explicit manual fallback, editable native draft dialog, cancel/no-write behavior, receipt view, and seeded reset.
- Registered seven imperative `document.modelContext` tools through one manual/WebMCP `invoke()` path. Registration follows workspace state, aborts obsolete tools, validates strict own-key inputs, strips the signed capability from agent results, bounds projected context, and waits for the matching UI revision before resolving.
- Kept approval, reset, release, reject, diagnosis, and broad mutation operations out of the tool catalog. The draft tool opens page UI but cannot record its proposal.
- Added 11 Chrome-style eval prompts covering direct, chained, paraphrased, ambiguous, missing-evidence, draft-only, safe-release, injection, invalid-report, and mid-chain-failure behavior. These are an unscored local dataset until repeated against a supported live agent.
- Full local verification at freeze: Ruff clean; 103 Python tests passed with one known Starlette TestClient deprecation warning; 9 Vitest tests passed; TypeScript/Vite production build passed; Render blueprint schema passed.
- Frozen application candidate: `28565be9c0a7ffea85a520b53e8bdd0b83fe3bee`.
- Proof layer: static, unit, local integration, and manual real-browser runtime. Native WebMCP agent behavior and hosted Render behavior remain HOLD.

## 2026-08-28 — Checklist item 9 clean-build proof

- Cloned the frozen candidate into a fresh temporary checkout, created a clean Python 3.12 environment, installed `requirements.lock`, installed `web/package-lock.json`, and built the production bundle without relying on the working checkout.
- Started the exact single-worker Uvicorn service shape against a fresh persistent SQLite path; `/healthz`, `/`, assets, and favicon succeeded with the expected security headers.
- Ran the complete manual browser journey against that fresh service and recorded receipt `receipt_16dbf099aaa4bddcdf93`.
- Stopped and restarted the service on the same database, replayed the deterministic report/run/case path with the same browser session, and reopened the exact same receipt ID. Browser console after the journey contained zero errors and zero warnings.
- The Render blueprint is pinned to branch `codex/milkline-webmcp` with automatic deploys off and validates against Render's current Blueprint schema. Actual Render runtime, disk restart, HTTPS, and hosted native WebMCP remain HOLD.

## 2026-08-28 — Local WebMCP and adversarial proof advanced

- Exercised native `document.modelContext` discovery in the Codex in-app browser. The catalog changed with visible state, reached the six investigation tools, narrowed while the human dialog was open, and never exposed approval, reset, release, rejection, or diagnosis.
- On the immediately preceding candidate, native calls completed validate → screen → bounded filter → evidence → draft; the visible dialog opened, cancellation recorded nothing, and receipt lookup returned `NO_RECEIPT`.
- On the final local bundle, manually proved the visible invalid-report stop, honest empty-result caution, available/screened/recorded/invalid report statuses, exactly-once confirmation, decided-case UI, and receipt provenance fields for period, methodology, engine, rules, and anonymous-browser identity.
- Fresh reviewer findings were fixed at shared boundaries: repeated security-sensitive headers now fail closed, approval refreshes evidence state, invalid/empty eval states are reachable, report status derives from stored runs, and receipts contain enough provenance for a judge to interpret them.
- Verification after fixes: Ruff clean; 110 Python tests passed with one known TestClient deprecation warning; 10 Vitest tests passed; TypeScript/Vite production build passed; Render blueprint schema passed; diff check passed.
- The 11-row eval dataset currently proves contract shape and forbidden-tool vocabulary only. Repeated model-driven prompt runs and a scored failure rate remain HOLD until a supported hosted agent is available; checklist item 8 remains open for that reason.
- Final-veto follow-up removed three product-contract gaps: report status is now scoped to the browser's recorded decisions, a new demo session returns a fresh available-report snapshot without deleting the shared deterministic cache, and evidence cards/tool results expose their report and run IDs. The bootstrap specification now matches the tested replay-to-receipt behavior instead of promising automatic workspace restoration.

## 2026-08-28 — Exact-candidate Chromium trace captured

- Bound the final local manual-fallback run to committed candidate `93c04df78be209f88e09bc4b2422dcd03190a695` and a fresh SQLite database.
- Exercised April validation, screening, the two-case regular-volume filter, evidence inspection, draft creation, cancel/no-receipt, redrafting, human confirmation, and the single canonical receipt in real Chromium.
- The confirmed receipt visibly carried report/run provenance plus period, method, engine, fired rules, timestamp, and anonymous-browser identity; the report status changed from `screened` to `recorded` only after confirmation.
- Captured the Playwright trace, network log, and final receipt viewport under `.playwright-cli/`; the completed journey produced zero browser console errors and zero warnings.
- This is exact-candidate local manual-browser proof. It does not replace the still-open final-candidate native WebMCP invocation, supported-agent eval, or hosted Render gates.

## 2026-08-29 — Grounded evidence-state scene added

- Added a lightweight CSS-3D cow and sample-vial scene without a Three.js dependency. It reflects real workflow state rather than inventing random measurements or claiming that the milk is good or bad.
- The live labels distinguish unscreened, structure-verified, working, review-needed, unrecorded-draft, recorded-follow-up, and stopped/error states. The visual milk sample stays neutral; only the evidence-state accent changes.
- A fresh reviewer rejected the first responsive draft because the scene overlapped the non-diagnostic safety note at intermediate widths and clipped at 320 px. The shared layout now stacks through 760 px, shrinks safely at 320 px, and uses a one-column mobile report list.
- Direct Chromium captures at 320, 521, 700, and 1440 px show the corrected layout. Eleven frontend tests, the production build, and a zero-error browser console passed; the reviewer approved candidate `4d6380c2615d5e996f863048654c6c5b91808569` for the local visual layer.

## 2026-08-29 — Exact-candidate native WebMCP chain and public branch

- Exercised the final local application candidate through native `document.modelContext` in Codex's in-app browser: validate → screen → bounded filter → evidence → draft → visible cancel → `NO_RECEIPT` → redraft → visible browser confirmation → canonical receipt retrieval.
- The adversarial report instruction stayed untrusted evidence data. The agent result omitted the signed approval capability, and the tool catalog never exposed an approval, release, rejection, diagnosis, or reset operation.
- Browser confirmation created receipt `receipt_1f100f774733982a1f00`, bound to report `facility-alpha-2026-04`, run `run_2839fd771a623b0ddfe6`, evidence `ev_9bb63d8433f47024c2b6`, rules `R1` and `R7`, and `approval_source: BROWSER_CONFIRMATION`.
- Confirmed the responsive page at a real 1440 × 900 browser viewport after removing accidental mobile emulation from the test session; the app fills the landscape viewport.
- Published branch `codex/milkline-webmcp` at `8ba798b0cb35f14f81ef34b0fd173a36312a0a8e`. Render deployment, hosted restart, Chrome/ChatGPT proof, repeated supported-model evals, and the public video remain HOLD.
