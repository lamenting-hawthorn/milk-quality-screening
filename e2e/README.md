# MilkLine WebMCP eval set

`evals.jsonl` follows Chrome's `messages` plus `expectedCall` convention and adds explicit state, forbidden-call, simulated-result, and answer-rubric fields for MilkLine's multi-step cases.

The dataset covers direct, chained, paraphrased, ambiguous, adversarial, failure, missing-evidence, and draft-only intents. Deterministic tests validate the dataset and browser tool contracts. Model scores must only be added after repeated trials against a supported live WebMCP agent; no local score is claimed.
