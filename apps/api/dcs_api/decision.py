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
* The layer lowers the engine's suggested priority / action within limits or flags the alert ``escalate_to_human``; an
  explicit check keeps the final values at or below the engine's and no output rejects milk or touches a payment (see ``decision_layer.policy``).
* If the backend fails, the deterministic rule mapping answers instead (``degraded: true``), so ingest never fails because
  of the layer.
* **Latency budget.** A configured model (anything but ``rule``) runs inside the ingest request only within a wall-clock
  budget (``DCS_DECISION_BUDGET_S``, default 2 s in total, checked per chunk of ``chunk_size`` alerts and enforced with a
  timeout on each chunk). Alerts not reached in time get the rule mapping and ``rescore_pending: true`` in their stored
  annotation; ``rescore_pending`` below re-runs the model on them outside the request (call it from a periodic job). A model
  call that overruns is abandoned, not cancelled: it may finish in a background thread, and its result is discarded.
* **Audit after commit.** Per-decision audit records are prepared during ingest but written only after the database
  transaction commits (``flush_audit``), stamped ``transaction: committed``; if the request fails they are written with
  ``transaction: rolled_back`` so the audit file never claims a decision about an alert that does not exist.
* Only an identifier-free case state reaches a backend: farmer codes and society ids are replaced by a keyed hash
  (``DCS_DECISION_SALT``; ``DECISION_LAYER_SALT`` is accepted as an alias), and the per-decision audit file (``DCS_DECISION_AUDIT``) stores hashes, not inputs.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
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


PENDING_KEY = "decision_audit_pending"  # Session.info key: audit records prepared in this request


