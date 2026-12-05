"""Typed request/response objects shared by every decision backend.

The wire format of a question (``type`` / ``instructions`` / ``criteria``) is the one Laya, pplx-decider and
Jev all accept, so the model backends can pass ``Question.to_wire()`` straight through.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Mapping

QUESTION_TYPES = ("choice", "score", "noul")


class BackendError(RuntimeError):
    """A backend could not produce a valid answer (unavailable, transport error, out-of-schema answer)."""


class InvalidAnswerError(BackendError):
    """The backend answered, but the answer is not a valid one (NaN, out of range, not a distribution, wrong schema)."""


@dataclass(frozen=True)
class Question:
    """One typed question. ``criteria`` is label -> description (choice) or an ordered level list (score)."""

    id: str
    type: str
    instructions: str
    criteria: Mapping[str, str] | tuple[str, ...] | None = None

    def __post_init__(self):
        if self.type not in QUESTION_TYPES:
            raise ValueError(f"question {self.id!r}: unknown type {self.type!r}")
        if self.type == "choice" and not (isinstance(self.criteria, Mapping) and self.criteria):
            raise ValueError(f"question {self.id!r}: a choice question needs a non-empty label -> description mapping")
        if self.type == "score" and not (isinstance(self.criteria, (tuple, list)) and len(self.criteria) >= 2):
            raise ValueError(f"question {self.id!r}: a score question needs at least two ordered levels")

    @property
    def options(self) -> tuple[str, ...]:
        """Answer keys: choice labels, score level indices as strings, or ('false', 'true') for noul."""
        if self.type == "choice":
            return tuple(self.criteria)
        if self.type == "score":
            return tuple(str(i) for i in range(len(self.criteria)))
        return ("false", "true")

    def to_wire(self) -> dict[str, Any]:
        wire: dict[str, Any] = {"type": self.type, "instructions": self.instructions}
        if self.type == "choice":
            wire["criteria"] = dict(self.criteria)
        elif self.type == "score":
            wire["criteria"] = list(self.criteria)
        return wire


@dataclass(frozen=True)
class DecisionRequest:
    """A state plus typed questions about it.

    ``state`` is a structured, identifier-free dict for a screening case (``kind="case"``) or redacted free text
    (``kind="text"``). ``case_ref`` is a pseudonymous reference used only for audit and joining results back; it is
    never shown to a model.
    """

    state: Mapping[str, Any] | str
    questions: Mapping[str, Question]
    kind: str = "case"
    case_ref: str = ""

    def state_text(self) -> str:
        from decision_layer.serialise import render_state

        return self.state if isinstance(self.state, str) else render_state(self.state)

    def questions_wire(self) -> dict[str, dict[str, Any]]:
        return {qid: q.to_wire() for qid, q in self.questions.items()}

    def inputs_hash(self) -> str:
        """SHA-256 of exactly what a model would see (state text + question definitions)."""
        payload = json.dumps(
            {"state": self.state_text(), "questions": self.questions_wire()}, sort_keys=True, ensure_ascii=False
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Answer:
    """One typed answer. ``value`` is the choice label, the expected 0-based level (score) or P(yes) (noul)."""

    question_id: str
    qtype: str
    value: Any
    probabilities: Mapping[str, float]
    confidence: float  # max probability: how sure the backend is of its top answer, in [0, 1]
    meta: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.qtype,
            "value": self.value,
            "probabilities": {k: round(float(v), 4) for k, v in self.probabilities.items()},
            "confidence": round(float(self.confidence), 4),
        }


@dataclass(frozen=True)
class DecisionResponse:
    answers: Mapping[str, Answer]
    backend: str
    model_version: str
    latency_ms: float = 0.0
    meta: Mapping[str, Any] = field(default_factory=dict)


PROB_SUM_TOLERANCE = 0.05  # probabilities are rounded by some backends; anything further from 1 is not a distribution
SCORE_TOLERANCE = 0.25  # |reported score - expected level under the probabilities| allowed (rounding of the wire values)


def _prob(value: Any, where: str) -> float:
    p = float(value)
    if not math.isfinite(p) or not 0.0 <= p <= 1.0:
        raise InvalidAnswerError(f"{where}: probability {value!r} is not a finite number in [0, 1]")
    return p


def _check_distribution(qid: str, probs: Mapping[str, float]) -> None:
    if not probs:
        raise InvalidAnswerError(f"{qid}: no probabilities supplied")
    total = sum(probs.values())
    if abs(total - 1.0) > PROB_SUM_TOLERANCE:
        raise InvalidAnswerError(f"{qid}: probabilities sum to {total:.4f}, not 1")


def answer_from_wire(question: Question, wire: Mapping[str, Any]) -> Answer:
    """Convert a Laya/pplx/Jev answer object into an ``Answer``, refusing anything outside the question's schema.

    Non-finite numbers, probabilities outside [0, 1], distributions that do not sum to 1 (within a small tolerance) and
    scores inconsistent with their probabilities raise :class:`InvalidAnswerError`; the decision layer treats that as a
    backend failure (rule fallback, escalate to a human).
    """
    try:
        if question.type == "choice":
            probs = {str(k): _prob(v, question.id) for k, v in wire["probabilities"].items()}
            label = str(wire["choice"])
            if label not in question.criteria or set(probs) - set(question.criteria):
                raise InvalidAnswerError(f"{question.id}: answer {label!r} is not one of {list(question.criteria)}")
            _check_distribution(question.id, probs)
            return Answer(question.id, "choice", label, probs, max(probs.values()))
        if question.type == "score":
            levels = len(question.criteria)
            probs = {str(k): _prob(v, question.id) for k, v in wire["probabilities"].items()}
            if set(probs) - {str(i) for i in range(levels)}:
                raise InvalidAnswerError(f"{question.id}: probability keys {sorted(probs)} are not levels 0..{levels - 1}")
            _check_distribution(question.id, probs)
            value = float(wire["score"])
            if not math.isfinite(value) or not 0.0 <= value <= levels - 1:
                raise InvalidAnswerError(f"{question.id}: score {value} outside 0..{levels - 1}")
            expected = sum(int(k) * v for k, v in probs.items()) / sum(probs.values())
            if abs(value - expected) > SCORE_TOLERANCE:
                raise InvalidAnswerError(f"{question.id}: score {value} inconsistent with probabilities (expected {expected:.2f})")
            return Answer(question.id, "score", value, probs, max(probs.values()))
        p = float(wire["noul"])
        if not math.isfinite(p) or not 0.0 <= p <= 1.0:
            raise InvalidAnswerError(f"{question.id}: noul {p} outside [0, 1]")
        return Answer(question.id, "noul", p, {"false": 1.0 - p, "true": p}, max(p, 1.0 - p))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InvalidAnswerError(f"{question.id}: malformed answer from backend ({exc!r})") from exc
