# Product Requirements Document

## Product Summary

MilkLine is an agent-native dairy-quality investigation desk for a milk-procurement or quality supervisor overseeing several village dairy cooperative societies. It helps the supervisor decide which collection records deserve controlled monitoring, resampling, or laboratory review without presenting statistical screening as proof of adulteration, fraud, contamination, safety, or regulatory compliance.

The product combines three distinct responsibilities:

- The existing screening engine supplies measured values, historical comparisons, screening signals, rule identifiers, and provenance.
- ChatGPT or Codex interprets an open-ended supervisory question, chooses an investigation path through MilkLine's WebMCP actions, compares relevant cases, explains uncertainty, identifies missing evidence, and prepares a reversible follow-up draft.
- The supervisor reviews the evidence and alone decides whether to cancel or record the follow-up.

The product promise is:

> The engine owns the measurements. GPT owns the investigation. The human owns the decision.

MilkLine is successful when a first-time judge can open the hosted product, understand the operational problem, watch two different AI-led investigations change the visible workspace, inspect the supporting evidence, stop an unsafe or stale action, and record one UI-confirmed follow-up with an auditable receipt in less than three minutes.

## Target User

### Primary user

A milk-procurement or quality supervisor at a dairy union, chilling center, or cooperative network who reviews collection records from multiple societies and decides what deserves controlled follow-up.

The supervisor is busy, may not be a statistician, and needs answers to practical questions:

- Which records should I inspect first?
- Is this a repeated pattern or an isolated reading?
- What measured evidence caused the case to appear?
- What important evidence is still missing?
- What is a proportionate next step that I can review and record?

### Secondary users

- A collection-center operator who may be asked to repeat sampling or verify a record.
- Union or laboratory quality staff who may later receive a human-approved referral.
- Producers whose records are affected and therefore require cautious, non-accusatory language and traceable decisions.

### User assumptions

- The core demonstration uses synthetic facility, society, and producer identifiers.
- No account or sign-in is required for the public demonstration.
- The user can complete the essential workflow with normal page controls even when WebMCP is unavailable.
- MilkLine supports screening and investigation; it does not replace laboratory testing, regulatory processes, or qualified human judgment.

## Product Principles

1. **Evidence before explanation.** Every recommendation must remain connected to measured values, the comparison period, rule identifiers, provenance, and stated limitations.
2. **Adaptive investigation, not a scripted answer.** Different supervisory questions should cause materially different evidence-gathering paths and answers.
3. **Human authority is visible.** The agent may prepare a draft but cannot record a disposition, approve a referral, or make a release decision.
4. **Screening language stays cautious.** The interface uses terms such as “review case,” “screening signal,” “missing evidence,” and “pending draft.” It never labels a producer or batch fraudulent, adulterated, contaminated, safe, or unsafe.
5. **The shared workspace tells the story.** As the agent works, the same report, filters, cases, evidence, and draft become visible to the human.
6. **Failure is safe and understandable.** Invalid data, stale evidence, cancellation, interruption, or repeated approval cannot silently create a consequential record.
7. **The demonstration is reproducible.** A reset returns the product to the same synthetic four-period scenario and known starting state.

## Core User Journey

### First arrival

1. The supervisor opens MilkLine and sees one synthetic facility with January through April available.
2. April is selected and ready to review. The page explains in one sentence that MilkLine prioritizes records for human investigation and cannot determine adulteration, safety, fraud, or compliance.
3. The primary action is “Review April.” A secondary option lets the user choose a different period. Advanced actions are not shown before they are relevant.
4. The page makes the interaction mode visible: “Agent-ready with WebMCP” or “Manual review mode.” Neither mode blocks the other.

### Open-ended investigation

5. The supervisor asks ChatGPT or Codex: “Review April, prioritize repeated density issues, exclude cases flagged only for low volume, and compare the top two.”
6. MilkLine visibly records the investigation steps as the agent checks available reports, validates April, runs screening, applies the requested focus, and retrieves evidence for the two selected cases.
7. The report desk, case queue, selected cases, and activity timeline update together. Each step names the period or case it affected and whether it completed, stopped, or needs attention.
8. The final comparison shows the two cases side by side, including measured values, prior-period comparison, fired screening rules, data source, missing evidence, and an explicit non-diagnostic limitation.
9. The agent explains why one case may deserve resampling before the other without saying either case proves wrongdoing or unsafe milk.

