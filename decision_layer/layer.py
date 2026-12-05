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
from decision_layer.core import BackendError, DecisionRequest, DecisionResponse, InvalidAnswerError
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
    def _run(self, requests: Sequence[DecisionRequest]) -> tuple[list[DecisionResponse], str | None, bool]:
        """(responses, error text or None, whether the failure was an invalid answer)."""
        ok, reason = self.backend.available()
        try:
            if not ok:
                raise BackendError(reason)
            return self.backend.decide_many(requests), None, False
        except Exception as exc:  # any backend failure degrades to the deterministic mapping, never to no answer
            log.warning("decision backend %s failed (%r); falling back to %s", self.backend.name, exc, self.fallback.name)
            return self.fallback.decide_many(requests), f"{type(exc).__name__}: {exc}", isinstance(exc, InvalidAnswerError)

    def _audit(self, request: DecisionRequest, response: DecisionResponse, decision, error: str | None,
               pending: list | None = None) -> dict:
        """Write the audit record now, or (``pending`` given) only prepare it so the caller can write it after its own
        transaction outcome is known: :meth:`flush_pending`."""
        emit = self.audit.record if pending is None else self.audit.prepare
        rec = emit(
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
        if pending is not None:
            pending.append(rec)
        return rec

    def flush_pending(self, pending: list, transaction: str) -> int:
        """Write prepared audit records, stamped ``transaction`` (``committed`` or ``rolled_back``). Returns the count."""
        n = 0
        while pending:
            self.audit.write_prepared(pending.pop(0), transaction=transaction)
            n += 1
        return n

    @staticmethod
    def _escalate_if_invalid(decision, invalid: bool):
        """An invalid backend answer is a backend failure: the rule fallback answered, and a person must look."""
        from dataclasses import replace

        if not invalid:
            return decision
        extra = {"needs_human_followup": True} if hasattr(decision, "needs_human_followup") else {}
        return replace(decision, escalate_to_human=True, notes=(*decision.notes, "backend_returned_invalid_answer"), **extra)

    # ------------------------------------------------------------------ public
    def assess_cases(self, requests: Sequence[DecisionRequest], pending: list | None = None) -> list[CaseDecision]:
        """Priority / next action for already-flagged cases. Order of results matches the requests.

        With ``pending`` (a list) audit records are prepared but not written; see :meth:`flush_pending`."""
        from dataclasses import replace

        if not requests:
            return []
        responses, error, invalid = self._run(requests)
        out = []
        for req, resp in zip(requests, responses):
            decision = self._escalate_if_invalid(self.policy.apply_case(req.state, resp), invalid)
            rec = self._audit(req, resp, decision, error, pending)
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
        responses, error, invalid = self._run(requests)
        out = []
        for req, resp in zip(requests, responses):
            decision = self._escalate_if_invalid(self.policy.apply_text(resp), invalid)
            rec = self._audit(req, resp, decision, error)
            out.append(replace(decision, case_ref=req.case_ref, inputs_hash=req.inputs_hash(),
                               audit_id=rec["audit_id"], degraded=error is not None))
        return out

    def triage_text(self, request: DecisionRequest) -> TriageDecision:
        return self.triage_texts([request])[0]
