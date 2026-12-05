"""Audit log: one record per decision with backend, model version, inputs hash, answers and probabilities.

Records are hash-chained (each carries the previous record's hash), so edits and deletions in the middle of the file
are detectable with ``verify_chain``. The JSONL sink takes an exclusive ``flock`` and re-reads the tail hash under the lock
before appending, so several processes (API workers, CLI runs) can share one file without forking the chain (POSIX only;
on Windows use one writer process). As in the API's own log, this is tamper-*evidence* only: someone with write access
can recompute the chain, and tail truncation needs external anchoring. The log stores a hash of the model input, never
the input itself, and only pseudonymous case references, so it contains no farmer identifiers or message text.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol

GENESIS = "0" * 64


class AuditSink(Protocol):
    def write(self, record: dict[str, Any]) -> None: ...


class MemoryAuditSink:
    def __init__(self):
        self.records: list[dict[str, Any]] = []

    def write(self, record: dict[str, Any]) -> None:
        self.records.append(record)


try:  # POSIX advisory locks: serialise appenders across processes (gunicorn/uvicorn workers, CLI runs)
    import fcntl
except ImportError:  # pragma: no cover - Windows: single-process use only
    fcntl = None  # type: ignore[assignment]


def _digest(record: dict[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k != "record_hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class JsonlAuditSink:
    """Append-only JSON-lines file. ``append_chained`` is safe across processes: it takes an exclusive ``flock``, re-reads
    the tail hash under the lock and only then builds and appends the record, so two writers can never fork the chain."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, record: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    @staticmethod
    def _tail_hash(fh) -> str:
        """Hash of the last complete record in the open binary file (GENESIS when empty)."""
        size = fh.seek(0, 2)
        chunk = 8192
        while True:
            start = max(0, size - chunk)
            fh.seek(start)
            lines = [ln for ln in fh.read(size - start).split(b"\n") if ln.strip()]
            if len(lines) >= 2 or start == 0:
                break
            chunk *= 4
        if not lines:
            return GENESIS
        return json.loads(lines[-1].decode("utf-8"))["record_hash"]

    def append_chained(self, build: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
        with self.path.open("a+b") as fh:
            if fcntl is not None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                rec = build(self._tail_hash(fh))
                fh.seek(0, 2)
                fh.write((json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
                fh.flush()
                os.fsync(fh.fileno())
                return rec
            finally:
                if fcntl is not None:
                    fcntl.flock(fh, fcntl.LOCK_UN)


class AuditLog:
    def __init__(self, sink: AuditSink | None = None, prev_hash: str = GENESIS):
        self.sink = sink or MemoryAuditSink()
        self._prev = prev_hash
        self._lock = threading.Lock()
        if isinstance(self.sink, JsonlAuditSink):
            existing = self.sink.read()
            if existing:
                self._prev = existing[-1]["record_hash"]

    @staticmethod
    def prepare(**fields: Any) -> dict[str, Any]:
        """A not-yet-written record (id and decision time fixed). Written later with :meth:`write_prepared`."""
        return {"audit_id": uuid.uuid4().hex, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields}

    def write_prepared(self, prepared: dict[str, Any], **extra: Any) -> dict[str, Any]:
        """Chain and append a prepared record, with ``extra`` fields (for example ``transaction="committed"``)."""
        base = {**prepared, **extra}

        def build(prev: str) -> dict[str, Any]:
            rec = {**base, "prev_hash": prev}
            rec["record_hash"] = _digest(rec)
            return rec

        with self._lock:
            if isinstance(self.sink, JsonlAuditSink):
                rec = self.sink.append_chained(build)  # tail hash re-read under the file lock
            else:
                rec = build(self._prev)
                self.sink.write(rec)
            self._prev = rec["record_hash"]
            return rec

    def record(self, **fields: Any) -> dict[str, Any]:
        return self.write_prepared(self.prepare(**fields))


def verify_chain(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    prev, n = None, 0
    for n, rec in enumerate(records, 1):  # noqa: B007
        if _digest(rec) != rec.get("record_hash"):
            return {"ok": False, "checked": n, "broken_at": n, "reason": "record content changed"}
        if prev is not None and rec.get("prev_hash") != prev:
            return {"ok": False, "checked": n, "broken_at": n, "reason": "chain link missing (deleted or reordered)"}
        prev = rec["record_hash"]
    return {"ok": True, "checked": n}
