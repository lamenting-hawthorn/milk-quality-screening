# WebMCP Project Reuse Audit

Snapshot: 2026-08-26. This is a read-only ideation audit, not a readiness claim.

## Method

- Refreshed the authenticated GitHub identity and repository inventory live.
- Screened every repository by ownership/fork status, visibility, license, recency, language, description, and product shape.
- Collapsed local worktrees, vendor checkouts, and duplicate clones into project families.
- Inspected README files, manifests, product surfaces, and existing MCP/WebMCP registrations for the strongest candidates.
- Classified reuse as direct reuse, architectural port, inspiration only, or excluded pending rights confirmation.

## Inventory Summary

- GitHub account: `lamenting-hawthorn`
- Repositories visible to the authenticated account: 58
- Original repositories: 45
  - Public originals: 17
  - Private originals: 28
- Forks: 13
- Existing WebMCP implementations found: 0
- Existing conventional MCP tool surface found: Reliant/Chorus

The local filesystem contains many additional clones and worktrees. They collapse into roughly 25 substantive project families; most extra Git roots are duplicate worktrees, upstream/vendor checkouts, or contribution branches rather than independent products.

## Reuse Rules

1. Prefer a public, owned, licensed repository created before the challenge, then add a clearly documented WebMCP extension after August 25.
2. A private project is usable only if ownership permits public release and an open-source license before submission.
3. Forks, assessments, collaborator-owned work, and employer/client material are inspiration-only unless explicit rights say otherwise.
4. Reuse bounded domain logic and proven workflows; do not copy whole unrelated systems into the submission.
5. Existing local, simulated, or test evidence remains exactly that. The submission must not relabel it as hosted or production proof.

## Ranked Directions

Scores are 1-5 against the official judging criteria. Delivery risk is relative to the September 3 deadline.

| Rank | Direction | Primary donor | WebMCP | Execution | Impact | Creativity | Delivery risk |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1 | MilkLine: agent-assisted dairy quality triage | `milk-quality-screening` | 5 | 4 | 5 | 5 | Medium |
| 2 | SafeStep: exactly-once transaction lab for web agents | `browserbench` + governed contracts | 5 | 4 | 4 | 5 | Medium-high |
| 3 | Reliant Web Review: human-agent consensus before shipping code | local Reliant/Chorus | 5 | 5 | 4 | 4 | Medium |
| 4 | Evidence Desk: permission and receipt console for WebMCP actions | `governed-agent-harness` + `SkillLoop` | 5 | 3 | 4 | 4 | High |
| 5 | TrustWiki: agent-accessible knowledge with provenance and retraction | `supermem`, `recall`, `percilie` | 4 | 4 | 4 | 3 | Medium |
| 6 | UGC Director: collaborative short-video production | `ugc-meme-agent` | 4 | 5 | 3 | 4 | Low-medium |
| 7 | ArenaForge WebMCP trials | local ArenaForge | 5 | 3 | 3 | 5 | High |
| 8 | Weather Market Safety Cockpit, paper mode only | `oculie` | 4 | 4 | 3 | 4 | High |

## Recommendation: MilkLine

### Problem

Dairy collection facilities already receive composition and volume reports, but staff often lack a reproducible way to decide which records deserve resampling or confirmatory testing. The existing screening engine produces explainable statistical signals and durable review cases without claiming to prove adulteration or fraud.

### Human-agent workflow

1. A human loads a deterministic synthetic collection report in the web app.
2. An agent calls a WebMCP tool to validate the report schema.
3. The agent runs the bounded screening workflow and lists evidence-backed review cases.
4. The agent explains why a case was flagged using only recorded evidence.
5. The agent prepares a resample or lab-follow-up action.
6. The human reviews and confirms the action in the visible UI.
7. The app records the disposition and shows an auditable receipt.

### Minimal WebMCP tools

- `validate_collection_report`
- `screen_reporting_period`
- `list_review_cases`
- `get_case_evidence`
- `draft_case_followup`
- `get_case_receipt`

The first four can be read-only. `draft_case_followup` creates only a reversible preview; it cannot approve or record a disposition. Approval remains an explicit human UI action, and `get_case_receipt` only reads the resulting record.

### Why WebMCP is essential

The agent receives structured, least-privilege domain tools from the web application instead of guessing through tables or receiving database access. The human remains in the product, sees evidence and proposed follow-up, and controls consequential decisions. That is a concrete human-agent collaboration rather than a chatbot wrapper.

### Honest demo boundary

Use deterministic synthetic data. Describe the output as statistical screening for human review, never laboratory confirmation, fraud detection, or deployed facility performance.

## Runner-up: SafeStep

Turn BrowserTransactionBench's synthetic message fixture into an interactive developer product. A WebMCP agent performs a send, the app injects a post-commit response loss, and the agent must reconcile visible state instead of blindly retrying. The human watches the durable-effect ledger and receives an independently derived receipt showing whether the action occurred exactly once.