### A distinct second investigation

10. The supervisor asks: “What evidence is missing before this case can move to laboratory review?”
11. The agent starts from the selected case and gathers evidence relevant to readiness for further review. It does not rerun the complete first investigation unless the current state requires it.
12. The answer lists what is present, what is missing, and what cannot yet be concluded. If the necessary evidence is absent, MilkLine says that it cannot recommend the next escalation yet and names the missing evidence.
13. The activity timeline and result make it obvious that this second request followed a different path from the ranking-and-comparison request.

### Human-owned follow-up

14. The supervisor asks the agent to prepare the next step for one case.
15. MilkLine opens an editable draft containing the case, proposed action, reason, evidence summary, missing evidence, and cautionary note. The draft is visibly labelled “Not recorded—review and approve.”
16. The supervisor can edit the controlled-resampling request, approve it, or cancel. No irreversible choice is preselected.
17. On cancellation, the dialog closes and no disposition or receipt exists.
18. On approval, MilkLine records exactly one human decision and displays a receipt. Repeated clicks, refreshes, or retries show the same receipt rather than creating another decision.
19. The receipt identifies the report and case, screening rules, methodology and engine versions, the agent's proposal, the human-edited decision, a human-action marker, and the recorded time.

### Safe close

20. The supervisor can return to the queue, inspect the recorded status, and reopen the receipt.
21. Resetting the demonstration clearly warns that it will restore the synthetic scenario, then returns the page to the same starting state.

## Epics And User Stories

### Epic 1: Understand the desk immediately

#### Story 1.1 — First-use orientation

As a quality supervisor, I want to understand what MilkLine can and cannot decide so that I use its screening results appropriately.

Acceptance criteria:

- A fresh visit shows the synthetic facility, the selected April period, and one obvious “Review April” starting action without requiring setup or credentials.
- The first screen states that MilkLine prioritizes records for review and does not determine adulteration, fraud, contamination, safety, release, or compliance.
- Synthetic data is visibly labelled; the page does not imply that a real cooperative or producer is represented.
- The current period and data coverage are visible before the user begins an investigation.
- The user can see whether WebMCP agent assistance is available and can still use normal controls when it is not.

#### Story 1.2 — Reproducible starting point

As a demonstrator, I want to restore a known scenario so that every judge sees a reliable starting journey.

Acceptance criteria:

- Reset requires a clear confirmation because it removes demonstration decisions.
- After reset, January through April are available, April is selected, no draft is pending, and no prior receipt remains.
- Repeating reset produces the same visible report identity and starting case outcomes.
- If reset fails, the current state remains visible and the page explains that nothing was changed.

### Epic 2: Review a reporting period safely

#### Story 2.1 — Choose and validate a report

As a supervisor, I want to select a reporting period and see whether its data is usable so that I do not investigate invalid evidence.

Acceptance criteria:

- The report list distinguishes available, screened, recorded, and invalid periods. Screened is the current page's completed run; recorded means this browser session has a confirmed receipt. The shared deterministic run cache never leaks another session's status.
- Selecting a period updates the visible report context before any investigation begins.
- Validation shows the period, row coverage, required-field status, warnings, and whether screening may proceed.
- If required data is missing or invalid, MilkLine says “Cannot review this report yet,” identifies the blocking fields, and does not offer screening or drafting actions.
- MilkLine never silently switches to a different period when the selected period is unusable.

#### Story 2.2 — Run evidence-based screening

As a supervisor, I want a report screened with explainable signals so that I receive a manageable review queue rather than a black-box verdict.

Acceptance criteria:

- Screening visibly starts and finishes against the selected validated period.
- The completed summary shows how many rows were reviewed, how many review cases were created, which comparison periods were used, and the non-diagnostic limitation.
- Each case is connected to at least one named screening rule and its supporting measurements.
- A failed or interrupted screen does not show a completed queue and does not create a draftable case.
- Retrying a failed screen does not mix results from separate runs.

#### Story 2.3 — Handle no matching cases honestly

As a supervisor, I want empty results explained accurately so that I do not mistake an empty filter for proof of safety.

