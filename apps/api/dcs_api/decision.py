"""Optional decision-layer hook: annotate new alerts with a suggested priority and next action.

``DCS_DECISION_BACKEND`` selects the backend: ``rule`` (default, deterministic, no model), ``laya`` (on-premises model),
``pplx`` (optional GPU model), ``jev`` (cloud API; also needs ``DECISION_LAYER_ALLOW_CLOUD=1``, see
``docs/decision-layer.md`` for why it is off by default) or ``off`` to disable the hook.

What it does and does not do
----------------------------
* It runs inside the ingest request, only on alerts the scorer has just created, for the calling principal's own society.
  It reads no other tenant's data and creates, hides or closes nothing.
* The answer is stored under ``alert.details["decision_layer"]`` and returned as ``decision`` on the alert. The alert's
  own severity, score and message are never changed, so the engine's signal and the layer's annotation stay separate.
* The layer can only lower the engine's suggested priority / action or flag the alert ``escalate_to_human``; it never
  raises anything and no output rejects milk or touches a payment (see ``decision_layer.policy``).
* If the backend fails, the deterministic rule mapping answers instead (``degraded: true``), so ingest never fails because
  of the layer.
* Only an identifier-free case state reaches a backend: farmer codes and society ids are replaced by a keyed hash
  (``DCS_DECISION_SALT``), and the per-decision audit file (``DCS_DECISION_AUDIT``) stores hashes, not inputs.
"""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)
OFF = {"", "off", "none", "disabled"}


def _import_layer():
    """Import decision_layer, falling back to the repository root when run from a checkout."""
    try:
        import decision_layer  # noqa: F401
    except ImportError:
        root = Path(__file__).resolve().parents[3]
        if (root / "decision_layer").is_dir() and str(root) not in sys.path:
            sys.path.insert(0, str(root))
        import decision_layer  # noqa: F401, F811
    return decision_layer


@dataclass
class DecisionHook:
    layer: object
    pseudonymiser: object
    max_per_batch: int = 50

    @property
    def backend_name(self) -> str:
        return self.layer.backend.name

    def annotate(self, pairs: list) -> dict:
        """``pairs``: [(Alert, CollectionRecord)] just created in this request. Mutates ``alert.details``."""
        if not pairs:
            return {"annotated": 0}
        dl = _import_layer()
        requests = [
            dl.signal_request(
                scorer=a.scorer, severity=a.severity, score=a.score, details=a.details or {},
                society_id=a.society_id, farmer_code=rec.farmer_code, day=a.day, pseudonymiser=self.pseudonymiser,
            )
            for a, rec in pairs
        ]
        decisions = []
        head, tail = requests[: self.max_per_batch], requests[self.max_per_batch :]
        decisions += self.layer.assess_cases(head)
        if tail:  # protect request latency: anything over the cap gets the deterministic mapping
            rule = dl.DecisionLayer(dl.RuleBackend(), policy=self.layer.policy, audit=self.layer.audit)
            decisions += rule.assess_cases(tail)
        for (alert, _), d in zip(pairs, decisions):
            alert.details = {**(alert.details or {}), "decision_layer": {
                "priority": d.final_priority, "next_action": d.final_next_action, "confidence": d.confidence,
                "escalate_to_human": d.escalate_to_human, "lowered": d.lowered,
                "engine_priority": d.engine_priority, "engine_next_action": d.engine_next_action,
                "backend": d.backend, "model_version": d.model_version, "audit_id": d.audit_id,
                "degraded": d.degraded, "notes": list(d.notes), "policy_version": self.layer.policy.version,
            }}
        return {
            "annotated": len(decisions), "backend": decisions[0].backend, "model_version": decisions[0].model_version,
            "escalated": sum(d.escalate_to_human for d in decisions), "lowered": sum(d.lowered for d in decisions),
            "degraded": any(d.degraded for d in decisions),
        }


def build_decision_hook(backend: str | None, audit_path: str | None = None, salt: str | None = None):
    """None when disabled. Raises ValueError for an unknown backend name (fail at start-up, not at ingest)."""
    name = (backend or "").strip().lower()
    if name in OFF:
        return None
    try:
        dl = _import_layer()
    except ImportError:
        if name != "rule":
            raise
        # The API image only contains apps/; without the package the default (rule) hook cannot run.
        log.warning("decision_layer package not importable: decision hook disabled (alerts are stored without annotation)")
        return None
    sink = dl.JsonlAuditSink(audit_path) if audit_path else None
    layer = dl.DecisionLayer(dl.build_backend(name), audit=dl.AuditLog(sink) if sink else None)
    pseud = dl.Pseudonymiser(salt if salt is not None else os.getenv("DECISION_LAYER_SALT"))
    if not pseud.stable:
        log.warning("DCS_DECISION_SALT is not set: decision-layer case references change on every restart")
    return DecisionHook(layer, pseud)
