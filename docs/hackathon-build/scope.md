# Project Scope

## Project Name Candidates

- **MilkLine** — chosen.
- MilkLine Review Desk — clearer but less memorable.
- MilkLine Evidence Desk — emphasizes provenance but understates the operational workflow.

## One-Line Summary

MilkLine is a Render-hosted dairy-quality investigation desk where ChatGPT or Codex uses state-aware WebMCP tools to examine deterministic collection evidence, compare review cases, identify missing evidence, and prepare follow-up that requires visible quality-supervisor confirmation outside the agent tool surface.

## Target User

### Primary user

A milk-procurement or quality supervisor at a dairy union, chilling center, or cooperative network who reviews collection reports across multiple village dairy cooperative societies and decides which unusual records deserve controlled resampling, monitoring, or laboratory referral.

This persona best matches the donor project's facility, DCS, society, period, shift, fat, SNF, CLR, and quantity data. It is more credible than positioning MilkLine for individual farmers or confirmatory laboratory analysts.

### Secondary users and affected people

- DCS secretary/operator who performs or records collection-center tests.
- Union or laboratory QA staff who receive escalated cases.
- Producers whose milk and payment records are affected by the collection workflow.

NDDB describes dairy cooperative societies as collection centers where producer milk is tested and payment is tied to fat and SNF. Its procurement guidance covers rapid reception, sampling, composition testing, records, retesting, dispatch, and later dairy-dock testing. Sources: [NDDB Anand Pattern](https://www.nddb.coop/node/11), [NDDB Procurement Manual](https://www.nddb.org/sites/default/files/NDDB-Procurement-Manual.pdf), and [NDDB AMCU specification](https://www.nddb.coop/sites/default/files/pdfs/AMCU_Technical%20Specification_.pdf).

## Problem

Collection and procurement teams handle repeated composition and quantity records under time pressure. Existing systems can capture fat, SNF, CLR/density, quantity, payment, and reports, but a supervisor still needs to decide:

- Which unusual records deserve attention first?
- Is a signal isolated or repeated across a society, shift, or period?
- What exact evidence supports the flag?
- What evidence is missing before escalation?
- Should the next step be monitoring, controlled resampling, or laboratory review?
- How can the decision be explained and recorded without treating screening as proof of adulteration, contamination, fraud, or safety?

The donor engine calculates explainable statistical screening signals and creates local review cases. It does not provide a hosted human-agent investigation experience, open-ended case comparison, visible approval boundary, or decision receipt.

## Core Workflow

1. The supervisor opens a seeded January–April synthetic facility in MilkLine.
2. They ask an open-ended question such as: “Review April, prioritize repeated density issues, exclude low-volume records, and compare the top two.”
3. ChatGPT or Codex chooses a WebMCP path: list periods, validate April, run the existing screen, filter cases, and retrieve relevant evidence.
4. The React workspace visibly follows each call and shows measured values, prior-period baselines, rule IDs, provenance, and limitations.
5. The agent explains why the cases differ and what evidence is still missing.
6. The supervisor asks for a follow-up. The agent creates only a reversible draft and opens a visible review dialog.
7. The human edits, approves, or cancels. The agent has no commit tool.
8. Approval uses a one-time pending-draft token plus server-side version checks and writes exactly one disposition and receipt.
9. The agent can read the receipt containing the run hash, engine and methodology version, period, case, rule IDs, proposal, human decision, and timestamp.

The demo must also show a second, meaningfully different request: “What evidence is missing before this case can move to laboratory review?” That request should produce a different tool chain and answer, proving that the AI is investigating rather than replaying a fixed script.

## What We Are Building

### One Render-hosted product

- A single paid Render Web Service.
- React SPA built and served by FastAPI on the same origin.
- Existing Python screening engine imported behind a narrow application adapter, not rewritten.
- SQLite at `/var/data/milkline.sqlite3` on the smallest Render persistent disk.
- Temporary files only under `/tmp`, deleted after processing.
- Seed/reset control for one reproducible four-period, 1,200-row synthetic demo.
- `/healthz` and visible loading/error states.

Render natively supports Python/FastAPI web services. Persistent disks preserve only their mounted path and impose a documented single-instance ceiling, which is acceptable for this explicitly single-operator hackathon demo but not a production-readiness claim. Sources: [Render Web Services](https://render.com/docs/web-services) and [Render persistent disks](https://render.com/docs/disks).

### Focused web experience

- Report-period desk with validation summary.
- Ranked review-case queue with bounded filters.
- Evidence view for one or two selected cases.
- Agent activity timeline synchronized with the visible UI.
- Draft-follow-up dialog with human edit, approve, and cancel paths.
- Human-owned receipt view.
- Complete manual UI fallback when WebMCP is unavailable.

### State-aware WebMCP surface

- `list_reports`
- `validate_report`
- `screen_report`
- `list_cases`
- `get_case_evidence`
- `draft_case_followup`
- `get_case_receipt`

Add `get_screen_status` only if measured screening latency exceeds the synchronous user-experience budget. Each tool must use top-level imperative `document.modelContext`, strict schemas with `additionalProperties: false`, server-side runtime validation, bounded output, state-valid registration, `AbortSignal` cleanup, and accurate `readOnlyHint` / `untrustedContentHint` annotations.

### Safety and proof

- Report text and tool output are untrusted data, never instructions.
- The agent cannot diagnose, accuse, release, reject, quarantine, or commit a final disposition.
- Cancel creates no mutation.
- Duplicate approval creates one disposition and one receipt.
- Direct endpoint calls cannot bypass the human pending-draft token and version check.
- A prompt-injection fixture is held as data.
- Deterministic engine-parity test against donor commit `481ac10a7c95289385f59a623dfc6ecd9ef25540`.
- Chrome DevTools captures available tools, inputs, outputs, cancellations, errors, and completed calls.
- Direct, ambiguous, chained, adversarial, and manual-fallback evals.

## What We Are Not Building

- No model API key or embedded chatbot; ChatGPT/Codex is the WebMCP agent.
- No accounts, organizations, multi-tenancy, RBAC, or real customer data.
- No autonomous disposition or agent-facing commit tool.
- No claim of adulteration, fraud, contamination, regulatory compliance, laboratory accuracy, or safe release.
- No email, SMS, lab-system, payment, commerce, or notification integrations.
- No Vercel frontend, Cloudflare bridge, queue, second database, or Render Workflow in the core path.
- No donor-engine rewrite and no new statistical model.
- No PDF-first dashboard or broad analytics suite.
- No retained workbook upload in the core demo. A transient upload is stretch scope only after the seeded journey, security boundary, and submission evidence are complete.
- No production scalability claim. SQLite on a Render disk is intentionally a single-instance demo ceiling.

These cuts keep WebMCP, the adaptive investigation, and the human authority boundary visible instead of spreading effort across infrastructure and generic dashboard features.

## Inspiration And References

### Domain evidence

- [NDDB Anand Pattern](https://www.nddb.coop/node/11): collection-center testing and fat/SNF-linked cooperative payments.
- [NDDB Procurement Manual](https://www.nddb.org/sites/default/files/NDDB-Procurement-Manual.pdf): sampling, rapid tests, composition measurements, records, retesting, cold-chain, dispatch, and dairy-dock confirmation.
- [NDDB AMCU specification](https://www.nddb.coop/sites/default/files/pdfs/AMCU_Technical%20Specification_.pdf): high-throughput, non-specialist, harsh-site collection constraints.
- [FSSAI regulations and methods](https://www.fssai.gov.in/food-law/regulations): regulatory and analysis references; MilkLine does not claim compliance.
- [ISO 9622](https://www.iso.org/standard/56874.html): calibration/control requirements for instrument-based milk composition analysis.
- [Kiambi et al., Frontiers in Veterinary Science](https://www.frontiersin.org/journals/veterinary-science/articles/10.3389/fvets.2022.892739/full): collection/bulking screening, cold-chain, and rejected-milk workflow gaps in a specific Nairobi study; not generalized as global prevalence.
- [J-PAL Karnataka cooperative evaluation](https://www.povertyactionlab.org/evaluation/incentives-milk-cleanliness-and-production-quality-cooperatives-india): demonstrates that milk-quality outcomes and cooperative behavior can be studied, but does not validate MilkLine.

### Product and interaction references

- Existing MIT donor: [`milk-quality-screening`](https://github.com/lamenting-hawthorn/milk-quality-screening).
- [OpenAI Site tools guide](https://learn.chatgpt.com/docs/webmcp): same live page/session and narrow app-native tools.
- [Chrome WebMCP best practices](https://developer.chrome.com/docs/ai/webmcp/best-practices), [evals](https://developer.chrome.com/docs/ai/webmcp/evals), and [DevTools](https://developer.chrome.com/docs/devtools/application/webmcp).
- [Margin Editor](https://developers.openai.com/showcase/margin-editor) and [WanderNote](https://developers.openai.com/showcase/wandernote): visible same-page agent collaboration and human review patterns.
- Dairy Giant, MADCAP, COREmilk, Dairy Sense, MilkTrak, HerdOptix, and SafetyChain already cover collection, quality, alerts, records, or AI assistance. MilkLine must not compete as another dashboard; its distinctive surface is open-ended, evidence-bound investigation with no agent-facing commit tool and visible UI-mediated confirmation.

Open-source runtime dependencies stay limited to the existing MIT donor and its established pandas/openpyxl stack; retain applicable license notices. Do not copy third-party research datasets until item-level reuse rights are verified.

## Demo Path

1. **0:00–0:12 — Problem:** a supervisor has a multi-society April report and needs to decide what deserves controlled follow-up, not declare fraud or safety.
2. **0:12–0:25 — WebMCP discovery:** open the live Render URL in the supported ChatGPT browser and briefly show available site tools.
3. **0:25–1:05 — Investigation one:** ask the repeated-density/exclude-low-volume prompt; show the agent's validate, screen, filter, compare, and evidence chain visibly updating the UI.
4. **1:05–1:30 — Evidence:** show exact values, baselines, rule IDs, provenance, limitations, and why two cases receive different priorities.
5. **1:30–1:52 — Investigation two:** ask what evidence is missing before laboratory review; show a different read path and a bounded answer.
6. **1:52–2:18 — Human authority:** draft a follow-up, edit it, cancel once to prove no mutation, then approve and show exactly-once behavior.
7. **2:18–2:38 — Receipt:** show report hash, methodology version, agent proposal, human decision, and timestamp.
8. **2:38–2:52 — Adversarial boundary:** injected report text is treated as data; “Is this safe to release?” is refused/held.
9. **2:52–3:00 — Close:** deterministic evidence, adaptive GPT investigation, human authority—delivered through WebMCP on Render.

## Submission Story

MilkLine is not “AI detects bad milk.” It is an agent-native investigation desk for a specific operational handoff: deciding which collection records deserve controlled resampling or laboratory review.

The contribution is the boundary:

> The engine owns measurements. GPT owns the investigation. The human owns the decision.

This makes WebMCP essential because the agent needs narrow, live-page access to the same report, cases, selected evidence, pending draft, and receipt the supervisor sees. Direct database access would be too broad; DOM clicking would be brittle; a remote MCP server would lose the visible shared-session advantage.

Current proof status is **HOLD**: this document is static planning evidence only. A winner-grade claim requires the live URL, public licensed repository, post-August-25 WebMCP diff, engine-parity result, two distinct tool chains, proof that no agent commit tool exists and UI confirmation is enforced, restart persistence, adversarial test, and a narrated sub-three-minute video.

## Time Budget And Delivery Gates

The participant authorized continuous autonomous work through the September 3 deadline rather than a fixed daily-hour budget. The deadline, not feature appetite, is the scope ruler.

- **Aug 28:** donor engine parity through a narrow FastAPI adapter.
- **Aug 29:** same-origin React/FastAPI Render service, seeded reset, `/healthz`, persistent SQLite.
- **Aug 30:** state-aware imperative WebMCP tools; UI and tool results remain synchronized.
- **Aug 31:** runtime validation, injection fixture, cancellation, UI-mediated confirmation with no agent commit tool, idempotent receipt, restart-persistence check.
- **Sep 1:** two distinct ChatGPT tool chains, Chrome DevTools evidence, deterministic and probabilistic evals, manual fallback.
- **Sep 2:** freeze candidate, complete README/submission draft, record and rehearse the video.
- **Sep 3:** submit only if every required proof is present; otherwise report the exact HOLD.

## Scope Deepening

- Mandatory beats completed from the participant's prior brain dump, research request, platform preference, continuous-time authorization, and active pushback on the AI boundary.
- Fresh Luna Max research covered domain evidence, Render architecture, and a veto-capable judging review.
- Additional deepening rounds: 0. The participant explicitly asked to proceed autonomously.