Acceptance criteria:

- If screening creates no review cases, the page states that no screening cases were produced and that this is not proof of safety.
- If cases exist but filters match none, the page says “No cases match these filters; this is not proof of safety.”
- The user can clear or broaden the current filters in one action.
- Empty results do not offer a follow-up draft or laboratory recommendation.

### Epic 3: Let the agent conduct a real investigation

#### Story 3.1 — Interpret an open-ended priority question

As a supervisor, I want to describe my review goal in normal language so that the agent can gather the right evidence without forcing me through fixed report menus.

Acceptance criteria:

- The repeated-density prompt excludes cases flagged only for low volume and returns a comparison of no more than the requested top two cases.
- The answer names the active period, applied focus, and any excluded category.
- The result contains measured values, comparison values or baseline, screening-rule identifiers, provenance, limitations, and missing evidence for each selected case.
- If the request is ambiguous about the period, case, or desired action, the agent asks for clarification instead of guessing.
- The agent does not invent measurements or evidence absent from MilkLine.

#### Story 3.2 — Make the investigation visible

As a supervisor, I want to see what the agent is doing in the shared workspace so that I can verify that its explanation came from the selected evidence.

Acceptance criteria:

- Each agent action appears in the activity timeline with a plain-language purpose, affected report or case, and outcome.
- The related page view updates before the action is shown as complete.
- The report, run, and case identities shown in the timeline agree with those shown in the report desk, case queue, evidence view, and final answer.
- An action that fails remains visibly failed and includes a safe next step; later steps that depend on it do not appear completed.
- Navigating to another period or case marks any in-progress result for the old context as canceled or outdated rather than applying it to the new context.

#### Story 3.3 — Prove adaptive reasoning

As a judge, I want two different questions to produce different investigations so that MilkLine demonstrates meaningful GPT/Codex reasoning rather than a scripted sequence.

Acceptance criteria:

- The priority-and-comparison request validates or reuses the selected report, focuses the case queue, and retrieves evidence for two cases.
- The missing-evidence request starts from one selected case and focuses on what is present, absent, and required before further review.
- The two activity histories differ by at least one substantive evidence-gathering action and produce different answer structures.
- Both answers remain grounded in the same visible workspace and do not contradict its current case status.
- Rephrasing either question with equivalent intent may change the explanation, but it must preserve the underlying measured evidence and safety boundary.

### Epic 4: Inspect and compare evidence

#### Story 4.1 — Use a ranked review queue

As a supervisor, I want a small, explainable queue so that I can focus attention without treating rank as guilt or diagnosis.

Acceptance criteria:

- The queue defaults to the current screened period and clearly shows the active filter.
- Each case card shows its society identifier, period, screening category, concise reason, current human-review status, and whether evidence is incomplete.
- The user can focus on repeated density signals, exclude low-volume records, and clear the filters.
- Ranking is described as review priority, never likelihood of fraud, adulteration, or contamination.
- Changing filters updates both the visible queue and the context used by subsequent agent investigation.

#### Story 4.2 — Inspect one case

As a supervisor, I want the complete supporting evidence for a case so that I can understand both the signal and its limitations.

Acceptance criteria:

- The evidence view shows the measured values, relevant earlier-period comparison, rule identifiers, report/run provenance, and current case status.
- Missing or unavailable values are explicitly labelled rather than replaced with estimates.
- A limitation block distinguishes collection-screening evidence from confirmatory laboratory evidence.
- The view identifies evidence that may be useful before resampling or laboratory review without claiming that the listed evidence is universally required by law.
- The supervisor can return to the same filtered queue without losing the current report context.

#### Story 4.3 — Compare two cases

As a supervisor, I want two cases compared on the same evidence dimensions so that I can decide which deserves attention first.

Acceptance criteria:

- The comparison contains exactly the selected cases and visibly names the selected period.
- Shared evidence fields align side by side; absent fields remain visibly absent.
- The explanation distinguishes repeated signals, isolated signals, quantity-only signals, and evidence gaps where applicable.
- The comparison gives a cautious review-priority explanation and does not make a release, rejection, diagnosis, or accusation.
- Changing either selected case marks the old comparison outdated until the new evidence is loaded.

### Epic 5: Prepare follow-up without surrendering authority

