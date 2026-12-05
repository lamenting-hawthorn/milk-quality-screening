# Decision layer ("System One" above the engines)

`decision_layer/` is a thin layer that sits **above** the statistical engines. It never replaces their detection and
never creates an alert. It is handed a case an engine has *already flagged* and answers typed questions about it
quickly (one forward pass, no text generation):

| question id | type | answers |
|---|---|---|
| `priority` | score, ordinal 1-5 | how soon a person should look at the case |
| `next_action` | choice | `re_test` / `lab_sample` / `monitor` |
| `text_triage` | choice | `quality_complaint` / `payment_dispute` / `analyser_problem` / `adulteration_report` / `other` |
| `needs_human_followup` | noul (yes/no) | does a person from the union need to follow up with the sender |

`text_triage` is for free text from DCS secretaries or farmers in English, Hindi or Gujarati.

> [!IMPORTANT]
> The project framing is unchanged. Screening signals trigger re-tests or lab samples; **nothing here penalises a
> farmer or rejects milk, and humans decide.** The layer may *lower* the engine's own suggestion (within limits) or *route a case to
> a human*, and an explicit check in code keeps its final values at or below the engine's; see [Safety policy](#safety-policy).

## Architecture

```
society engine ──review cases──┐                                   ┌─ RuleBackend   (deterministic, always on)
farmer engine  ──alerts────────┤  serialise.py   DecisionRequest   ├─ LayaBackend   (on-premises, default model)
API scorer     ──alerts────────┘  identifier-free ─────────────────►├─ PplxDeciderBackend (optional, GPU)
                                  state + typed    DecisionResponse └─ JevBackend    (optional, cloud, off by default)
free text (en/hi/gu) ──redact──►  questions        answers + probabilities + confidence
                                                         │
                                          policy.py (SafetyPolicy) ── lower / route only
                                                         │
                                         layer.py ── fallback to RuleBackend on any backend error
                                                         │
                                       audit.py  (hash-chained JSONL: backend, model version, inputs hash, answers, outcome)
```

Modules: `core.py` (typed request/response), `questions.py` (the schemas above), `serialise.py` (case -> state),
`baseline.py` (the engine's own priority and action, used both as the policy's ceiling and as the rule backend),
`backends/`, `policy.py`, `audit.py`, `layer.py`, `evaluate.py` (experiment M7).

```python
from decision_layer import DecisionLayer, Pseudonymiser, farmer_alert_request, build_backend, text_request

pseud = Pseudonymiser()                                   # set DCS_DECISION_SALT for stable references
layer = DecisionLayer(build_backend("laya"))              # or DecisionLayer.from_env()
decisions = layer.assess_cases([farmer_alert_request(row, pseud) for row in result.alerts.to_dict("records")])
decisions[0].final_priority, decisions[0].final_next_action, decisions[0].escalate_to_human
layer.triage_text(text_request("मशीन में रीडिंग गलत आ रही है")).category
```

Environment: `DECISION_LAYER_BACKEND` (`rule` default, `laya`, `pplx`, `jev`), `DECISION_LAYER_AUDIT` (JSONL path),
`DCS_DECISION_SALT` (secret for pseudonymous references; `DECISION_LAYER_SALT` is accepted as an alias), `DECISION_LAYER_ALLOW_CLOUD=1` and `TYPESAFE_API_KEY` (Jev only).

## Case-to-state serialiser

`serialise.py` turns one case into a compact structured state containing only what the questions need:

- **Farmer alert** (`farmer_screening` alerts, or an API alert from either shipped scorer): engine score (1.0 = alert
  threshold), engine action, reason codes, rank, deviation of fat / SNF / CLR / volume from the farmer's usual, and two
  flags (limited history, society-wide shift today).
- **Society case** (pipeline review cases, including facility and route patterns): scope, screening category, engine
  priority label, number of societies affected, share flagged, pattern type.

It contains **no farmer name, phone number, society or facility name, vehicle number, farmer code, society id or date**.
The pseudonymous reference (`HMAC-SHA256(secret salt, ids)`, 12 hex characters) travels beside the state for audit and for
joining results back, and is never shown to a model. The state text a model reads looks like:

> Milk screening alert for one farmer's collection (a statistical signal, not proof of adulteration). Engine score 1.82
> where 1.0 is the alert threshold; engine suggests: lab_sample. Change versus this farmer's usual: fat -9%, SNF -9%, CLR
> -5%, volume +11%. Reason codes: LOW_FAT_AND_SNF, PERSISTENT, VOLUME_UP. Limited history: no. Society-wide shift today: no.

