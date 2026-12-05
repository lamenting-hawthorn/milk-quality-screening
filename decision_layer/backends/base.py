"""Backend interface: typed requests in, typed answers (with probabilities and confidence) out."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Sequence

from decision_layer.core import DecisionRequest, DecisionResponse


class Backend(ABC):
    """A decision backend. Implementations must be side-effect free with respect to screening data."""

    name: str = "backend"
    #: True when answer probabilities come from a trained model (so ECE / Brier mean something).
    produces_probabilities: bool = True
    #: True when requests (farmer case data or message text) are sent to another organisation's servers.
    sends_data_off_premises: bool = False

    def available(self) -> tuple[bool, str]:
        """(usable, reason). Never raises and never downloads anything."""
        return True, "ok"

    @abstractmethod
    def model_version(self) -> str:
        """Identifier recorded in the audit log: package/model name plus revision where known."""

    @abstractmethod
    def _decide_many(self, requests: Sequence[DecisionRequest]) -> list[DecisionResponse]:
        ...

    def decide_many(self, requests: Sequence[DecisionRequest]) -> list[DecisionResponse]:
        start = time.perf_counter()
        out = self._decide_many(list(requests))
        if len(out) != len(requests):
            raise RuntimeError(f"{self.name}: returned {len(out)} responses for {len(requests)} requests")
        elapsed = (time.perf_counter() - start) * 1000.0
        # Per-request latency is the batch time shared evenly; a backend that measures its own keeps it.
        return [r if r.latency_ms else _with_latency(r, elapsed / len(out)) for r in out]

    def decide(self, request: DecisionRequest) -> DecisionResponse:
        return self.decide_many([request])[0]


def _with_latency(response: DecisionResponse, latency_ms: float) -> DecisionResponse:
    from dataclasses import replace

    return replace(response, latency_ms=latency_ms)


def group_by_questions(requests: Sequence[DecisionRequest]) -> dict[str, list[int]]:
    """Indices of requests that ask exactly the same questions (they can share a forward pass)."""
    import json

    groups: dict[str, list[int]] = {}
    for i, req in enumerate(requests):
        groups.setdefault(json.dumps(req.questions_wire(), sort_keys=True), []).append(i)
    return groups
