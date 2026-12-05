"""Fakes shared by the decision-layer tests: no model, no network."""

from __future__ import annotations

from decision_layer.backends.base import Backend
from decision_layer.core import Answer, DecisionResponse

FARMER_ALERT = {
    "society_id": "DCS001", "farmer_id": "F042", "date": "2025-11-03", "rank": 1, "score": 1.82,
    "action": "send lab sample", "reason_codes": "LOW_FAT_AND_SNF;VOLUME_UP;PERSISTENT",
    "fat_vs_usual": -0.09, "snf_vs_usual": -0.088, "clr_vs_usual": -0.05, "volume_vs_usual": 0.11,
    "cold_start": False, "society_shift_day": False,
}


def case_answers(priority_level: int, action: str, conf: float = 0.9, meta=None) -> dict[str, Answer]:
    """priority_level is 1..5 (the layer's own urgency); confidence ``conf`` on the top option of each question."""
    rest = (1 - conf) / 4
    pprobs = {str(i): (conf if i == priority_level - 1 else rest) for i in range(5)}
    aprobs = {a: (conf if a == action else (1 - conf) / 2) for a in ("re_test", "lab_sample", "monitor")}
    return {
        "priority": Answer("priority", "score", float(priority_level - 1), pprobs, conf, meta or {}),
        "next_action": Answer("next_action", "choice", action, aprobs, conf, meta or {}),
    }


class ScriptedBackend(Backend):
    """Returns the same scripted answers for every case request (and a fixed triage answer for text)."""

    name = "scripted"

    def __init__(self, answers=None, text_answers=None, fail=False):
        self.answers, self.text_answers, self.fail = answers, text_answers, fail
        self.calls = 0

    def model_version(self):
        return "scripted-1"

    def _decide_many(self, requests):
        self.calls += 1
        if self.fail:
            raise RuntimeError("model exploded")
        return [
            DecisionResponse(dict(self.answers if r.kind == "case" else self.text_answers), self.name, "scripted-1")
            for r in requests
        ]


class FakeLayaAgent:
    """Mimics laya.Agent.predict_batch(states, questions, batch_size=...)."""

    revision = "abc1234567890"

    def __init__(self, choice="re_test", level=2):
        self.calls = []
        self.choice, self.level = choice, level

    def predict_batch(self, states, questions, batch_size=None, **kw):
        self.calls.append({"states": list(states), "questions": questions, "batch_size": batch_size})
        out = []
        for _ in states:
            answers = {}
            for qid, q in questions.items():
                if q["type"] == "choice":
                    labels = list(q["criteria"])
                    pick = self.choice if self.choice in labels else labels[0]
                    probs = {k: (0.8 if k == pick else 0.2 / (len(labels) - 1)) for k in labels}
                    answers[qid] = {"type": "choice", "choice": pick, "probabilities": probs, "answer_confidence": 0.8}
                elif q["type"] == "score":
                    n = len(q["criteria"])
                    probs = {str(i): (0.6 if i == self.level else 0.4 / (n - 1)) for i in range(n)}
                    answers[qid] = {"type": "score", "score": float(self.level), "probabilities": probs}
                else:
                    answers[qid] = {"type": "noul", "noul": 0.7}
            out.append({"answers": answers, "usage": {"input_tokens": 10}})
        return out