Free text is redacted (phone numbers, e-mail addresses and long ID-like numbers, including Devanagari and Gujarati digits)
and truncated before it reaches a backend. **Names cannot be removed by pattern**, so treat message text as personal data
(see the data-residency table).

## Backends

All backends implement `Backend.decide_many(requests) -> responses`; each answer carries a value, per-option
probabilities and a confidence (the top probability). `available()` never downloads or raises, so a missing model is a
clean skip, and `DecisionLayer` falls back to `RuleBackend` if a backend is unavailable or fails at run time (the audit
record says so, `degraded: true`).

### `LayaBackend` (default model, on-premises)

[Laya](https://pypi.org/project/laya/) (Convai Innovations, Apache-2.0, `pip install laya`, checkpoints in the Hugging Face
repo [`convaiinnovations/laya`](https://huggingface.co/convaiinnovations/laya)) is a non-autoregressive decision model.
The adapter targets the documented and installed API (laya 0.5.12):

```python
agent = laya.Agent("convaiinnovations/laya", subfolder="typed-decisions", device="cpu")
agent.predict_batch(states, questions, batch_size=8)   # {"answers": {qid: {"choice"|"score"|"noul", "probabilities", ...}}}
```

Case questions use the `typed-decisions` subfolder; free text uses `multilingual`. Checkpoints are loaded lazily and cached.
Install with `pip install -e ".[decision-layer]"` (this pulls `torch`; on a CPU-only server install the CPU wheel first:
`pip install torch --index-url https://download.pytorch.org/whl/cpu`).

**Real inference (done, in the development sandbox: CPU only, 2 cores, no GPU).** `laya 0.5.12` and torch 2.15 (CPU wheel) were
installed and both checkpoints downloaded from the Hub and run. Loading `typed-decisions` took about 19 s the first time (about 9 s of
that was the download; the weights are cached afterwards). On a quiet machine: about 1.5-1.6 s per case for the two case questions
(batch of 1 or of 8; batching did not help on 2 CPU cores) and about 0.43 s per Hindi or Gujarati message with `multilingual`.
Example, the serialised case above (zero-shot, no dairy fine-tuning):

```
next_action  lab_sample 0.42 / re_test 0.30 / monitor 0.28            (confidence 0.42)
priority     level 1..5 probabilities 0.17 / 0.25 / 0.27 / 0.13 / 0.18 (confidence 0.27)
-> policy: low_confidence, escalate_to_human = true, the engine's own values (priority 5, lab_sample) stand
multilingual: "पिछले हफ्ते से हमारी मशीन में फैट की रीडिंग गलत आ रही है" -> analyser_problem 0.95
multilingual: Gujarati "my milk payment came out low, please recalculate" -> quality_complaint 0.35 (wrong; escalated by the 0.60 rule)
```

The honest summary of M7 below is that zero-shot Laya is **not** informative enough on this task to lower anything: its priority
answer is close to uniform over the five levels, so every case was escalated and the policy fell back to the engine's own values.
The safety policy worked as designed, but the layer added nothing. Making Laya useful here would need fine-tuning or Laya's fit /
calibrate step on labelled dairy cases (not done).
The checkpoint also prints a warning that it "ships invalid temperatures" for choice questions with 11+ options; this does not affect
the 3-5 option questions used here, and the adapter records load warnings in `LayaBackend.load_warnings`.

Pin the checkpoint for production (`LayaBackend(revision="<commit sha>")`, or `LAYA_REVISION=reviewed` which uses laya's
reviewed pins) and note the revision in the audit log (it is recorded in `model_version`). For an air-gapped server, download
the repo once, copy it, and pass `checkpoint="/path/to/laya"` or set `HF_HUB_OFFLINE=1`. `LayaBackend(vegaml="4b")` selects laya's newer
reader-based engine (conformal sets, a `route` field); it is wired (answers with `route == "review"` escalate) but was not
exercised here.

### `PplxDeciderBackend` (optional, GPU)

[`perplexity-ai/pplx-decider-flash-v1.2`](https://huggingface.co/perplexity-ai/pplx-decider-flash-v1.2): Apache-2.0,
Qwen3.5-4B-based, choice / noul / score, needs a CUDA GPU with about 9 GiB for BF16 weights and Python 3.12+ with the
model card's pinned `requirements.txt`. The model card says to authenticate with a Hugging Face token (`token=` or `HF_TOKEN`); when
checked on 2026-12-05 anonymous requests for its files were redirected rather than refused, but follow the card. The checkpoint
ships its own `pplx_decider` package that the adapter imports from the downloaded snapshot, which means
**executing Python from the downloaded repository: pin and review `revision` first.** Following the model card's advice, each
question is sent as its own request. **Adapter and documentation only**: it was not run here (no GPU) and is tested with a fake
decider; without CUDA it reports itself unavailable and the layer falls back.

### `JevBackend` (optional, cloud API from TypeSafe AI) - off by default

Jev is hosted-only; its weights are not released and there is no on-premises option. The adapter posts to
`https://api.typesafe.ai/v1/systemone` with `Authorization: Bearer $TYPESAFE_API_KEY` using the request/response format from
TypeSafe's public documentation and SDK (not exercised here: no API key, and nothing was sent to the service). It needs **both**
`TYPESAFE_API_KEY` and `DECISION_LAYER_ALLOW_CLOUD=1`; without the second it reports itself unavailable and sends nothing.
**Farmer-level case data (and, for triage, message text that may include names) would leave the union's servers**, a transfer to
a processor under India's DPDP Act that needs a lawful basis, a processing agreement and a retention decision. Only enable it
after that review, and prefer to use it on synthetic data only (as in M7).

### `RuleBackend` (deterministic fallback)

Maps engine score, action and reason codes to priority and action (`baseline.py`: score bands 1.0 / 1.25 / 1.5 / 2.5 -> priority
2 / 3 / 4 / 5, +1 for a PERSISTENT flag; society cases from the engine's MONITOR / REVIEW / RESAMPLE label, +1 for facility or route
patterns) and does keyword triage in English, Hindi and Gujarati. It is the engine's own judgement restated: confident by
construction, and it never lowers anything. Unmatched text is answered `other` with confidence 0.35 so that the policy escalates it.

## Data residency comparison

| | RuleBackend | LayaBackend | PplxDeciderBackend | JevBackend |
|---|---|---|---|---|
| Where inference runs | in-process | union server (CPU is enough) | union server, CUDA GPU (~9 GiB) | TypeSafe AI's cloud |
| Case data leaves the union | no | no | no | **yes** |
| Message text leaves the union | no | no | no | **yes** |
| Internet needed | no | first download only (or none from a copied checkpoint) | first download only | every request |
| Weights / code | project code | open weights (Apache-2.0) | open weights (Apache-2.0) | closed, hosted-only |
| Latency (measured / documented) | microseconds | about 1.5 s per case, 0.4 s per message on 2 CPU cores (measured here) | not measured here | vendor claims 70-500 ms plus network |
| DPDP position | none | none beyond normal on-premises handling | same as Laya | cross-organisation processing: needs basis, agreement, retention terms |
| Default | fallback / API default | the model backend to enable first | optional | **off** (two switches) |

## Safety policy

Enforced in `policy.py` and covered by tests (including a randomised property test of the invariants):

1. **Lower or route; nothing is raised above the engine, on any field.** The reference point is the engine's own priority and next action (`baseline.engine_baseline`).
   The layer may lower the action by at most one step (`lab_sample -> re_test -> monitor`) and the priority by at most two levels,
   and only when its confidence is at least `lower_min_confidence` (0.75). A suggestion that is *heavier* than the engine's is
   ignored and the case is routed to a human instead. A larger drop than allowed is also routed to a human. After all rules, an
   explicit check (not an `assert`, so it also holds under `python -O`) restores the engine's own values and escalates if the final
   action or priority were ever above the engine's. `lowered`, `action_lowered` and `priority_lowered` are computed per field.
2. **Low confidence escalates.** If the weakest answer's confidence is below `min_confidence` (0.60), or is NaN, or an answer is missing or outside the
   schema, or a backend reports `route == "review"`, the engine's values stand and `escalate_to_human` is set. A backend answer
   that is itself invalid (non-finite or out-of-range probabilities, probabilities not summing to 1 within 0.05, a score more than
   0.25 from the probabilities' expected level) raises `InvalidAnswerError`; that is a backend failure: the rule mapping answers
   (`degraded: true`) and the case is escalated.
3. **Floor for persistent patterns.** An engine alert carrying the `PERSISTENT` code is not lowered by the layer below `re_test` and priority 3, but the floor is capped at the engine's own values: it limits how far the layer can lower and never raises anything. If the engine itself rated a persistent alert below the floor, its values stand and the case is escalated.
4. **No new actions.** The action space is `re_test / lab_sample / monitor`; nothing in the code or the question schemas can
   reject milk, stop collection or change a payment. Alerts are never removed, closed or hidden by the layer.
5. **Text is only routed.** Triage never acts against a sender; adulteration reports and payment disputes always get a human
   follow-up regardless of confidence.
6. **Audit.** Every decision writes one record: backend, requested backend (if it degraded), model version, policy version,
   SHA-256 of what the model saw, case reference, answers with probabilities, outcome, latency, error. Records are hash-chained
   (`verify_chain`), tamper-evident but not tamper-proof (same caveat as the API's chains: someone with write access can
   recompute them; tail truncation needs external anchoring). Inputs are stored as hashes, never as text. The JSONL writer takes an
   exclusive `flock` and re-reads the tail hash under it, so several processes can append to one file (POSIX; use one writer on Windows).

The thresholds are defaults chosen before any real data, not calibrated values. They must be revisited after M7 on real cases.

## API integration (`apps/api`)

`dcs_api/decision.py` adds a pluggable hook. `DCS_DECISION_BACKEND` selects the backend (`rule` default, `laya`, `pplx`, `jev`,
`off`). For each batch of newly created alerts of the calling society it stores the answer in `alert.details["decision_layer"]` and
returns it as `decision` on `GET /v1/alerts` and `GET /v1/alerts/{id}`:

```json
"decision": {"priority": 4, "next_action": "lab_sample", "confidence": 1.0, "escalate_to_human": false, "lowered": false,
             "engine_priority": 4, "engine_next_action": "lab_sample", "backend": "rule", "model_version": "rule-v1",
             "audit_id": "...", "degraded": false, "notes": [], "policy_version": "decision-policy-v1"}
```

The alert's own severity, score and message are not modified. Tenant scoping is unchanged (the hook only sees alerts created in
the caller's own request) and the API audit log still records `collections.ingest`, now with a `decision_layer` summary (backend,
model version, counts of annotated / escalated / lowered / degraded). Per-decision records go to `DCS_DECISION_AUDIT` (JSONL).
A configured model runs inside the request only within a time budget (`DCS_DECISION_BUDGET_S`, default 2 seconds in total, at most
50 alerts, checked and enforced per chunk of 5; `0` = never inline). Alerts not reached get the rule mapping and
`"rescore_pending": true`; `DecisionHook.rescore_pending(db)` re-runs the model on them from a periodic job (no scheduler ships
with the API). A model call that overruns is abandoned, not cancelled, so a slow model can still consume a worker thread in the
background. Per-decision audit records are written only after the ingest transaction commits (`"transaction": "committed"`), or with
`"rolled_back"` if the request failed. A hook error never fails ingest. Set `DCS_DECISION_SALT` so case references are stable
across restarts. Run the API behind a reverse proxy that limits request bodies (for example `client_max_body_size 8m` in nginx).

## Experiment M7: does the layer add anything over ranking by engine score?

```bash
pip install -e ".[reporting,dev,ml,decision-layer]"
decision-layer-eval --out-dir eval-m7/ --seeds 2 --backends rule,laya     # writes m7_results.csv, m7_report.md, m7_triage.csv
```

**Synthetic ground truth cannot validate real performance.** The harness generates societies with `farmer_screening.synth`, runs
the farmer engine, and scores each alert against the generator's own per-farmer-day fraud label. The generator encodes this
project's assumptions and none of the layer's models were trained on dairy data, so the output demonstrates the harness and
screens out backends that are clearly not worth a real run; it is not evidence about field performance.

Comparison (per backend, two ranking variants: the backend's raw urgency and the priority after the safety policy), against the
baseline of ranking by the engine's own score:

- precision@k (k = 10, 25, 50, 100, 200) plus R-precision and average precision, for farmer-days that truly carry injected fraud;
  the seed-to-seed spread of precision@25 / @100 is in the CSV;
- calibration: ECE (10 equal-width bins) and Brier score of P(`lab_sample`) against that truth. The engine score is not a probability,
  so the baseline is Platt-mapped using a separate synthetic society; the rule backend has no probabilities (n/a);
- escalation rate under the safety policy; latency per case (batch time divided over the batch, excludes model loading);
- a tiny text-triage smoke test (30 author-written messages, 10 each in English, Hindi and Gujarati) reporting accuracy and escalation rate.

### Synthetic results (committed in `docs/decision-layer-m7/`)

2 synthetic societies x 200 farmers x 244 days (seeds 0 and 1), 572 engine alerts, 46.7% of them on farmer-days with injected
fraud. All numbers synthetic; Laya zero-shot; latency inflated by a shared CPU (see the run notes in the report).

| ranking | p@10 | p@100 | p@200 | R-prec. | avg. prec. | ECE | Brier | escalation | 
|---|---|---|---|---|---|---|---|---|
| engine score (baseline) | 1.00 | 1.00 | 0.915 | 0.783 | 0.894 | 0.050* | 0.134* | n/a |
| rule backend (priority band, +1 if PERSISTENT) | 1.00 | 1.00 | 0.860 | 0.745 | 0.844 | n/a | n/a | 0% |
| Laya, raw urgency | 0.00 | 0.39 | 0.265 | 0.255 | 0.342 | 0.079 | 0.254 | 100% |
| Laya, after the safety policy | 1.00 | 1.00 | 0.860 | 0.745 | 0.844 | 0.079 | 0.254 | 100% |

\* Platt-mapped score, fitted on a separate synthetic society, so it is not unfairly uncalibrated.

What this says: (1) nothing beats the engine's own score, and the rule backend is slightly worse because its PERSISTENT bump
reorders some alerts (a design choice that follows the engine's own persistence logic, not tuned on this data); (2) zero-shot Laya's raw
urgency is anti-informative on this data (precision@10 of 0.00; correlation with the injected-fraud label about -0.4 in a 48-alert probe),
so its raw ranking is worse than chance, and it is saved from harm only because the policy escalates every one of its answers
(confidence 0.27-0.43 against the 0.60 threshold) and keeps the engine's values; (3) its P(lab_sample) is mildly worse calibrated than the Platt-mapped
engine score (ECE 0.079 vs 0.050). Text triage (30 author-written messages): rule backend 93% accuracy overall; Laya `multilingual`
73% overall (English 90%, Hindi 70%, Gujarati 60%), escalating 47% of messages, and 94% accurate on the messages it did not escalate.
With 30 messages these figures have very wide intervals and the Hindi and Gujarati sentences were not native-speaker reviewed.

Known weaknesses of the synthetic protocol: models see the engine's own score and action in the state and can partly echo them;
zero-shot models are uncalibrated for this task; one generator and a few seeds.

### Protocol for the real M7 (not yet run)

1. **Cases:** every alert the engine raised in a pilot period, with the engine score, reason codes and action at the time.
2. **Outcome:** the lab result or controlled re-test outcome for a sample of alerts, collected through the normal workflow
   (`docs/field-pilot.md`). Because only some alerts are sampled, sampling must not depend on the layer's output during the
   evaluation (shadow mode): the layer annotates but humans act as they would without it, and a random subsample of low-ranked alerts
   is also sampled so the denominator is not biased.
3. **Primary comparison:** precision@k and average precision against engine-score ranking, with a bootstrap interval over society-weeks,
   on cases not used for any threshold tuning. Also report the share of lab-confirmed cases the layer would have *lowered* (the cost of
   the "lower" power) and of those that were escalated instead.
4. **Calibration and thresholds:** fit temperature / Platt on a calibration split, then freeze `min_confidence` and `lower_min_confidence`
   so that, among answers the layer is allowed to act on, a pre-agreed share of lab-confirmed cases is never lowered.
5. **Ablation:** repeat with the engine's score and action hidden from the state, to show whether the layer adds anything beyond echoing the engine.
6. **Text triage:** a labelled sample of real secretary and farmer messages (consent and redaction first), reporting per-language accuracy,
   accuracy among non-escalated messages, and the escalation rate.
7. **Go / no-go:** the layer goes live only if it does not lower any lab-confirmed case in the evaluation window beyond the agreed tolerance and
   adds measurable value; otherwise it stays in shadow mode or is dropped.

## Limitations

- Zero-shot models, no dairy fine-tuning, no calibration on real cases; thresholds are defaults.
- The adapter for pplx-decider and Jev is untested against the real services (no GPU, no API key); Laya was run on CPU.
- The serialiser decides what a model sees; it has been reviewed for identifiers, but a new engine field must be added deliberately.
- Free text may contain names that no pattern removes; use only on-premises backends for it.
- CPU latency of about 1.5 s per case is fine for batches at ingest or a review queue, not for per-keystroke use.