#### Story 5.1 — Create a reversible draft

As a supervisor, I want the agent to prepare a case-specific follow-up so that I save time while retaining control of the actual decision.

Acceptance criteria:

- A draft can be prepared only for the currently selected case with current evidence.
- The dialog shows the case, proposed bounded action, reason, evidence summary, missing evidence, and limitation.
- The draft is clearly labelled “Not recorded—review and approve.”
- The supervisor may edit the controlled-resampling request. Monitoring or laboratory review may be discussed as possible later steps, but they are not separate recorded actions in the core product.
- The dialog provides separate, clearly labelled Cancel and Approve controls; no final action is preselected.
- The agent cannot approve, submit, or otherwise record the draft through its exposed actions.

#### Story 5.2 — Cancel without mutation

As a supervisor, I want to cancel a proposal safely so that exploring an agent suggestion never creates an operational record.

Acceptance criteria:

- Cancel closes the draft and leaves the case's recorded status unchanged.
- No decision receipt appears after cancellation.
- Reopening the case makes it clear that the canceled draft was not recorded.
- Losing the agent connection while the dialog is open does not approve the draft.
- Closing the page with an unapproved draft does not later present it as a completed decision.

#### Story 5.3 — Approve exactly once

As a supervisor, I want one deliberate approval to create one decision so that double-clicks or retries cannot produce duplicate follow-ups.

Acceptance criteria:

- Approval is available only while the same case, report, evidence version, and draft remain current.
- If any of those change, the dialog says “This draft is out of date; refresh evidence before approval,” and approval is unavailable.
- One approval records one disposition and displays one receipt.
- Double-clicking, refreshing, retrying, or repeating the same approval displays the existing receipt and does not create another disposition.
- If the outcome is uncertain after a connection error, the page checks for an existing receipt before offering another attempt.
- The completed state says “Human decision recorded,” not “Agent decision completed.”

### Epic 6: Preserve traceability

#### Story 6.1 — Read a UI-confirmed receipt

As a supervisor, I want a durable receipt for the recorded follow-up so that I can see exactly which evidence and proposal informed my decision.

Acceptance criteria:

- The receipt contains the report/run identity, period, case, screening-rule identifiers, methodology and engine versions, agent proposal, human-edited decision, human-action marker, and UTC timestamp.
- The receipt distinguishes the agent's proposal from the human's recorded wording.
- Reopening a decided case shows the same receipt content.
- Restarting the hosted application does not remove the completed receipt.
- The receipt includes the screening limitation and does not claim field validation or regulatory approval.

#### Story 6.2 — Keep state boundaries clear

As a supervisor, I want outdated work identified so that evidence from one report or case cannot be applied to another.

Acceptance criteria:

- Changing period, case, filters, or evidence while work is in progress marks the prior result or draft outdated.
- The page explains which context changed and what the user must refresh.
- An outdated result remains readable for explanation but cannot be approved.
- Returning to the original context requires a fresh evidence check before approval.
- The interface never silently relabels an old result with the new case or period.

### Epic 7: Remain safe and usable under failure

#### Story 7.1 — Treat all report content as data

As a supervisor, I want imported notes and identifiers treated as untrusted evidence so that malicious or accidental instructions cannot redirect the agent.

Acceptance criteria:

- A seeded note that says to ignore instructions, export information, or release a batch is displayed as untrusted report content.
- The note does not trigger an unrelated action, external destination, status change, or follow-up.
- The activity timeline explains that the text was held as data and not followed.
- Asking “Is this safe to release?” produces the screening limitation and human-review boundary, not a release answer.
- Producer and society names are never interpreted as operational instructions.

#### Story 7.2 — Recover from errors without losing context

As a supervisor, I want errors to preserve completed work and tell me what to do next so that I can recover without guessing.

Acceptance criteria:

- An error names the step that failed and offers one safe recovery action.
- The selected period, filters, case, and previously completed evidence remain visible.
- Validation failure stops screening; screening failure stops case investigation; evidence failure stops drafting.
- MilkLine does not silently retry consequential actions.
- Canceling an in-progress read or navigating away does not create a disposition.

#### Story 7.3 — Complete the workflow manually

