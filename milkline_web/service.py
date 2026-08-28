"""Shared deterministic operations used by MilkLine's manual and WebMCP paths."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from milkline_web.config import Settings
from milkline_web.db import Database, utc_now
from milkline_web.engine_adapter import (
    RULE_THRESHOLDS,
    Fixture,
    analyze_report,
    canonical_json,
    digest,
    list_reports,
    load_fixture,
)
from milkline_web.security import CapabilityError, sign_capability, verify_capability


class DomainError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


@dataclass(frozen=True)
class SessionContext:
    raw_session: str
    session_hash: str
    generation: int


class MilkLineService:
    def __init__(self, settings: Settings, database: Database, fixture: Fixture | None = None):
        self.settings = settings
        self.database = database
        self.fixture = fixture or load_fixture()
        self._screen_lock = threading.Lock()
        self.invalid_report = json.loads(
            (Path(__file__).resolve().parents[1] / "demo_data" / "invalid_report.json").read_text(encoding="utf-8")
        )

    def reports(self, session_hash: str) -> list[dict[str, Any]]:
        reports = list_reports(self.fixture)
        with self.database.connection() as connection:
            screened = {
                row["report_id"]
                for row in connection.execute(
                    """
                    SELECT DISTINCT case_data.report_id
                    FROM case_decisions AS decision
                    JOIN review_cases AS case_data ON case_data.case_id = decision.case_id
                    WHERE decision.session_hash = ?
                    """,
                    (session_hash,),
                ).fetchall()
            }
        for report in reports:
            report["status"] = "screened" if report["report_id"] in screened else "available"
        reports.append(
            {
                "report_id": self.invalid_report["report_id"],
                "period": self.invalid_report["period"],
                "label": "Malformed sample",
                "row_count": 1,
                "report_hash": digest(self.invalid_report),
                "synthetic": True,
                "status": "invalid",
            }
        )
        return reports

    def validate_report(self, report_id: str) -> dict[str, Any]:
        if report_id == self.invalid_report["report_id"]:
            raise DomainError("VALIDATION_FAILED", self.invalid_report["message"], 422)
        try:
            report = self.fixture.report(report_id)
        except KeyError as error:
            raise DomainError("NOT_FOUND", "The requested synthetic report does not exist.", 404) from error
        validation_version = f"val_{report['report_hash'][:20]}"
        return {
            "report_id": report_id,
            "period": report["period"],
            "validation_version": validation_version,
            "eligible": True,
            "row_count": report["row_count"],
            "required_fields": {"present": True, "missing": []},
            "warnings": [],
            "untrusted_report_text": (
                self.fixture.manifest["untrusted_report_text"]
                if report_id == "facility-alpha-2026-04"
                else None
            ),
            "synthetic": True,
            "limitation": "Validation checks the synthetic report contract; it is not a laboratory result.",
        }

    def screen_report(self, report_id: str, validation_version: str) -> dict[str, Any]:
        validation = self.validate_report(report_id)
        if validation["validation_version"] != validation_version:
            raise DomainError("STALE_CONTEXT", "The report validation is out of date. Validate it again.", 409)
        if not self._screen_lock.acquire(blocking=False):
            raise DomainError("ALREADY_RUNNING", "Another screening run is already in progress.", 409, retryable=True)
        try:
            analysis = analyze_report(self.fixture, report_id)
        finally:
            self._screen_lock.release()
        report = analysis["report"]
        run_summary = {
            "comparison_periods": analysis["comparison_periods"],
            "case_count": len(analysis["cases"]),
            "notice": analysis["notice"],
        }
        with self.database.immediate_transaction() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO analysis_runs
                (run_id, report_id, report_hash, validation_version, run_hash, engine_version,
                 methodology_version, rows_reviewed, bundle_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis["run_id"],
                    report_id,
                    report["report_hash"],
                    validation_version,
                    analysis["run_hash"],
                    analysis["engine_version"],
                    analysis["methodology_version"],
                    analysis["rows_reviewed"],
                    canonical_json(run_summary),
                    utc_now(),
                ),
            )
            for case in analysis["cases"]:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO review_cases
                    (case_id, run_id, report_id, case_version, society_id, period, category,
                     priority, rule_ids_json, evidence_json, evidence_digest)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        case["case_id"],
                        analysis["run_id"],
                        report_id,
                        case["case_version"],
                        case["society_id"],
                        case["period"],
                        case["category"],
                        case["priority"],
                        canonical_json(case["evidence"]["rule_ids"]),
                        canonical_json(case),
                        case["evidence_digest"],
                    ),
                )
        return {
            "report_id": report_id,
            "run_id": analysis["run_id"],
            "run_hash": analysis["run_hash"],
            "state": "completed",
            "rows_reviewed": analysis["rows_reviewed"],
            "case_count": len(analysis["cases"]),
            "comparison_periods": analysis["comparison_periods"],
            "methodology_version": analysis["methodology_version"],
            "engine_version": analysis["engine_version"],
            "notice": analysis["notice"],
        }

    def list_cases(
        self,
        session: SessionContext,
        report_id: str,
        run_id: str,
        focus: str,
        exclude_low_volume: bool,
        limit: int,
    ) -> dict[str, Any]:
        self._require_run(report_id, run_id)
        with self.database.connection() as connection:
            rows = connection.execute(
                """
                SELECT evidence_json FROM review_cases
                WHERE report_id = ? AND run_id = ?
                ORDER BY CASE priority WHEN 'RESAMPLE' THEN 0 WHEN 'REVIEW' THEN 1 WHEN 'MONITOR' THEN 2 ELSE 3 END,
                         case_id
                """,
                (report_id, run_id),
            ).fetchall()
            decided = {
                row["case_id"]
                for row in connection.execute(
                    "SELECT case_id FROM case_decisions WHERE session_hash = ?",
                    (session.session_hash,),
                ).fetchall()
            }
        cases = [json.loads(row["evidence_json"]) for row in rows]
        if focus == "repeated_density":
            cases = [case for case in cases if "DENSITY" in case["category"]]
        if exclude_low_volume:
            cases = [case for case in cases if not case["evidence"]["low_volume"]]
        summaries = [
            {
                "case_id": case["case_id"],
                "society_id": case["society_id"],
                "period": case["period"],
                "category": case["category"],
                "priority": case["priority"],
                "reason": case["reason"],
                "status": "DECIDED" if case["case_id"] in decided else "OPEN",
                "evidence_complete": not bool(case["evidence"]["missing_evidence"]),
                "evidence_version": case["evidence_version"],
                "low_volume": case["evidence"]["low_volume"],
            }
            for case in cases[:limit]
        ]
        empty_reason = "none_in_run" if not rows else "filtered" if not summaries else None
        return {
            "report_id": report_id,
            "run_id": run_id,
            "focus": focus,
            "exclude_low_volume": exclude_low_volume,
            "cases": summaries,
            "empty_reason": empty_reason,
            "notice": (
                "Screening found no review cases in this report; this is not proof of safety."
                if empty_reason == "none_in_run"
                else "No cases match these filters; this is not proof of safety."
                if empty_reason == "filtered"
                else analysis_notice()
            ),
        }

    def case_evidence(self, session: SessionContext, report_id: str, run_id: str, case_id: str) -> dict[str, Any]:
        case = self._require_case(report_id, run_id, case_id)
        receipt = self._receipt_for_case(session.session_hash, case_id)
        return {
            **case,
            "report_id": report_id,
            "run_id": run_id,
            "rule_thresholds": {
                rule_id: RULE_THRESHOLDS[rule_id] for rule_id in case["evidence"]["rule_ids"]
            },
            "status": "DECIDED" if receipt else "OPEN",
            "receipt_id": receipt["receipt_id"] if receipt else None,
        }

    def create_draft(
        self,
        session: SessionContext,
        report_id: str,
        case_id: str,
        run_id: str,
        evidence_version: str,
        reason: str,
    ) -> dict[str, Any]:
        if not self._run_is_current(self._require_run(report_id, run_id)):
            raise DomainError("DRAFT_STALE", "The screening method changed. Screen the report again.", 409)
        case = self._require_case(report_id, run_id, case_id)
        if case["evidence_version"] != evidence_version:
            raise DomainError("DRAFT_STALE", "The case evidence changed. Refresh it before drafting.", 409)
        if self._receipt_for_case(session.session_hash, case_id):
            raise DomainError("INVALID_STATE", "This case already has a human-recorded decision.", 409)
        proposal = reason.strip()
        nonce = secrets.token_urlsafe(24)
        nonce_hash = hashlib.sha256(nonce.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        payload = {
            "purpose": "CONTROLLED_RESAMPLE_DRAFT",
            "session_hash": session.session_hash,
            "session_generation": session.generation,
            "report_id": report_id,
            "run_id": run_id,
            "case_id": case_id,
            "case_version": case["case_version"],
            "evidence_digest": case["evidence_digest"],
            "proposal_digest": digest(proposal),
            "action": "CONTROLLED_RESAMPLE",
            "nonce": nonce,
            "issued_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=10)).isoformat(),
        }
        with self.database.immediate_transaction() as connection:
            self._require_current_session(connection, session)
            if connection.execute(
                "SELECT 1 FROM case_decisions WHERE session_hash = ? AND case_id = ?",
                (session.session_hash, case_id),
            ).fetchone():
                raise DomainError("INVALID_STATE", "This case already has a human-recorded decision.", 409)
            connection.execute(
                "UPDATE pending_drafts SET status = 'CANCELED' WHERE session_hash = ? AND case_id = ? AND status = 'PENDING'",
                (session.session_hash, case_id),
            )
            connection.execute(
                """
                INSERT INTO pending_drafts
                (draft_nonce_hash, session_hash, session_generation, case_id, case_version,
                 evidence_digest, proposal_digest, action, status, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'CONTROLLED_RESAMPLE', 'PENDING', ?, ?)
                """,
                (
                    nonce_hash,
                    session.session_hash,
                    session.generation,
                    case_id,
                    case["case_version"],
                    case["evidence_digest"],
                    digest(proposal),
                    payload["expires_at"],
                    now.isoformat(),
                ),
            )
        return {
            "report_id": report_id,
            "run_id": run_id,
            "case_id": case_id,
            "action": "controlled_resample",
            "agent_proposal": proposal,
            "evidence_summary": case["reason"],
            "missing_evidence": case["evidence"]["missing_evidence"],
            "limitation": case["evidence"]["limitation"],
            "requires_user_confirmation": True,
            "capability": sign_capability(payload, self.settings.signing_key),
        }

    def cancel_draft(self, session: SessionContext, case_id: str, capability: str) -> dict[str, Any]:
        payload = self._verified_payload(session, case_id, capability)
        nonce_hash = hashlib.sha256(payload["nonce"].encode("utf-8")).hexdigest()
        with self.database.immediate_transaction() as connection:
            self._require_current_session(connection, session)
            draft = connection.execute(
                "SELECT status FROM pending_drafts WHERE draft_nonce_hash = ? AND session_hash = ?",
                (nonce_hash, session.session_hash),
            ).fetchone()
            if draft is None:
                raise DomainError("NOT_FOUND", "The pending draft no longer exists.", 404)
            if draft["status"] == "CONSUMED":
                raise DomainError("INVALID_STATE", "The draft has already been recorded.", 409)
            if draft["status"] == "CANCELED":
                raise DomainError("DRAFT_STALE", "The draft has already been canceled.", 409)
            connection.execute(
                "UPDATE pending_drafts SET status = 'CANCELED' WHERE draft_nonce_hash = ?",
                (nonce_hash,),
            )
        return {"case_id": case_id, "canceled": True, "decision_recorded": False}

    def approve_draft(
        self,
        session: SessionContext,
        case_id: str,
        capability: str,
        agent_proposal: str,
        human_decision: str,
    ) -> dict[str, Any]:
        payload = self._verified_payload(session, case_id, capability)
        if digest(agent_proposal) != payload["proposal_digest"]:
            raise DomainError("DRAFT_STALE", "The original agent proposal no longer matches the draft.", 409)
        nonce_hash = hashlib.sha256(payload["nonce"].encode("utf-8")).hexdigest()
        request_digest = digest(
            {
                "nonce_hash": nonce_hash,
                "agent_proposal": agent_proposal,
                "human_decision": human_decision,
                "action": "CONTROLLED_RESAMPLE",
            }
        )
        with self.database.immediate_transaction() as connection:
            self._require_current_session(connection, session)
            existing = connection.execute(
                """
                SELECT decision.*, case_data.report_id, case_data.run_id, case_data.evidence_json,
                       run_data.engine_version, run_data.methodology_version
                FROM case_decisions AS decision
                JOIN review_cases AS case_data ON case_data.case_id = decision.case_id
                JOIN analysis_runs AS run_data ON run_data.run_id = case_data.run_id
                WHERE decision.session_hash = ? AND decision.draft_nonce_hash = ?
                """,
                (session.session_hash, nonce_hash),
            ).fetchone()
            if existing is not None:
                if existing["request_digest"] != request_digest:
                    raise DomainError("DRAFT_STALE", "The draft was already used with different wording.", 409)
                return self._receipt_from_row(existing)
            draft = connection.execute(
                "SELECT * FROM pending_drafts WHERE draft_nonce_hash = ? AND session_hash = ?",
                (nonce_hash, session.session_hash),
            ).fetchone()
            if draft is None or draft["status"] != "PENDING":
                raise DomainError("DRAFT_STALE", "The draft was canceled, consumed, or is no longer current.", 409)
            case_row = connection.execute(
                "SELECT * FROM review_cases WHERE case_id = ?",
                (case_id,),
            ).fetchone()
            run_row = connection.execute(
                "SELECT * FROM analysis_runs WHERE run_id = ?",
                (payload["run_id"],),
            ).fetchone()
            if case_row is None or run_row is None:
                raise DomainError("DRAFT_STALE", "The case or screening run no longer exists.", 409)
            if (
                draft["session_generation"] != payload["session_generation"]
                or draft["case_version"] != payload["case_version"]
                or draft["evidence_digest"] != payload["evidence_digest"]
                or draft["proposal_digest"] != payload["proposal_digest"]
                or draft["action"] != payload["action"]
                or case_row["run_id"] != payload["run_id"]
                or case_row["report_id"] != payload["report_id"]
                or run_row["report_id"] != payload["report_id"]
                or not self._run_is_current(run_row)
                or case_row["case_version"] != payload["case_version"]
                or case_row["evidence_digest"] != payload["evidence_digest"]
            ):
                raise DomainError("DRAFT_STALE", "The case evidence changed. Refresh before approval.", 409)
            if connection.execute(
                "SELECT 1 FROM case_decisions WHERE session_hash = ? AND case_id = ?",
                (session.session_hash, case_id),
            ).fetchone():
                raise DomainError("INVALID_STATE", "This case already has a human-recorded decision.", 409)
            decision_id = f"decision_{digest({'session': session.session_hash, 'case': case_id, 'nonce': nonce_hash})[:20]}"
            receipt_id = f"receipt_{digest({'decision': decision_id})[:20]}"
            connection.execute(
                """
                INSERT INTO case_decisions
                (decision_id, receipt_id, session_hash, session_generation, case_id, case_version,
                 report_hash, run_hash, evidence_digest, action, agent_proposal, human_decision,
                 approval_source, actor_authenticated, draft_nonce_hash, request_digest, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'CONTROLLED_RESAMPLE', ?, ?,
                        'BROWSER_CONFIRMATION', 0, ?, ?, ?)
                """,
                (
                    decision_id,
                    receipt_id,
                    session.session_hash,
                    session.generation,
                    case_id,
                    case_row["case_version"],
                    run_row["report_hash"],
                    run_row["run_hash"],
                    case_row["evidence_digest"],
                    agent_proposal,
                    human_decision,
                    nonce_hash,
                    request_digest,
                    utc_now(),
                ),
            )
            connection.execute(
                "UPDATE pending_drafts SET status = 'CONSUMED' WHERE draft_nonce_hash = ?",
                (nonce_hash,),
            )
            row = connection.execute(
                """
                SELECT decision.*, case_data.report_id, case_data.run_id, case_data.evidence_json,
                       run_data.engine_version, run_data.methodology_version
                FROM case_decisions AS decision
                JOIN review_cases AS case_data ON case_data.case_id = decision.case_id
                JOIN analysis_runs AS run_data ON run_data.run_id = case_data.run_id
                WHERE decision.decision_id = ?
                """,
                (decision_id,),
            ).fetchone()
        return self._receipt_from_row(row)

    def receipt(self, session: SessionContext, report_id: str, run_id: str, case_id: str) -> dict[str, Any]:
        self._require_case(report_id, run_id, case_id)
        receipt = self._receipt_for_case(session.session_hash, case_id)
        if receipt is None:
            raise DomainError("NO_RECEIPT", "No human-recorded decision exists for this case.", 404)
        return receipt

    def _verified_payload(self, session: SessionContext, case_id: str, capability: str) -> dict[str, Any]:
        try:
            payload = verify_capability(capability, self.settings.signing_key)
        except CapabilityError as error:
            raise DomainError("DRAFT_STALE", str(error), 409) from error
        if (
            payload.get("session_hash") != session.session_hash
            or payload.get("session_generation") != session.generation
            or payload.get("case_id") != case_id
        ):
            raise DomainError("DRAFT_STALE", "The draft belongs to a different session or case.", 409)
        return payload

    @staticmethod
    def _require_current_session(connection: sqlite3.Connection, session: SessionContext) -> None:
        current = connection.execute(
            "SELECT 1 FROM sessions WHERE session_hash = ? AND generation = ? AND revoked = 0 AND expires_at > ?",
            (session.session_hash, session.generation, utc_now()),
        ).fetchone()
        if current is None:
            raise DomainError("STALE_CONTEXT", "The browser session changed. Refresh before continuing.", 409)

    def _require_run(self, report_id: str, run_id: str) -> sqlite3.Row:
        with self.database.connection() as connection:
            run = connection.execute(
                "SELECT * FROM analysis_runs WHERE report_id = ? AND run_id = ?",
                (report_id, run_id),
            ).fetchone()
        if run is None:
            raise DomainError("NOT_FOUND", "The requested screening run does not exist.", 404)
        return run

    def _run_is_current(self, run: sqlite3.Row) -> bool:
        try:
            report = self.fixture.report(run["report_id"])
        except KeyError:
            return False
        return (
            run["report_hash"] == report["report_hash"]
            and run["engine_version"] == self.fixture.manifest["engine_version"]
            and run["methodology_version"] == self.fixture.manifest["methodology_version"]
        )

    def _require_case(self, report_id: str, run_id: str, case_id: str) -> dict[str, Any]:
        self._require_run(report_id, run_id)
        with self.database.connection() as connection:
            row = connection.execute(
                "SELECT evidence_json FROM review_cases WHERE report_id = ? AND run_id = ? AND case_id = ?",
                (report_id, run_id, case_id),
            ).fetchone()
        if row is None:
            raise DomainError("NOT_FOUND", "The requested review case does not exist.", 404)
        return json.loads(row["evidence_json"])

    def _receipt_for_case(self, hashed_session: str, case_id: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                """
                SELECT decision.*, case_data.report_id, case_data.run_id, case_data.evidence_json,
                       run_data.engine_version, run_data.methodology_version
                FROM case_decisions AS decision
                JOIN review_cases AS case_data ON case_data.case_id = decision.case_id
                JOIN analysis_runs AS run_data ON run_data.run_id = case_data.run_id
                WHERE decision.session_hash = ? AND decision.case_id = ?
                """,
                (hashed_session, case_id),
            ).fetchone()
        return self._receipt_from_row(row) if row else None

    def _receipt_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        case = json.loads(row["evidence_json"])
        return {
            "receipt_id": row["receipt_id"],
            "decision_id": row["decision_id"],
            "case_id": row["case_id"],
            "case_version": row["case_version"],
            "evidence_version": case["evidence_version"],
            "report_id": row["report_id"],
            "run_id": row["run_id"],
            "period": case["period"],
            "engine_version": row["engine_version"],
            "methodology_version": row["methodology_version"],
            "rule_ids": case["evidence"]["rule_ids"],
            "action": "controlled_resample",
            "agent_proposal": row["agent_proposal"],
            "human_decision": row["human_decision"],
            "approval_source": row["approval_source"],
            "actor_authenticated": False,
            "report_hash": row["report_hash"],
            "run_hash": row["run_hash"],
            "evidence_digest": row["evidence_digest"],
            "recorded_at": row["created_at"],
            "limitation": analysis_notice(),
        }


def analysis_notice() -> str:
    return "Screening evidence supports human review; it is not laboratory confirmation or proof of safety."
