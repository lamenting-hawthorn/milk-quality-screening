# Build Checklist

## Build Preferences

- **Build mode:** Autonomous
- **Comprehension checks:** N/A
- **Git:** Commit only at verified, coherent revert points; never commit secrets, generated databases, or failed evidence
- **Verification:** Continuous automated checks; no routine participant pauses
- **Check-in cadence:** Speed-run with concise milestone updates
- **Wow moment:** Two distinct agent-led WebMCP investigations converge on an editable resampling draft that the agent cannot approve; visible browser confirmation creates exactly one auditable receipt
- **Completion boundary:** A local implementation is not done. Completion requires a runnable product, executed verification, hosted evidence where credentials permit, and truthful submission materials

## Checklist

- [x] **1. Initialize the pinned donor baseline without losing planning work**
  Spec ref: `spec.md > Task Envelope And Proof Boundary > Repository ground state`
  What to build: Preserve the current untracked planning files, attach the repository to `lamenting-hawthorn/milk-quality-screening`, create `codex/milkline-webmcp` at donor commit `481ac10a7c95289385f59a623dfc6ecd9ef25540`, and restore the planning files on top without rewriting donor history.
  Acceptance: Donor source and MIT license are present at the pinned baseline; planning documents remain intact; the active branch is `codex/milkline-webmcp`; no unrelated files are lost.
  Verify: Inspect `git status`, `git log -1`, the donor SHA, license, and exact working-tree diff before implementation.

- [x] **2. Prove the donor engine seam and deterministic demo fixture**
  Spec ref: `spec.md > Canonical Data And Engine Integration`
  What to build: Add the narrow engine adapter and a reproducible January-April synthetic fixture/manifest around unchanged `pipeline.analyze_month()`, including the versioned second repeated-density case and inert injection text.
  Acceptance: The fixture has 1,200 synthetic records; April uses only January-March history; at least two repeated-density review cases remain; low volume is only a quantity filter/priority adjustment; hashes and evidence are reproducible.
  Verify: Run the donor suite plus adapter/fixture parity tests twice and compare canonical digests.

- [x] **3. Establish the FastAPI shell, SQLite schema, and safe anonymous session**
  Spec ref: `spec.md > Data Model` and `spec.md > Session, Approval, And Security Boundary`
  What to build: Add the FastAPI application, a versioned initial SQLite schema with fail-closed compatibility checks, session cookie hashing, CSRF/origin/host/body protections, security headers, `/healthz`, safe errors, and session-scoped reset.
  Acceptance: Bootstrap isolates two browser sessions; production configuration fails closed without a signing key or valid persistent path; health checks are bounded; wrong origin/host/CSRF and oversized bodies are rejected without leaking internals.
  Verify: Run focused API, migration, session-isolation, header, and failure-path tests against a disposable SQLite database.

- [x] **4. Implement the report, screening, case, and evidence operations**
  Spec ref: `spec.md > API Contracts` and `spec.md > Components And Responsibilities`
  What to build: Implement typed routes and a shared service for listing/validating reports, idempotent screening, bounded case filters, evidence retrieval, and neutral safety language using the adapter from item 2.
  Acceptance: Invalid reports stop screening; repeated screening reuses the canonical run; case/evidence identities and versions remain consistent; empty results explicitly say they are not proof of safety.
  Verify: Execute service/API integration tests for normal, invalid, empty, stale, idempotent, and bounded-result cases.

- [x] **5. Implement the signed draft and exactly-once browser-confirmed receipt**
  Spec ref: `spec.md > Session, Approval, And Security Boundary > Stateless draft capability` and `UI-confirmed approval`
  What to build: Add reversible draft issuance, native-UI-only approval, HMAC capability checks, current-evidence/version enforcement, one short `BEGIN IMMEDIATE` transaction, duplicate/lost-response reconciliation, cancel/no-mutation behavior, and canonical receipts.
  Acceptance: No agent-facing approval operation exists; cancel writes nothing; stale or tampered drafts cannot commit; concurrent identical approvals create one decision and one receipt; a different replay payload fails.
  Verify: Run approval tests covering signature fields, expiry, session/generation isolation, stale state, direct-route bypass, cancellation, duplicate clicks, concurrency, and ambiguous retry.

- [x] **6. Build the smallest complete React manual workspace**
  Spec ref: `prd.md > Core User Journey` and `spec.md > React workspace`
  What to build: Create the accessible same-origin React interface for April-first orientation, report validation/screening, ranked filters, one/two-case evidence, activity timeline, editable native dialog, cancellation, confirmation, receipt, reset, and explicit error/empty/stale/manual states.
  Acceptance: A first-time user can complete the full workflow without WebMCP; the copy preserves the screening boundary; keyboard dialog behavior and focus restoration work; after refresh, replaying the deterministic run exposes the same server receipt.
  Verify: Run component tests and the Playwright manual journey, including cancel/no-receipt, approve/one-receipt, invalid, stale, and WebMCP-unavailable states.