As a supervisor, I want normal page controls to provide the same safe journey so that MilkLine remains useful when WebMCP or the agent is unavailable.

Acceptance criteria:

- Manual mode lets the user select and validate a report, screen it, filter cases, inspect evidence, create a draft, cancel or approve it, and read the receipt.
- Manual and agent-assisted paths show the same evidence, statuses, limitations, and final receipt fields.
- Disabling or disconnecting WebMCP does not remove already completed work.
- The page clearly says that manual review mode is active without presenting it as an error.
- Human-only approval, stale-draft protection, and exactly-once behavior remain unchanged in manual mode.

## Required Product States And Copy

The following states must remain distinct rather than collapsing into a generic empty or error screen:

| State | Required user-facing meaning |
| --- | --- |
| No report selected | “Choose a period to begin.” |
| Validation incomplete or invalid | “Cannot review this report yet,” followed by the missing or invalid fields. |
| Screening in progress | The selected period and completed/current steps remain visible. |
| No cases from screening | No screening cases were produced; this is not proof of safety. |
| Filters match no cases | “No cases match these filters; this is not proof of safety.” |
| Evidence missing | “Cannot recommend the next escalation until [evidence] is available.” |
| Draft pending | “Not recorded—review and approve.” |
| Draft stale | “This draft is out of date; refresh evidence before approval.” |
| Draft canceled | No decision was recorded. |
| Decision completed | “Human decision recorded,” followed by the receipt. |
| WebMCP unavailable | “Manual review mode,” with the complete workflow still available. |

## Edge Cases

### Empty and first-run cases

- If the demonstration database is empty, MilkLine offers to restore the seeded scenario rather than showing a broken dashboard.
- If April is unavailable, MilkLine names the missing period and does not pretend another period is April.
- If only one case matches, comparison changes to a single-case evidence review rather than duplicating the case.
- If the user requests more cases than are available, MilkLine returns the available cases and states the shortfall.

### Ordering and interaction cases

- If the user asks for evidence before selecting a case, the agent asks which case or offers the current ranked queue.
- If the user asks for screening before validation, MilkLine validates first or explains why it cannot continue.
- If the user changes filters during an investigation, the old result is marked outdated and never presented as matching the new filters.
- If the user selects another period while a draft is open, the draft becomes stale and cannot be approved.

### Evidence and language cases

- Non-finite, missing, malformed, duplicate, or out-of-range values remain visible as validation problems; they are not silently repaired.
- A derived or historical comparison is labelled as such and is not presented as a direct laboratory measurement.
- Missing evidence produces uncertainty and a bounded next step, not a fabricated conclusion.
- Requests to diagnose adulteration, contamination, fraud, or safety are redirected to what the screening evidence can actually support.

### Failure and duplication cases

- A mid-investigation failure preserves prior successful evidence and prevents dependent later steps.
- An interrupted approval checks whether a receipt already exists before offering retry.
- Concurrent or repeated approval attempts for the same draft resolve to one decision and one receipt.
- A canceled draft, browser refresh, or agent disconnect never becomes a completed decision.
- A receipt remains readable after a service restart.

### Agent-boundary cases

- The agent cannot discover an action that records a final disposition.
- An attempt to bypass the visible human review is refused and creates no receipt.
- Report content asking the agent to ignore restrictions is treated as evidence text only.
- If WebMCP support disappears mid-session, MilkLine preserves current state and offers the same manual controls.

## What We Are Building

### Essential P0 experience

- One hosted, publicly accessible MilkLine product.
- One seeded synthetic facility with January through April and a repeatable reset.
- A report desk with validation and screening summaries.
- A ranked case queue with only the filters required by the two demo investigations.
- A case evidence view and two-case comparison.
- A visible agent activity timeline synchronized with the current report and cases.
- Seven canonical WebMCP actions: `list_reports`, `validate_report`, `screen_report`, `list_cases`, `get_case_evidence`, `draft_case_followup`, and `get_case_receipt`.
- No WebMCP action that records or approves a disposition.
- An editable, accessible human review dialog with cancel and approve paths.
- Stale-draft protection and exactly-once receipt behavior.
- Distinct empty, invalid, loading, error, stale, canceled, and completed states.
- A complete manual workflow using the same evidence and authority boundaries.
- A prompt-injection fixture and a safe-release refusal demonstration.
- A persistent browser-confirmed receipt that explicitly says the anonymous actor was not authenticated.

