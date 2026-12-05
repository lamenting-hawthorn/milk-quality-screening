"""Audit log: one record per decision with backend, model version, inputs hash, answers and probabilities.

Records are hash-chained (each carries the previous record's hash), so edits and deletions in the middle of the file
are detectable with ``verify_chain``. As in the API's own log, this is tamper-*evidence* only: someone with write access
can recompute the chain, and tail truncation needs external anchoring. The log stores a hash of the model input, never
the input itself, and only pseudonymous case references, so it contains no farmer identifiers or message text.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterable, Protocol

GENESIS = "0" * 64


class AuditSink(Protocol):
    def write(self, record: dict[str, Any]) -> None: ...


class MemoryAuditSink:
    def __init__(self):
        self.records: list[dict[str, Any]] = []

    def write(self, record: dict[str, Any]) -> None:
        self.records.append(record)


class JsonlAuditSink:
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


def _digest(record: dict[str, Any]) -> str:
    body = {k: v for k, v in record.items() if k != "record_hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class AuditLog:
    def __init__(self, sink: AuditSink | None = None, prev_hash: str = GENESIS):
        self.sink = sink or MemoryAuditSink()
        self._prev = prev_hash
        self._lock = threading.Lock()
        if isinstance(self.sink, JsonlAuditSink):
            existing = self.sink.read()
            if existing:
                self._prev = existing[-1]["record_hash"]

    def record(self, **fields: Any) -> dict[str, Any]:
        with self._lock:
            rec = {"audit_id": uuid.uuid4().hex, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields,
                   "prev_hash": self._prev}
            rec["record_hash"] = _digest(rec)
            self.sink.write(rec)
            self._prev = rec["record_hash"]
            return rec


def verify_chain(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    prev, n = None, 0
    for n, rec in enumerate(records, 1):  # noqa: B007
        if _digest(rec) != rec.get("record_hash"):
            return {"ok": False, "checked": n, "broken_at": n, "reason": "record content changed"}
        if prev is not None and rec.get("prev_hash") != prev:
            return {"ok": False, "checked": n, "broken_at": n, "reason": "chain link missing (deleted or reordered)"}
        prev = rec["record_hash"]
    return {"ok": True, "checked": n}
