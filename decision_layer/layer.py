"""DecisionLayer: backend + safety policy + audit, with a deterministic fallback.

The layer sits above the statistical engines. It is only ever given cases an engine has already flagged and it returns
an annotation (priority, next action, confidence, escalation flag); it does not create, hide, close or act on alerts.
"""

from __future__ import annotations

import logging
import os
from typing import Sequence

from decision_layer.audit import AuditLog
from decision_layer.backends import RuleBackend, build_backend
from decision_layer.backends.base import Backend
from decision_layer.core import BackendError, DecisionRequest, DecisionResponse
from decision_layer.policy import CaseDecision, SafetyPolicy, TriageDecision, answers_for_audit

log = logging.getLogger(__name__)
BACKEND_ENV = "DECISION_LAYER_BACKEND"
AUDIT_ENV = "DECISION_LAYER_AUDIT"


class DecisionLayer:
    def __init__(
        self,
        backend: Backend | None = None,
        policy: SafetyPolicy | None = None,
        audit: AuditLog | None = None,
        fallback: Backend | None = None,
    ):
        self.backend = backend or RuleBackend()
        self.policy = policy or SafetyPolicy()
        self.audit = audit or AuditLog()
        self.fallback = fallback or RuleBackend()

    @classmethod
    def from_env(cls, name: str | None = None, **backend_kwargs) -> "DecisionLayer":
        """Backend from ``DECISION_LAYER_BACKEND`` (default ``rule``); JSONL audit file from ``DECISION_LAYER_AUDIT``."""
        from decision_layer.audit import JsonlAuditSink

        backend = build_backend(name or os.environ.get(BACKEND_ENV, "rule"), **backend_kwargs)
        path = os.environ.get(AUDIT_ENV)
        return cls(backend, audit=AuditLog(JsonlAuditSink(path)) if path else None)

    # ------------------------------------------------------------------ internals
    def _run(self, requests: Sequence[DecisionRequest]) -> tuple[list[DecisionResponse], str | None]:
        ok, reason = self.backend.available()
        try:
            if not ok:
                raise BackendError(reason)
            return self.backend.decide_many(requests), None
        except Exception as exc:  # any backend failure degrades to the deterministic mapping, never to no answer
            log.warning("decision backend %s failed (%r); falling back to %s", self.backend.name, exc, self.fallback.name)
            return self.fallback.decide_many(requests), f"{type(exc).__name__}: {exc}"

    def _audit(self, request: DecisionRequest, response: DecisionResponse, decision, error: str | None) -> dict:
        return self.audit.record(
            kind=request.kind,
            case_ref=request.case_ref,
            backend=response.backend,
            requested_backend=self.backend.name,
            model_version=response.model_version,
            policy_version=self.policy.version,
            inputs_hash=request.inputs_hash(),
            answers=answers_for_audit(response.answers),
            outcome=decision.to_dict(),
            latency_ms=round(response.latency_ms, 3),
            degraded=error is not None,
            error=error,
        )

    # ------------------------------------------------------------------ public
    def assess_cases(self, requests: Sequence[DecisionRequest]) -> list[CaseDecision]:
        """Priority / next action for already-flagged cases. Order of results matches the requests."""
        from dataclasses import replace

        if not requests:
            return []
        responses, error = self._run(requests)
        out = []
        for req, resp in zip(requests, responses):
            decision = self.policy.apply_case(req.state, resp)
            rec = self._audit(req, resp, decision, error)
            out.append(replace(decision, case_ref=req.case_ref, inputs_hash=req.inputs_hash(),
                               audit_id=rec["audit_id"], degraded=error is not None))
        return out

    def assess_case(self, request: DecisionRequest) -> CaseDecision:
        return self.assess_cases([request])[0]

    def triage_texts(self, requests: Sequence[DecisionRequest]) -> list[TriageDecision]:
        """Category + needs-human-follow-up for secretary / farmer messages. Text is only ever routed."""
        from dataclasses import replace

        if not requests:
            return []
        responses, error = self._run(requests)
        out = []
        for req, resp in zip(requests, responses):
            decision = self.policy.apply_text(resp)
            rec = self._audit(req, resp, decision, error)
            out.append(replace(decision, case_ref=req.case_ref, inputs_hash=req.inputs_hash(),
                               audit_id=rec["audit_id"], degraded=error is not None))
        return out

    def triage_text(self, request: DecisionRequest) -> TriageDecision:
        return self.triage_texts([request])[0]