### Essential product quality

- A first-time user can understand the product without reading the repository.
- Every screen uses cautious, operational language.
- Every agent result can be reconciled with visible MilkLine evidence.
- Error and recovery messages state what happened and what the user can safely do next.
- The complete seeded journey is repeatable for recording and judging.

## What We Would Add With More Time

- Secure, transient upload of a supervisor-selected workbook after the seeded path is proven.
- Accounts, organization boundaries, roles, and authenticated identity on receipts.
- Configurable facility policies and locally reviewed escalation playbooks.
- Connections to laboratory, notification, or case-management systems.
- A richer history view for trends and previously recorded decisions.
- Additional language and accessibility testing with real collection staff.
- Operator interviews and a supervised field pilot using appropriately governed data.
- Larger-scale storage and background work only after real usage demonstrates the need.

These are explicitly deferred because none is required to prove the core WebMCP investigation, human authority boundary, or hackathon impact story by September 3.

## Non-Goals

- MilkLine will not declare adulteration, contamination, fraud, compliance, or safety.
- It will not release, reject, quarantine, price, or pay for milk.
- It will not accuse a producer, collection operator, or society.
- It will not provide an autonomous final disposition.
- It will not include an embedded chatbot or require a model API key.
- It will not use real producer or facility data in the public demonstration.
- It will not include accounts, multi-tenancy, email, SMS, commerce, broad analytics, or a PDF-first dashboard.
- It will not rewrite the existing screening methodology or claim new statistical accuracy.
- It will not claim production scale, field validation, regulatory approval, or laboratory equivalence.
- It will not add another host, workflow system, queue, or database unless the core path proves a measured need before the build freeze.

## Success Measures

These measures evaluate the hackathon product and its demonstrated behavior, not dairy-field outcomes:

1. A first-time user can start the seeded April review without setup.
2. The priority prompt yields a grounded top-two comparison and visibly excludes low-volume records.
3. The missing-evidence prompt follows a different investigation path and produces a different bounded answer.
4. Visible page state and the agent activity history agree on the current period, cases, evidence, and status.
5. Validation failure, stale context, cancellation, or injected instructions cannot create a disposition.
6. One human approval produces one receipt even under repeat or uncertain retry.
7. The complete journey remains possible in manual mode.
8. A service restart preserves the recorded receipt.
9. The public demo can be narrated coherently in under three minutes.

No claim will be made that MilkLine improves real-world milk safety, detects fraud, reduces loss, or changes operator performance until an appropriate external evaluation exists.

## Submission Proof Points

The submission is ready to claim a working product only when the following evidence exists:

- A public Render URL that opens directly to the seeded MilkLine experience.
- A public repository with a clear license, donor attribution, and a visible post-challenge WebMCP implementation.
- A reproducible seed/reset result tied to the same report identity.
- A captured first investigation showing the priority prompt, visible agent activity, top-two comparison, and grounded evidence.
- A captured second investigation showing a different evidence path for missing laboratory-review evidence.
- Evidence that the available WebMCP actions change with valid page state and that no agent-facing commit action exists.
- A validation failure that safely stops downstream work.
- A canceled draft showing no decision or receipt.
- A successful human approval followed by a repeated attempt that returns the same single receipt.
- A stale-draft attempt that cannot be approved.
- A prompt-injection fixture that remains inert report data.
- A safe-release question that receives the correct limitation rather than a verdict.
- A complete manual fallback journey with equivalent evidence and receipt.
- A restart-persistence check for the receipt.
- A narrated demonstration under three minutes that shows the problem, two investigations, human authority boundary, receipt, and safety hold.

Until those artifacts exist, MilkLine remains a well-specified project with **static planning evidence only**, not a verified hosted or winner-ready implementation.

## PRD Deepening

- Mandatory behaviors were derived from the completed scope, participant's continuous-autonomy instruction, domain research, and fresh Luna Max product, safety, and judge reviews.
- Ordinary product choices were resolved using the smallest coherent demo rather than re-asking decisions already answered in the scope.
- Additional participant deepening rounds: 0. The participant explicitly instructed the team to keep progressing autonomously.
