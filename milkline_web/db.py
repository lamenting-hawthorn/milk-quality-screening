"""Small SQLite boundary for MilkLine's anonymous synthetic demonstration."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1
REQUIRED_TABLES = {
    "schema_meta",
    "sessions",
    "analysis_runs",
    "review_cases",
    "pending_drafts",
    "case_decisions",
}
REQUIRED_COLUMNS = {
    "schema_meta": {"version", "applied_at"},
    "sessions": {"session_hash", "generation", "revoked", "expires_at"},
    "analysis_runs": {"run_id", "report_id", "report_hash", "run_hash"},
    "review_cases": {"case_id", "run_id", "evidence_digest"},
    "pending_drafts": {"draft_nonce_hash", "session_hash", "status", "expires_at"},
    "case_decisions": {"decision_id", "receipt_id", "session_hash", "request_digest"},
}
REQUIRED_UNIQUE_COLUMNS = {
    "analysis_runs": {
        ("run_hash",),
        ("report_id", "report_hash", "engine_version", "methodology_version"),
    },
    "pending_drafts": {("draft_nonce_hash",)},
    "case_decisions": {
        ("receipt_id",),
        ("session_hash", "case_id"),
        ("session_hash", "draft_nonce_hash"),
    },
}
MIGRATION_1 = """
CREATE TABLE sessions (
    session_hash TEXT PRIMARY KEY,
    generation INTEGER NOT NULL DEFAULT 1,
    revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0, 1)),
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE analysis_runs (
    run_id TEXT PRIMARY KEY,
    report_id TEXT NOT NULL,
    report_hash TEXT NOT NULL,
    validation_version TEXT NOT NULL,
    run_hash TEXT NOT NULL UNIQUE,
    engine_version TEXT NOT NULL,
    methodology_version TEXT NOT NULL,
    rows_reviewed INTEGER NOT NULL,
    bundle_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(report_id, report_hash, engine_version, methodology_version)
);
CREATE TABLE review_cases (
    case_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES analysis_runs(run_id),
    report_id TEXT NOT NULL,
    case_version INTEGER NOT NULL DEFAULT 1,
    society_id TEXT NOT NULL,
    period TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    rule_ids_json TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    evidence_digest TEXT NOT NULL
);
CREATE TABLE pending_drafts (
    draft_nonce_hash TEXT PRIMARY KEY,
    session_hash TEXT NOT NULL REFERENCES sessions(session_hash),
    session_generation INTEGER NOT NULL,
    case_id TEXT NOT NULL REFERENCES review_cases(case_id),
    case_version INTEGER NOT NULL,
    evidence_digest TEXT NOT NULL,
    proposal_digest TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action = 'CONTROLLED_RESAMPLE'),
    status TEXT NOT NULL CHECK(status IN ('PENDING', 'CANCELED', 'CONSUMED')),
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE case_decisions (
    decision_id TEXT PRIMARY KEY,
    receipt_id TEXT NOT NULL UNIQUE,
    session_hash TEXT NOT NULL REFERENCES sessions(session_hash),
    session_generation INTEGER NOT NULL,
    case_id TEXT NOT NULL REFERENCES review_cases(case_id),
    case_version INTEGER NOT NULL,
    report_hash TEXT NOT NULL,
    run_hash TEXT NOT NULL,
    evidence_digest TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action = 'CONTROLLED_RESAMPLE'),
    agent_proposal TEXT NOT NULL,
    human_decision TEXT NOT NULL,
    approval_source TEXT NOT NULL CHECK(approval_source = 'BROWSER_CONFIRMATION'),
    actor_authenticated INTEGER NOT NULL DEFAULT 0 CHECK(actor_authenticated = 0),
    draft_nonce_hash TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(session_hash, case_id),
    UNIQUE(session_hash, draft_nonce_hash)
);
"""


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_meta (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            current_version = connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_meta").fetchone()[0]
            if current_version > SCHEMA_VERSION:
                raise RuntimeError("The database schema is newer than this MilkLine build.")
            if current_version < 1:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    for statement in MIGRATION_1.split(";"):
                        if statement.strip():
                            connection.execute(statement)
                    connection.execute("INSERT INTO schema_meta(version, applied_at) VALUES (1, ?)", (utc_now(),))
                except BaseException:
                    connection.rollback()
                    raise
                else:
                    connection.commit()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=5, isolation_level=None, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def immediate_transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
            except BaseException:
                connection.rollback()
                raise
            else:
                connection.commit()

    def create_session(self, hashed_session: str, generation: int = 1) -> sqlite3.Row:
        now = datetime.now(UTC)
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO sessions VALUES (?, ?, 0, ?, ?, ?)",
                (hashed_session, generation, now.isoformat(), now.isoformat(), (now + timedelta(hours=8)).isoformat()),
            )
        session = self.get_session(hashed_session)
        if session is None:
            raise RuntimeError("Failed to create session.")
        return session

    def get_session(self, hashed_session: str) -> sqlite3.Row | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM sessions WHERE session_hash = ? AND revoked = 0 AND expires_at > ?",
                (hashed_session, utc_now()),
            ).fetchone()
        return row

    def touch_session(self, hashed_session: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE session_hash = ? AND revoked = 0",
                (utc_now(), hashed_session),
            )

    def prune_expired_sessions(self, limit: int = 100) -> int:
        with self.immediate_transaction() as connection:
            expired = [
                row["session_hash"]
                for row in connection.execute(
                    "SELECT session_hash FROM sessions WHERE expires_at <= ? ORDER BY expires_at LIMIT ?",
                    (utc_now(), limit),
                ).fetchall()
            ]
            for hashed_session in expired:
                connection.execute("DELETE FROM case_decisions WHERE session_hash = ?", (hashed_session,))
                connection.execute("DELETE FROM pending_drafts WHERE session_hash = ?", (hashed_session,))
                connection.execute("DELETE FROM sessions WHERE session_hash = ?", (hashed_session,))
        return len(expired)

    def reset_session(self, old_hash: str, old_generation: int, new_hash: str, new_generation: int) -> bool:
        now = datetime.now(UTC)
        with self.immediate_transaction() as connection:
            current = connection.execute(
                "SELECT generation, revoked FROM sessions WHERE session_hash = ?",
                (old_hash,),
            ).fetchone()
            if current is None or current["revoked"] or current["generation"] != old_generation:
                return False
            connection.execute("DELETE FROM case_decisions WHERE session_hash = ?", (old_hash,))
            connection.execute("DELETE FROM pending_drafts WHERE session_hash = ?", (old_hash,))
            connection.execute("UPDATE sessions SET revoked = 1, last_seen_at = ? WHERE session_hash = ?", (now.isoformat(), old_hash))
            connection.execute(
                "INSERT INTO sessions VALUES (?, ?, 0, ?, ?, ?)",
                (new_hash, new_generation, now.isoformat(), now.isoformat(), (now + timedelta(hours=8)).isoformat()),
            )
        return True

    def health(self) -> bool:
        try:
            with self.connection() as connection:
                schema = connection.execute("SELECT MAX(version) FROM schema_meta").fetchone()[0]
                database_ok = connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                tables = {
                    row["name"]
                    for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
                }
                columns_ok = all(
                    required.issubset(
                        {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
                    )
                    for table, required in REQUIRED_COLUMNS.items()
                )
                unique_ok = all(
                    required.issubset(
                        {
                            tuple(
                                row["name"]
                                for row in connection.execute(
                                    "SELECT name FROM pragma_index_info(?) ORDER BY seqno",
                                    (index["name"],),
                                ).fetchall()
                            )
                            for index in connection.execute(
                                'SELECT name FROM pragma_index_list(?) WHERE "unique" = 1',
                                (table,),
                            ).fetchall()
                        }
                    )
                    for table, required in REQUIRED_UNIQUE_COLUMNS.items()
                )
                pragmas_ok = (
                    connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
                    and connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
                )
            return (
                schema == SCHEMA_VERSION
                and database_ok
                and pragmas_ok
                and REQUIRED_TABLES.issubset(tables)
                and columns_ok
                and unique_ok
            )
        except sqlite3.Error:
            return False
