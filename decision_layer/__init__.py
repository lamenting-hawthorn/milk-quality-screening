"""System One decision layer above the statistical screening engines.

Answers typed questions (priority, next action, text triage) about cases an engine has already flagged. It can lower
or route; it never raises severity, penalises, or rejects. See docs/decision-layer.md.
"""

from decision_layer.audit import AuditLog, JsonlAuditSink, MemoryAuditSink, verify_chain
from decision_layer.backends import (
    BACKENDS,
    Backend,
    JevBackend,
    LayaBackend,
    PplxDeciderBackend,
    RuleBackend,
    build_backend,
)
from decision_layer.core import Answer, BackendError, DecisionRequest, DecisionResponse, Question
from decision_layer.layer import DecisionLayer
from decision_layer.policy import CaseDecision, SafetyPolicy, TriageDecision
from decision_layer.serialise import (
    Pseudonymiser,
    farmer_alert_request,
    redact_text,
    signal_request,
    society_case_request,
    text_request,
)

__version__ = "0.1.0"
__all__ = [
    "BACKENDS", "Answer", "AuditLog", "Backend", "BackendError", "CaseDecision", "DecisionLayer", "DecisionRequest",
    "DecisionResponse", "JevBackend", "JsonlAuditSink", "LayaBackend", "MemoryAuditSink", "PplxDeciderBackend",
    "Pseudonymiser", "Question", "RuleBackend", "SafetyPolicy", "TriageDecision", "build_backend",
    "farmer_alert_request", "redact_text", "signal_request", "society_case_request", "text_request", "verify_chain",
]
