"""Safety policy, enforced in code.

Invariants (each has a test):

1. **Lower or route, never raise or penalise.** Starting from the engine's own priority and next action, the layer may
   lower them (by at most ``max_priority_drop`` / ``max_action_drop`` steps, and only with confidence at or above
   ``lower_min_confidence``) or route the case to a human. A suggestion that is *heavier* than the engine's is ignored
   and the case is routed to a human instead. No action outside ``re_test / lab_sample / monitor`` exists, so no output
   can reject milk, stop collection or change a payment.
2. **Low confidence escalates.** If the weakest answer's confidence is below ``min_confidence`` (or an answer is
   missing or out of schema, or the backend reports ``route == "review"``), the engine's own values stand and the
   case is flagged ``escalate_to_human``.
3. **Floors.** A PERSISTENT engine alert is never lowered by the layer below ``re_test`` / priority 3, but the floor is
   capped at the engine's own value: it limits lowering and never raises anything. An engine value already below the
   floor stands and the case is escalated to a human.
4. **Alerts are never dropped.** The layer sees only cases an engine already flagged and returns an annotation.
5. **Text is only routed.** Triage never acts against a sender; adulteration reports and payment disputes always get
   a human follow-up regardless of model confidence.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

from decision_layer.baseline import engine_baseline
from decision_layer.core import Answer, DecisionResponse
from decision_layer.questions import ACTION_SEVERITY, ACTIONS, ALWAYS_HUMAN_CATEGORIES

POLICY_VERSION = "decision-policy-v1"


def _is_finite(x) -> bool:
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


@dataclass(frozen=True)
class SafetyPolicy:
    min_confidence: float = 0.60
    lower_min_confidence: float = 0.75
    max_priority_drop: int = 2
    max_action_drop: int = 1
    persistent_floor_action: str = "re_test"
    persistent_floor_priority: int = 3
    needs_human_threshold: float = 0.5
    version: str = POLICY_VERSION

    def __post_init__(self):
        if not 0.0 <= self.min_confidence <= self.lower_min_confidence <= 1.0:
            raise ValueError("need 0 <= min_confidence <= lower_min_confidence <= 1")

    # ------------------------------------------------------------------ cases
    def apply_case(self, state: Mapping[str, Any], response: DecisionResponse) -> "CaseDecision":
        eng_priority, eng_action = engine_baseline(state)
        notes: list[str] = []
        escalate = False
        lowered = False
        final_priority, final_action = eng_priority, eng_action
        pa, aa = response.answers.get("priority"), response.answers.get("next_action")
        layer_priority = layer_action = None
        confidence = 0.0

        if pa is None or aa is None or aa.value not in ACTIONS or not _is_finite(pa.value):
            escalate = True
            notes.append("answer_missing_or_out_of_schema")
        else:
            layer_priority = int(min(5, max(1, round(float(pa.value)) + 1)))
            layer_action = str(aa.value)
            confidence = min(pa.confidence, aa.confidence)
            if any(a.meta.get("route") == "review" for a in (pa, aa)):
                escalate = True
                notes.append("backend_routed_to_review")
            if not (math.isfinite(confidence) and confidence >= self.min_confidence):  # NaN must escalate
                escalate = True
                notes.append("low_confidence")
            else:
                can_lower = confidence >= self.lower_min_confidence
                # --- action: lower only
                drop = ACTION_SEVERITY[eng_action] - ACTION_SEVERITY[layer_action]
                if drop < 0:
                    escalate = True
                    notes.append("layer_suggested_heavier_action_ignored")
                elif drop > 0:
                    if can_lower and drop <= self.max_action_drop:
                        final_action, lowered = layer_action, True
                    else:
                        escalate = escalate or drop > self.max_action_drop
                        notes.append("action_not_lowered")
                # --- priority: lower only
                pdrop = eng_priority - layer_priority
                if pdrop < 0:
                    escalate = True
                    notes.append("layer_suggested_higher_priority_ignored")
                elif pdrop > 0:
                    if can_lower and pdrop <= self.max_priority_drop:
                        final_priority, lowered = layer_priority, True
                    else:
                        escalate = escalate or pdrop > self.max_priority_drop
                        notes.append("priority_not_lowered")

        if "PERSISTENT" in state.get("engine", {}).get("reason_codes", []):
            # The floor limits how far the layer may LOWER a persistent alert; it never raises above the engine's own values.
            floor_a = min(ACTION_SEVERITY[self.persistent_floor_action], ACTION_SEVERITY[eng_action])
            if ACTION_SEVERITY[final_action] < floor_a:
                final_action = next(a for a in ACTIONS if ACTION_SEVERITY[a] == floor_a)
                notes.append("persistent_floor_action")
            floor_p = min(self.persistent_floor_priority, eng_priority)
            if final_priority < floor_p:
                final_priority = floor_p
                notes.append("persistent_floor_priority")
            if (ACTION_SEVERITY[eng_action] < ACTION_SEVERITY[self.persistent_floor_action]
                    or eng_priority < self.persistent_floor_priority):
                escalate = True  # the engine itself rated a persistent alert below the floor: a person should look
                notes.append("persistent_alert_engine_below_floor")
        action_lowered = final_action != eng_action
        priority_lowered = final_priority != eng_priority
        lowered = action_lowered or priority_lowered
        if ACTION_SEVERITY[final_action] > ACTION_SEVERITY[eng_action] or final_priority > eng_priority:
            # explicit check (not an assert: asserts vanish under python -O). Fail safe to the engine's own values.
            final_action, final_priority, lowered, action_lowered, priority_lowered = eng_action, eng_priority, False, False, False
            escalate = True
            notes.append("policy_invariant_violated_engine_values_restored")
        return CaseDecision(
            final_priority=final_priority,
            final_next_action=final_action,
            engine_priority=eng_priority,
            engine_next_action=eng_action,
            layer_priority=layer_priority,
            layer_next_action=layer_action,
            layer_priority_value=None if pa is None else float(pa.value) + 1.0,
            p_lab_sample=None if aa is None else float(aa.probabilities.get("lab_sample", 0.0)),
            confidence=round(confidence, 4),
            escalate_to_human=escalate,
            lowered=lowered,
            action_lowered=action_lowered,
            priority_lowered=priority_lowered,
            notes=tuple(notes),
            backend=response.backend,
            model_version=response.model_version,
            latency_ms=round(response.latency_ms, 3),
        )

    # ------------------------------------------------------------------ text
    def apply_text(self, response: DecisionResponse) -> "TriageDecision":
        cat, hum = response.answers.get("text_triage"), response.answers.get("needs_human_followup")
        notes: list[str] = []
        escalate = False
        category, conf = "other", 0.0
        if cat is None or cat.question_id != "text_triage":
            escalate = True
            notes.append("answer_missing_or_out_of_schema")
        else:
            category, conf = str(cat.value), cat.confidence
            if not (math.isfinite(conf) and conf >= self.min_confidence):
                escalate = True
                notes.append("low_confidence")
        p_human = None if hum is None else float(hum.value)
        if p_human is not None and not math.isfinite(p_human):
            p_human, escalate = None, True
            notes.append("non_finite_answer")
        followup = escalate or (p_human is None) or p_human >= self.needs_human_threshold
        if category in ALWAYS_HUMAN_CATEGORIES:
            followup = True
            notes.append("category_always_human")
        if hum is not None:
            conf = min(conf, hum.confidence) if cat is not None else hum.confidence
        return TriageDecision(
            category=category,
            needs_human_followup=followup,
            escalate_to_human=escalate,
            confidence=round(conf, 4),
            p_needs_human=p_human,
            notes=tuple(notes),
            backend=response.backend,
            model_version=response.model_version,
            latency_ms=round(response.latency_ms, 3),
        )


@dataclass(frozen=True)
class CaseDecision:
    final_priority: int
    final_next_action: str
    engine_priority: int
    engine_next_action: str
    layer_priority: int | None
    layer_next_action: str | None
    layer_priority_value: float | None  # 1..5 expected urgency from the backend (for ranking experiments)
    p_lab_sample: float | None
    confidence: float
    escalate_to_human: bool
    lowered: bool
    notes: tuple[str, ...]
    backend: str
    model_version: str
    latency_ms: float
    action_lowered: bool = False
    priority_lowered: bool = False
    case_ref: str = ""
    inputs_hash: str = ""
    audit_id: str = ""
    degraded: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["notes"] = list(self.notes)
        return d


@dataclass(frozen=True)
class TriageDecision:
    category: str
    needs_human_followup: bool
    escalate_to_human: bool
    confidence: float
    p_needs_human: float | None
    notes: tuple[str, ...]
    backend: str
    model_version: str
    latency_ms: float
    case_ref: str = ""
    inputs_hash: str = ""
    audit_id: str = ""
    degraded: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["notes"] = list(self.notes)
        return d


def answers_for_audit(answers: Mapping[str, Answer]) -> dict[str, Any]:
    return {qid: a.to_dict() for qid, a in answers.items()}
