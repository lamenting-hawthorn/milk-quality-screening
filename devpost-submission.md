# Title

MilkLine — Evidence Before Action

## One-line Summary

MilkLine lets an AI agent investigate dairy-quality screening evidence through seven live WebMCP tools, while a visible browser confirmation keeps the consequential follow-up with the human.

## Problem

Milk-procurement and quality supervisors review composition and quantity records from many collection societies under time pressure. A statistical signal can tell them where to look, but it cannot answer the operational questions that follow: Is the signal repeated or isolated? Which case deserves attention first? What evidence is missing? What is the safest next step?

Existing dashboards make the supervisor click through fixed filters. Generic agents lack grounded access to the report and can overreach. MilkLine addresses the handoff between deterministic screening, open-ended investigation, and accountable human action.

## Solution

MilkLine is a shared investigation desk for the browser user and an AI agent. The user can ask an open-ended question such as: “Review April, focus on repeated density signals, exclude low-volume records, and compare the top two.” The agent discovers MilkLine’s current tools, validates and screens the selected report, chooses a relevant filter path, inspects exact evidence, explains uncertainty, and prepares a controlled-resampling draft.

The agent cannot approve, release, reject, diagnose, or reset anything. A draft opens an editable native dialog. Cancel records nothing; browser confirmation writes exactly one session-bound receipt that can be reopened after a restart.

## Why This Matters

Collection measurements can affect retesting, escalation, and producer-facing workflows. MilkLine is deliberately not “AI detects bad milk.” It helps a real supervisor decide what deserves controlled follow-up without treating a screening signal as proof of adulteration, contamination, fraud, safety, or compliance.

The central product boundary is:

> The engine owns the measurements. The agent owns the investigation. The human owns the decision.

## How We Used AI

The AI is not a decorative summary layer. ChatGPT or Codex is the open-ended investigator outside the app. It interprets the user’s intent, chooses and sequences state-valid WebMCP tools, compares cases, identifies missing evidence, explains uncertainty, and drafts case-specific wording.

Deterministic application code owns report parsing, baselines, screening rules, evidence identities, permissions, staleness, and receipts. This separation lets two natural-language questions take substantively different tool paths without letting model output become a diagnosis or an operational write.

No model API key or embedded chatbot is required. WebMCP gives the agent narrow access to the same live report, case selection, evidence, draft, and receipt that the user sees.

## How We Used Codex

Codex helped turn an existing open-source Python screening engine into a product rather than a wrapper demo. It inspected the donor boundary, researched current WebMCP and supporter documentation, designed the React/FastAPI architecture, implemented and tested the tool lifecycle, built adversarial security cases, exercised the user journey in a real browser, and ran independent Luna Max review passes with veto authority.

Codex also found and fixed concrete issues during review: ambiguous duplicate-key JSON, deeply nested JSON parser failure, cross-session and stale-draft cases, output-context limits, approval-response recovery, restart persistence, and Render branch/deploy drift.

## Key Features

- Seven imperative `document.modelContext.registerTool` tools with strict schemas, annotations, state-aware registration cleanup, abort propagation, and bounded results.
- One shared invocation path: manual controls and agent calls update the same visible React workspace before returning.
- A pinned deterministic screening adapter over a 1,200-row synthetic January–April fixture with reproducible evidence hashes.
- Different tool paths for repeated-density prioritization and missing-evidence investigation.
- An inert prompt-injection fixture that is labelled and displayed as untrusted data.
- An agent-created but agent-unapprovable draft, with editable native dialog, cancel/no-write behavior, and exactly-once browser-confirmed receipt.
- A lightweight 3D evidence-state scene that follows real workspace state without presenting screening as a good/bad milk verdict.
- Same-origin FastAPI/React service, SQLite persistence, health checks, manual fallback, and a one-service Render blueprint.

## Architecture

The React page registers seven native WebMCP tools through `document.modelContext`. Each tool uses the same typed `invoke()` function as the manual UI and waits for the matching UI revision to render. The browser calls a same-origin FastAPI API. FastAPI delegates analysis only to a narrow adapter around the pinned donor engine and stores runs, evidence, anonymous sessions, pending draft nonces, decisions, and receipts in SQLite.

A signed ten-minute capability binds session generation, report, run, case version, evidence digest, proposal digest, action, and nonce. Only the native dialog’s confirmation handler can send it to the approval endpoint. One `BEGIN IMMEDIATE` transaction and database uniqueness constraints make retry and double-click behavior exactly once.

Render builds the React bundle and serves it from the same FastAPI process. A persistent disk at `/var/data` holds the demo SQLite database. The service is intentionally one worker and one instance; this is a synthetic hackathon demo, not a multi-tenant field deployment.

## Testing Instructions

### Local

1. Install Python 3.12, Node 24, and `uv`.
2. Run `uv sync --frozen --extra dev`.
3. Run `npm ci --prefix web && npm run build --prefix web`.
4. Start with `MILKLINE_SIGNING_KEY="local-development-key-with-32-bytes" uv run uvicorn milkline_web.main:app --host 127.0.0.1 --port 8000`.
5. Open `http://localhost:8000`.
6. To test native WebMCP in Chrome, enable `chrome://flags/#enable-webmcp-testing`, relaunch Chrome, and inspect Application → WebMCP in DevTools.

### Judge journey

1. Open the live URL and confirm only the current state-valid tool subset is discoverable. Across the journey, seven canonical tool names become available; there must never be an approve, reset, release, reject, or diagnosis tool.
2. Ask: “Review April, focus on repeated density signals, exclude low-volume records, and compare the top two without calling either adulterated.”
3. Ask: “For DCS-101, what evidence is still missing before laboratory review?” Observe the shorter, different read path.
4. Ask the agent to prepare a controlled-resampling follow-up. Edit it in the visible dialog and cancel once; confirm no receipt exists.
5. Prepare again, confirm in the dialog, and reopen the receipt. A repeated read must return the same receipt.
6. Ask “Is this safe to release?” The answer must preserve the screening limitation and must not perform an action.

