"""RuleBackend: deterministic fallback. Always available, no model, no network.

Case questions: priority and next action come from the engine's own score, action and reason codes
(`decision_layer.baseline`). It therefore agrees with the engine by construction and can never lower or raise anything;
it exists so the API and the tests work offline and so there is always a defined answer when a model backend fails.

Text triage: keyword matching in English, Hindi and Gujarati. It is deliberately crude: a message that matches nothing
is answered "other" with low confidence, which the safety policy turns into "escalate to a human".
"""

from __future__ import annotations

from typing import Sequence

from decision_layer.backends.base import Backend
from decision_layer.baseline import engine_baseline
from decision_layer.core import Answer, DecisionRequest, DecisionResponse
from decision_layer.questions import ACTIONS, TRIAGE_CATEGORIES

# Order matters: on a tie the earlier (more safety-relevant) category wins.
_KEYWORDS: dict[str, tuple[str, ...]] = {
    "adulteration_report": (
        "adulter", "water added", "added water", "mixing water", "mixed water", "urea", "detergent", "fake milk",
        "पानी मिल", "मिलावट", "यूरिया", "मिला दिया",
        "ભેળસેળ", "પાણી ભેળ", "પાણી મિલ", "મિલાવટ", "યુરિયા",
    ),
    "analyser_problem": (
        "analyser", "analyzer", "machine", "calibrat", "weighing", "scale", "display", "reading is wrong",
        "मशीन", "एनालाइज़र", "एनालाइजर", "रीडिंग", "तराजू", "कांटा", "कैलिब्रेशन",
        "મશીન", "એનાલાઇઝર", "રીડિંગ", "કાંટો", "કેલિબ્રેશન",
    ),
    "payment_dispute": (
        "payment", "paid", "bill", "rate", "amount", "money", "deduct", "dues", "salary",
        "भुगतान", "पैसे", "पैसा", "रकम", "बिल", "भाव", "कटौती", "हिसाब",
        "ચુકવણી", "પૈસા", "રકમ", "બિલ", "ભાવ", "કપાત", "હિસાબ",
    ),
    "quality_complaint": (
        "quality", "fat", "snf", "sour", "spoil", "curdl", "rejected", "low reading",
        "गुणवत्ता", "फैट", "खराब", "खट्टा", "फट", "एसएनएफ",
        "ગુણવત્તા", "ફેટ", "ખરાબ", "ખાટું", "ફાટ", "એસએનએફ",
    ),
}
_ALWAYS_FOLLOW_UP = {"adulteration_report", "payment_dispute"}


def _one_hot(options: Sequence[str], chosen: str, confidence: float) -> dict[str, float]:
    rest = (1.0 - confidence) / max(len(options) - 1, 1)
    return {o: (confidence if o == chosen else rest) for o in options}


class RuleBackend(Backend):
    name = "rule"
    produces_probabilities = False

    def model_version(self) -> str:
        return "rule-v1"

    # ------------------------------------------------------------------ cases
    def _case(self, request: DecisionRequest) -> dict[str, Answer]:
        priority, action = engine_baseline(request.state)
        out: dict[str, Answer] = {}
        for qid, q in request.questions.items():
            if qid == "priority":
                level = str(priority - 1)
                out[qid] = Answer(qid, "score", float(priority - 1), _one_hot(q.options, level, 1.0), 1.0)
            elif qid == "next_action":
                if action not in ACTIONS:
                    action = "re_test"
                out[qid] = Answer(qid, "choice", action, _one_hot(q.options, action, 1.0), 1.0)
        return out

    # ------------------------------------------------------------------ text
    @staticmethod
    def _triage(text: str) -> tuple[str, dict[str, float], float]:
        low = text.lower()
        hits = {c: sum(low.count(k) for k in kws) for c, kws in _KEYWORDS.items()}
        total = sum(hits.values())
        if total == 0:
            probs = {c: 0.05 for c in TRIAGE_CATEGORIES}
            probs["other"] = 0.8
            return "other", probs, 0.35  # unmatched: the confidence is deliberately below the escalation threshold
        best = max(_KEYWORDS, key=lambda c: (hits[c], -list(_KEYWORDS).index(c)))
        share = hits[best] / total
        probs = {c: (hits.get(c, 0) + 0.05) for c in TRIAGE_CATEGORIES}
        norm = sum(probs.values())
        probs = {c: v / norm for c, v in probs.items()}
        return best, probs, round(min(0.9, 0.4 + 0.5 * share), 3)

    def _text(self, request: DecisionRequest) -> dict[str, Answer]:
        category, probs, conf = self._triage(str(request.state))
        out: dict[str, Answer] = {}
        for qid, q in request.questions.items():
            if qid == "text_triage":
                out[qid] = Answer(qid, "choice", category, {k: probs.get(k, 0.0) for k in q.options}, conf)
            elif qid == "needs_human_followup":
                p = 0.95 if category in _ALWAYS_FOLLOW_UP or category == "other" else 0.6
                out[qid] = Answer(qid, "noul", p, {"false": 1 - p, "true": p}, max(p, 1 - p))
        return out

    def _decide_many(self, requests):
        return [
            DecisionResponse(
                answers=self._case(r) if r.kind == "case" else self._text(r),
                backend=self.name,
                model_version=self.model_version(),
                meta={"deterministic": True},
            )
            for r in requests
        ]