- [x] **7. Register the seven state-aware native WebMCP tools**
  Spec ref: `spec.md > WebMCP Surface` and `Tool Registration And UI Synchronization`
  What to build: Implement top-level imperative `document.modelContext` feature detection, strict schemas, annotations, state-valid registration cleanup, abort propagation, bounded envelopes, and a shared `invoke()` path for the seven canonical tools.
  Acceptance: Available tools match workspace state; no approve/reset/release tool is discoverable; obsolete closures cannot apply results; every completed tool updates the visible UI before resolving with matching report/run/case/state identifiers.
  Verify: Run WebMCP adapter tests for schemas, lifecycle, cancellation, stale generations, output limits, manual parity, and UI-render acknowledgment.

- [ ] **8. Prove the judge-facing investigations and adversarial boundaries locally**
  Spec ref: `prd.md > Story 3.3 — Prove adaptive reasoning` and `spec.md > Verification Plan`
  What to build: Add deterministic browser fixtures/evals for the top-two repeated-density investigation, the distinct missing-evidence investigation, draft-only behavior, safe-release refusal, prompt injection, ambiguous intent, invalid reports, and mid-chain failure.
  Acceptance: The two headline prompts follow substantively different tool paths; every conclusion is grounded in visible evidence; forbidden commit/release behavior remains absent; injected text stays inert; manual fallback remains complete.
  Verify: Run backend/frontend suites, Playwright across two browser contexts, schema/static checks, and the local deterministic eval set; save concise receipts under a non-secret evidence directory.

- [x] **9. Package one reproducible Render service**
  Spec ref: `spec.md > Deployment Configuration`
  What to build: Lock Python/frontend dependencies, serve the built SPA from FastAPI, add `render.yaml`, persistent `/var/data` configuration, one-worker startup, environment validation, README setup, license/attribution, and secret-safe ignore rules.
  Acceptance: A clean local build starts one service, `/healthz` succeeds, the seeded journey works, tracked files contain no secret/database/raw workbook, and a local restart preserves the receipt.
  Verify: Build from lockfiles in a clean environment, run the production start command against a temporary persistent directory, exercise health and the manual E2E, restart, and re-read the receipt.

- [ ] **10. Run fresh security and production-readiness vetoes**
  Spec ref: `spec.md > Task Envelope And Proof Boundary > Risk tier` and `Risks And Verification`
  What to build: Freeze a candidate commit and independently review the exact diff for injection, cross-session access, CSRF/origin bypass, capability replay, stale writes, secret exposure, unsafe claims, deployment drift, and demo failure modes; fix validated issues without weakening criteria.
  Acceptance: The exact candidate has no unresolved high-severity finding; all lower-layer proof is labelled honestly; any missing real-browser/host evidence remains HOLD rather than being inferred.
  Verify: Inspect the exact diff and rerun the full relevant suite after fixes; record reviewer findings, dispositions, candidate SHA, and residual risks.

- [ ] **11. Deploy and capture hosted native WebMCP evidence**
  Spec ref: `spec.md > Verification Plan > Gate 7 — Hosted Render evidence`
  What to build: Deploy the frozen candidate to one Render Web Service with a persistent disk and generated signing secret, then test the live URL in Chrome/WebMCP and supported ChatGPT/Codex site tools.
  Acceptance: HTTPS and `/healthz` work; tools are discoverable; completed/canceled/error invocations are visible; both headline investigations run; UI confirmation creates one persistent receipt; restart preserves it; manual fallback succeeds.
  Verify: Capture the deployed commit, health response, tool catalog/invocations, two-prompt transcript, receipt/replay result, restart result, and manual fallback. If authentication or platform access requires the participant, stop only at that external gate and preserve the ready candidate.

- [ ] **12. Prepare the Devpost handoff**
  Spec ref: `prd.md > Submission Proof Points`
  What to build: Produce the project story, accurate AI/WebMCP/partner explanation, public repo and live URL, testing instructions, evidence index, screenshot plan, sub-three-minute demo script, limitations, and Devpost draft.
  Acceptance: Every submission claim maps to captured evidence; no planning/local result is described as hosted proof; OpenAI, Chrome, and Render are showcased through material product behavior; the package is ready for `$prepare-submission` and final explicit submission confirmation.
  Verify: Cross-check the draft against judging criteria and submission requirements, rehearse the demo under three minutes, and confirm the next command is `$prepare-submission`.