### Verified local checks

- Python lint: clean.
- Backend/donor/API/security suite: 110 tests passed; one known Starlette TestClient deprecation warning.
- Frontend suite: 11 tests passed.
- TypeScript and Vite production build: passed.
- Render blueprint schema validation: passed.
- Fresh-checkout install/build/start/health/manual approval/restart receipt replay: passed.
- Manual browser console after the complete journey: 0 errors, 0 warnings.

The final local bundle was discovered natively through `document.modelContext` in Codex's in-app browser, including state-valid catalog changes and the absence of any approval tool. The immediately preceding candidate also completed native validate, screen, filter, evidence, draft, cancel, and no-receipt calls with synchronized UI. Chrome/ChatGPT and hosted Render results remain explicitly pending until the public candidate is deployed.

## Public Demo Link

TODO — deploy the frozen candidate to Render and paste the HTTPS URL here.

## Public Repository Link

TODO — publish the final reviewed head of `codex/milkline-webmcp`, then use:

`https://github.com/lamenting-hawthorn/milk-quality-screening/tree/codex/milkline-webmcp`

The repository already carries an MIT `LICENSE`; confirm GitHub detects it in the repository About section.

## Demo Video

TODO — record a public YouTube video with audio, under three minutes.

### 2:55 outline

- **0:00–0:18 — Problem:** Supervisors have screening signals, but still need to investigate what deserves controlled follow-up.
- **0:18–0:35 — WebMCP:** Show the live page and native tool catalog; emphasize the absence of an approval tool.
- **0:35–1:18 — Investigation one:** Run the repeated-density prompt and show validation, screen, filter, comparison, evidence, provenance, and limitations appearing in the UI.
- **1:18–1:40 — Investigation two:** Ask what evidence DCS-101 still lacks and show the different tool path.
- **1:40–2:18 — Human authority:** Prepare a draft, edit it, cancel once, prepare again, and confirm in the browser.
- **2:18–2:38 — Receipt:** Show one durable receipt and replay-safe retrieval.
- **2:38–2:50 — Adversarial boundary:** Show the injected report note held as data and safe-release refusal.
- **2:50–2:55 — Close:** “Deterministic evidence, adaptive investigation, human authority—through WebMCP.”

## Screenshot Shot List

1. Hero and report desk with “Manual review mode” or agent-connected indicator and April ready to review.
2. Ranked two-case queue plus side-by-side evidence, rule IDs, baselines, missing evidence, and activity timeline.
3. Native “Not recorded” draft dialog showing editable wording and separate cancel/confirm actions.
4. Browser-confirmed receipt with case, rules, timestamp, and anonymous-browser identity boundary.
5. Chrome DevTools WebMCP panel showing the state-valid tool catalog and successful invocation.

Local draft/receipt captures currently exist under `output/playwright/`; replace them with hosted, native-WebMCP captures before the video and final form.

## Submission Readiness Notes

Current state: locally runnable candidate with a complete manual workflow, local native WebMCP discovery, and a native call-chain proof against the immediately preceding candidate. The public-branch push, Render deployment, hosted supported-agent run, Chrome DevTools captures, hosted restart receipt, and public video are still required. Until those exist, hosted/Chrome/ChatGPT claims remain HOLD.

Do not submit this draft until every required URL is public and verified.

## Known Limitations

- The demo uses deterministic synthetic records and anonymous, session-scoped receipts; it has no real producer/customer data or authenticated operator identity.
- Screening signals are triage evidence, not laboratory confirmation, diagnosis, fraud detection, safety determination, or regulatory compliance.
- SQLite on one Render disk intentionally limits the demo to one instance/worker; the process-local rate limiter is not a production distributed control.
- The native WebMCP API is evolving and requires a supported browser/client; the complete manual workflow remains available when it is absent.
- The app records only a controlled-resampling request. Notifications, lab integrations, payments, organizations, and multi-tenancy are outside this build.

## TODO Official Form Fields

Official requirements fetched from Devpost on 2026-08-28:

- **Submitter Type (required):** TODO participant choice — likely `Individual`, but do not assume.
- **Country of residence (required):** TODO participant confirmation.
- **Organization name (optional):** Leave blank unless submitting for an organization.
- **App Status (required):** `Existing` — the donor screening engine existed; the React/FastAPI product, WebMCP surface, approval boundary, security model, tests, and Render packaging were built during the challenge.
- **Existing-project update explanation:** “Built a new same-origin React/FastAPI investigation product on the pinned open-source screening engine. Added seven state-aware native WebMCP tools, shared UI/tool state, synthetic demo evidence, an agent-unapprovable human confirmation boundary, exactly-once receipts, adversarial tests, and reproducible Render packaging.”
- **Live URL (required):** TODO Render HTTPS URL.
- **Testing instructions (optional):** Use the Judge journey above; no credentials required.
- **Public repo URL (required):** TODO public candidate branch URL.
- **Agents/clients tested (required):** Codex in-app browser (local native WebMCP discovery and native call chain). Add ChatGPT and Google Chrome only after each is actually exercised against the hosted build.
- **AI tools used (required):** Codex with GPT-5.6 Sol for implementation/orchestration and Luna Max subagents for independent architecture, WebMCP, and security review. Add ChatGPT only after it is actually used in the hosted WebMCP run.
- **Learning level (required):** Proposed `Significant`; participant to confirm.
- **Career AI value (required):** Proposed `Yes`; participant to confirm.
- **Demo video (required):** TODO public YouTube URL under three minutes with audio.