This is the purest WebMCP demonstration and highly novel, but it risks looking like a benchmark rather than an end-user product. Frame it as a safety test bench for developers shipping agent-native transaction flows.

## Fastest Credible Option: Reliant Web Review

Reliant already has a polished Next.js product and a conventional MCP tool surface. Reuse its underlying review service and expose a minimal browser-native WebMCP surface: create a review from a synthetic diff, watch independent reviewers, inspect disagreements, and let the human accept or reject the merged verdict.

Risks: the local repository has no configured origin in the inspected checkout, ownership and licensing must be confirmed, and judge access cannot depend on local paid CLI subscriptions. A hosted demo mode with deterministic reviewers would be required.

## Other Project Families

### Direct reuse candidates

- `supermem` / `recall`: mature memory and retrieval foundations; common hackathon category, so novelty must come from provenance, consent, and retraction.
- `SkillLoop`: strong reviewed-learning workflow; better as a supporting review loop than the whole product.
- `governed-agent-harness`: excellent policy/evidence contracts, but its runtime and hosted surfaces are explicitly planned rather than implemented.
- `governed-agent-architecture`: usable runtime patterns, but broader than the deadline permits.
- `ugc-meme-agent`: highly demoable existing web app; public repository currently lacks a declared open-source license.
- `threetone-cms` / `threetone-sdk`: straightforward agent-native editorial tools, but a CMS integration is less distinctive.
- `m2star`: useful human-steered learning patterns, not itself a web application.
- `GPUresetwatchdog`: strong original utility but poorly matched to WebMCP and browser delivery.
- `oculie` / `openclaw-weather`: existing dashboard and agent loop; financial risk, live credentials, and simulated-performance boundaries make this a weaker hackathon choice.

### Private originals requiring an explicit public-release decision

- `anticipy-app`: inspiration only unless written rights permit public use; treat its consent and approval ideas as clean-room patterns.
- `percilie`: promising hosted knowledge product, but currently private.
- `Qmax`: README labels it private/internal; do not use without clear rights to publish and relicense.
- `auto-researchtrading`: private and finance-heavy; simulated results cannot be presented as live performance.
- `keep-notes-mcp`: relevant protocol history but too small and generic as the main idea.
- `narrative-navigator`, `dear-thought-stream`, `Zen-lab`, `crafted-page-life`, and related UI projects: possible design donors, not strong problem/workflow foundations.
- `OpenWeb4.0`, `ShipOS-Private`, `conductor-playground`, `threetone-docs`, `afterquery`, `Playground`, and other private prototypes: insufficient current evidence of a stronger WebMCP use case than the ranked options.

### Inspiration-only or excluded from direct reuse

- Forks: `trueforge`, `macos-harness`, `future-agi`, `brainy`, `lamenting-hawthorn-ECC`, `qm`, `superplane`, `buzz`, `ZizkaDB`, `hermes-agent`, `bitchat`, `timesfm-prediction`, `github-readme-stats`.
- Collaborative/third-party local projects: GCG, QM, On-Call Autopilot, Hiring Agent, Agendex assessment, PersonaPlex, Phaser Forge Hub, PureMac, FutureAGI contribution checkout, and TrueForge contribution checkout.
- ArenaForge and Reliant/Chorus may be usable local originals, but ownership, license, and public-release intent must be confirmed before direct reuse.

## Public Original GitHub Inventory

`supermem`, `milk-quality-screening`, `browserbench`, `governed-agent-harness`, `AI-Engineer-Voice-task`, `portfolio`, `SkillLoop`, `governed-agent-architecture`, `ugc-meme-agent`, `threetone-sdk`, `threetone-cms`, `GPUresetwatchdog`, `oculie`, `openclaw-weather`, `recall`, `visual-studio`, `m2star`.

## Private Original GitHub Inventory

`lamenting-hawthorn`, `anticipy-app`, `conductor-playground`, `threetone-docs`, `Qmax`, `afterquery`, `percilie`, `auto-researchtrading`, `ShipOS-Private`, `Playground`, `OpenWeb4.0`, `Visual-landing-page`, `Zen-lab`, `love-my-girl`, `connect-create`, `dear-thought-stream`, `ui-craft-android`, `hawthorn`, `narrative-navigator`, `Content-to-Share-card`, `Interactive-Assets`, `Lucie-`, `Portfolio-web1`, `GPU_reset_watchdog`, `keep-notes-mcp`, `crafted-page-life`, `ink-reverie-reborn`, `Ink-reverie`.

## Fork Inventory

`trueforge`, `macos-harness`, `future-agi`, `brainy`, `lamenting-hawthorn-ECC`, `qm`, `superplane`, `buzz`, `ZizkaDB`, `hermes-agent`, `bitchat`, `timesfm-prediction`, `github-readme-stats`.

## Decision

MilkLine was selected on 2026-08-27. The documentation, partner fit, tool strategy, verification plan, demo sequence, and delivery gates are recorded in [milkline-strategy.md](milkline-strategy.md).
