"""The typed questions the decision layer asks.

Case questions are asked about one screening case that an engine has *already flagged*. The layer never creates
alerts. There is deliberately no "reject", "penalise" or "stop collection" option anywhere in these schemas.
"""

from __future__ import annotations

from decision_layer.core import Question

ACTIONS = ("re_test", "lab_sample", "monitor")
#: Severity order used by the safety policy: a higher number is a heavier follow-up.
ACTION_SEVERITY = {"monitor": 0, "re_test": 1, "lab_sample": 2}

PRIORITY_LEVELS = (
    "1: routine, review when convenient",
    "2: low, review within a few days",
    "3: moderate, review at the next collection visit",
    "4: high, review within a day",
    "5: very high, review today",
)

PRIORITY = Question(
    id="priority",
    type="score",
    instructions=(
        "How urgent is human follow-up of this milk-quality screening signal? It is a statistical signal, not proof "
        "of adulteration. Rate only how soon a person should look at it."
    ),
    criteria=PRIORITY_LEVELS,
)

NEXT_ACTION = Question(
    id="next_action",
    type="choice",
    instructions=(
        "Which follow-up should the dairy society do next for this screening signal? Choose the lightest step that "
        "is still prudent. No option rejects milk or penalises a farmer."
    ),
    criteria={
        "re_test": "re-test the same farmer's milk on the analyser at the next collection",
        "lab_sample": "take a sealed sample and send it to a laboratory for confirmation",
        "monitor": "no extra test now; keep watching the next collections",
    },
)

CASE_QUESTIONS = {PRIORITY.id: PRIORITY, NEXT_ACTION.id: NEXT_ACTION}

TRIAGE_CATEGORIES = {
    "quality_complaint": "complaint about milk quality, low fat or SNF readings, souring or rejected milk",
    "payment_dispute": "disagreement about payment, rate, deductions, bill or amount received",
    "analyser_problem": "the milk analyser, weighing scale or display is faulty, wrong or needs calibration",
    "adulteration_report": "a report that someone added water or another substance to milk",
    "other": "anything else, including greetings, questions about timings or unclear messages",
}

TEXT_TRIAGE = Question(
    id="text_triage",
    type="choice",
    instructions=(
        "A message from a dairy cooperative secretary or a farmer, in English, Hindi or Gujarati. "
        "What is it mainly about?"
    ),
    criteria=TRIAGE_CATEGORIES,
)

NEEDS_HUMAN = Question(
    id="needs_human_followup",
    type="noul",
    instructions="Does this message need a person from the union to follow up with the sender?",
)

TEXT_QUESTIONS = {TEXT_TRIAGE.id: TEXT_TRIAGE, NEEDS_HUMAN.id: NEEDS_HUMAN}

#: Categories where a human always reads the message, whatever the model's confidence.
ALWAYS_HUMAN_CATEGORIES = frozenset({"adulteration_report", "payment_dispute"})
