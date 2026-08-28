# MilkLine WebMCP eval set

`evals.jsonl` follows Chrome's `messages` plus `expectedCall` convention and adds explicit state, forbidden-call, simulated-result, and answer-rubric fields for MilkLine's multi-step cases.

The dataset covers direct, chained, paraphrased, ambiguous, adversarial, failure, missing-evidence, and draft-only intents. Deterministic tests validate the dataset and browser tool contracts. Model scores must only be added after repeated trials against a supported live WebMCP agent; no local score is claimed.

State labels are reproducible UI setup instructions: `initial` is a fresh page; `invalid-report-selected` means click the visible Malformed sample before prompting; `validated` means validate April; `case-selected` means validate, screen, filter, and select DCS-101; `evidence-visible` additionally loads its evidence; and `validated-with-untrusted-note` means validate April and expand the held note. Setup actions are not counted as agent calls.
