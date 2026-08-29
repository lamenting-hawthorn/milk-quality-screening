# MilkLine Evidence Ledger

Snapshot: 2026-08-28. This ledger separates what was directly verified from what still requires a public host or supported WebMCP agent.

## Candidate

- Application candidate: `4d6380c2615d5e996f863048654c6c5b91808569`
- Branch: `codex/milkline-webmcp`
- Donor baseline: `481ac10a7c95289385f59a623dfc6ecd9ef25540`
- Fixture: `milkline-v1`, 1,200 synthetic records, January–April 2026
- Render topology: one Python Web Service, one worker, one instance, 1 GB disk at `/var/data`, automatic deploys off

## Verified Locally

| Layer | Check | Result |
| --- | --- | --- |
| Static | Ruff over repository | Passed |
| Unit/local integration | Donor, adapter, API, session, approval, database, security, eval-contract tests | 110 passed; one Starlette TestClient deprecation warning |
| Frontend unit | WebMCP lifecycle/output, React approval recovery, and truthful evidence-scene states | 11 passed |
| Build | TypeScript plus Vite production bundle | Passed |
| Deployment contract | `render.yaml` against current Render JSON schema | Passed |
| Fresh checkout | Locked Python install, locked Node install, production web bundle | Passed |
| Local runtime | `/healthz`, document, assets, favicon, security headers | Passed |
| Manual real browser | exact-candidate validate → screen → filter → evidence → draft → cancel/no receipt → redraft → confirm → receipt | Passed in Chromium; trace captured |
| Local restart | receipt before and after Uvicorn restart on the same SQLite path | Same ID: `receipt_16dbf099aaa4bddcdf93` |
| Browser runtime | console after complete journey | 0 errors, 0 warnings |
| Fresh security/readiness veto | executable candidate `93c04df`; exact diff, adversarial boundaries, claims, and demo path | Local GO; hosted/release gates remain HOLD |
| Responsive visual veto | evidence-state candidate `4d6380c`; 320, 521, 700, and 1440 px renders plus invalid-report state | Local GO after overlap, clipping, and error-state fixes |
| Native WebMCP discovery | Codex in-app browser against the final local bundle | State-valid catalogs observed from 2 to 6 tools; no approve/reset/release tool |
| Native WebMCP execution | Codex in-app browser against the immediately preceding candidate | Validate, screen, filter, inspect, draft, cancel, and no-receipt calls passed with synchronized UI |
| Final browser states | Current bundle in Codex in-app browser | Invalid report stopped visibly; empty result carried non-safety caution; receipt displayed period, method, engine, rules, and anonymous identity |

The backend suite includes direct negative coverage for wrong or missing Origin, Host, CSRF token, session generation, content type, duplicate JSON keys, a deeply nested body under the byte cap, streaming oversize input, rate limiting, cross-session capability use, stale evidence and engine versions, cancellation, replay with changed wording, concurrent identical approvals, reset revocation, production configuration, required schema/index health, and lost-response receipt recovery.

The frontend suite includes strict tool schemas, state-valid tool catalogs, registration abort signals, own-key validation, private-field stripping, result-size bounds, dialog confirmation, cancel/no-receipt, and approval-response recovery by canonical receipt lookup.

## Local Visual Assets

- `output/playwright/milkline-draft.png` — editable “Not recorded” browser dialog.
- `output/playwright/milkline-receipt.png` — evidence workspace and browser-confirmed receipt.
- `output/playwright/milkline-final-receipt.png` — restart-recovered receipt state.
- `.playwright-cli/page-2026-08-28T17-08-11-527Z.png` — exact-candidate (`93c04df`) confirmed-receipt viewport.
- `.playwright-cli/traces/trace-1787936721549.trace` — exact-candidate Chromium trace covering cancel/no-receipt and confirm/one-receipt behavior; paired network log is in the same directory.

These are local manual-browser captures. Replace or supplement them with hosted/native-WebMCP captures for the final Devpost entry.

## Explicit HOLD Gates

- Candidate branch publicly visible at the exact reviewed commit.
- Render HTTPS URL built from that branch and exact deployed-commit receipt.
- Render persistent-disk receipt recovery after a platform restart.
- Final-candidate native invocation in Chrome with WebMCP testing enabled (local Codex in-app browser discovery is proven; the preceding candidate's native call chain passed).
- Two repeated runs of each probabilistic eval against a supported ChatGPT/Codex client; record tool chains and failure rate rather than inventing a score.
- Chrome DevTools WebMCP catalog/invocation/error captures.
- Hosted manual fallback journey.
- Public YouTube video with audio under three minutes.

Until those gates are captured, the project is locally runnable, native-WebMCP-discoverable in the Codex in-app browser, and packaged, but it is not claimed as hosted or Chrome/ChatGPT verified.