@dataclass
class DecisionHook:
    layer: object
    pseudonymiser: object
    max_per_batch: int = 50
    budget_s: float = 2.0
    chunk_size: int = 5

    @property
    def backend_name(self) -> str:
        return self.layer.backend.name

    # ------------------------------------------------------------------ inference within the latency budget
    def _decide(self, dl, requests: list, pending: list) -> tuple[list, list[bool]]:
        """Decisions for ``requests`` plus, per request, whether it was answered by the rule backend because the budget
        ran out (and so should be re-scored later)."""
        rule = dl.DecisionLayer(dl.RuleBackend(), policy=self.layer.policy, audit=self.layer.audit)
        if self.layer.backend.name == "rule":
            return self.layer.assess_cases(requests, pending), [False] * len(requests)
        decisions: list = []
        deadline = time.monotonic() + max(0.0, self.budget_s)
        i = 0
        while i < len(requests) and i < self.max_per_batch:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            chunk = requests[i : i + self.chunk_size][: self.max_per_batch - i]
            chunk_pending: list = []
            ex = ThreadPoolExecutor(max_workers=1)
            fut = ex.submit(self.layer.assess_cases, chunk, chunk_pending)
            try:
                got = fut.result(timeout=remaining)
            except FutureTimeout:
                log.warning("decision backend %s exceeded the %.1fs ingest budget; using rules for the rest",
                            self.layer.backend.name, self.budget_s)
                ex.shutdown(wait=False)
                break
            except Exception:  # noqa: BLE001 - assess_cases already degrades; anything else must not fail ingest
                log.exception("decision backend failed inside the budget")
                ex.shutdown(wait=False)
                break
            ex.shutdown(wait=False)
            decisions += got
            pending += chunk_pending
            i += len(chunk)
        late = [False] * len(decisions)
        rest = requests[len(decisions):]
        if rest:  # budget or cap reached: deterministic mapping now, model later
            decisions += rule.assess_cases(rest, pending)
            late += [True] * len(rest)
        return decisions, late

    def annotate(self, pairs: list, pending: list | None = None) -> dict:
        """``pairs``: [(Alert, CollectionRecord)] just created in this request. Mutates ``alert.details``.

        ``pending`` receives the prepared audit records; the caller writes them with ``flush_audit`` after commit."""
        if not pairs:
            return {"annotated": 0}
        dl = _import_layer()
        pending = pending if pending is not None else []
        requests = [
            dl.signal_request(
                scorer=a.scorer, severity=a.severity, score=a.score, details=a.details or {},
                society_id=a.society_id, farmer_code=rec.farmer_code, day=a.day, pseudonymiser=self.pseudonymiser,
            )
            for a, rec in pairs
        ]
        decisions, late = self._decide(dl, requests, pending)
        for (alert, _), d, is_late in zip(pairs, decisions, late):
            alert.details = {**(alert.details or {}), "decision_layer": {
                "priority": d.final_priority, "next_action": d.final_next_action, "confidence": d.confidence,
                "escalate_to_human": d.escalate_to_human, "lowered": d.lowered,
                "action_lowered": d.action_lowered, "priority_lowered": d.priority_lowered,
                "engine_priority": d.engine_priority, "engine_next_action": d.engine_next_action,
                "backend": d.backend, "model_version": d.model_version, "audit_id": d.audit_id,
                "degraded": d.degraded, "notes": list(d.notes), "policy_version": self.layer.policy.version,
                **({"rescore_pending": True, "requested_backend": self.layer.backend.name} if is_late else {}),
            }}
        return {
            "annotated": len(decisions), "backend": decisions[0].backend, "model_version": decisions[0].model_version,
            "escalated": sum(d.escalate_to_human for d in decisions), "lowered": sum(d.lowered for d in decisions),
            "degraded": any(d.degraded for d in decisions), "rescore_pending": sum(late),
        }

    def flush_audit(self, db, transaction: str) -> int:
        """Write this request's prepared audit records (after commit: ``committed``; on failure: ``rolled_back``)."""
        pending = db.info.pop(PENDING_KEY, None)
        return self.layer.flush_pending(pending, transaction) if pending else 0

    def rescore_pending(self, db, limit: int = 100) -> int:
        """Re-run the configured model on alerts the budget left on the rule mapping. Run outside a request (cron/CLI)."""
        from sqlalchemy import select

        from .models import Alert, CollectionRecord

        dl = _import_layer()
        done = 0
        pending: list = []
        for alert in db.scalars(select(Alert).order_by(Alert.created_at.desc()).limit(max(limit * 20, 200))):
            if done >= limit:
                break
            if not (alert.details or {}).get("decision_layer", {}).get("rescore_pending"):
                continue
            rec = db.get(CollectionRecord, alert.record_id)
            req = dl.signal_request(scorer=alert.scorer, severity=alert.severity, score=alert.score,
                                    details={k: v for k, v in (alert.details or {}).items() if k != "decision_layer"},
                                    society_id=alert.society_id, farmer_code=rec.farmer_code, day=alert.day,
                                    pseudonymiser=self.pseudonymiser)
            d = self.layer.assess_cases([req], pending)[0]
            alert.details = {**alert.details, "decision_layer": {
                "priority": d.final_priority, "next_action": d.final_next_action, "confidence": d.confidence,
                "escalate_to_human": d.escalate_to_human, "lowered": d.lowered, "action_lowered": d.action_lowered,
                "priority_lowered": d.priority_lowered, "engine_priority": d.engine_priority,
                "engine_next_action": d.engine_next_action, "backend": d.backend, "model_version": d.model_version,
                "audit_id": d.audit_id, "degraded": d.degraded, "notes": list(d.notes),
                "policy_version": self.layer.policy.version, "rescored": True}}
            done += 1
        db.commit()
        self.layer.flush_pending(pending, "committed")
        return done


def build_decision_hook(backend: str | None, audit_path: str | None = None, salt: str | None = None,
                        budget_s: float = 2.0):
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
    pseud = dl.Pseudonymiser(salt if salt is not None else (os.getenv("DCS_DECISION_SALT") or os.getenv("DECISION_LAYER_SALT")))
    if not pseud.stable:
        log.warning("DCS_DECISION_SALT is not set: decision-layer case references change on every restart")
    return DecisionHook(layer, pseud, budget_s=budget_s)
