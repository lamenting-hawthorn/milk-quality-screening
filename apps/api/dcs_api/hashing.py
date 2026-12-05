"""Tamper-evident hash chain over collection records (per device).

record_hash = SHA256(prev_hash | canonical_json(fields))

The chain is built by the server in order of acceptance (chain_index). verify_chain() detects
*post-ingest* mid-chain edits, deletions and re-ordering. Its limits:
  - deleting the tail of the chain (the newest records) is NOT detectable unless the head hash is
    anchored somewhere the database owner cannot rewrite;
  - anyone with database write access can recompute every hash after an edit, so this is not
    protection against a privileged attacker;
  - it does not prove the device did not alter data before upload.
TODO(prod): device-side signing (per-device keypair) and periodic anchoring of the chain head to an
external timestamp/WORM store."""
from __future__ import annotations

import hashlib
import json
from datetime import timezone

GENESIS = "0" * 64


def _f(x: float | None) -> str | None:
    return None if x is None else f"{x:.2f}"


def canonical_fields(r) -> dict:  # r: CollectionRecord-like
    return {
        "id": r.id,
        "device_id": r.device_id,
        "society_id": r.society_id,
        "device_seq": r.device_seq,
        "farmer_code": r.farmer_code,
        "shift": r.shift,
        "collected_at": r.collected_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "quantity_l": _f(r.quantity_l),
        "fat_pct": _f(r.fat_pct),
        "snf_pct": _f(r.snf_pct),
        "clr": _f(r.clr),
        "amount_inr": _f(r.amount_inr),
        "source": r.source,
    }


def _digest(prefix: str, fields: dict) -> str:
    canon = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256((prefix + "|" + canon).encode()).hexdigest()


def payload_digest(r) -> str:
    """Digest of the client-supplied content, used for idempotency/conflict detection."""
    return _digest("payload", canonical_fields(r))


def record_hash(prev_hash: str, r) -> str:
    return _digest(prev_hash, canonical_fields(r))


def verify_chain(records: list) -> dict:
    """records must be ordered by chain_index. Returns a report; never raises."""
    prev = GENESIS
    problems: list[dict] = []
    for i, r in enumerate(records):
        if r.chain_index != i:
            problems.append({"chain_index": r.chain_index, "id": r.id, "problem": "index_gap_or_reorder"})
        if r.prev_hash != prev:
            problems.append({"chain_index": r.chain_index, "id": r.id, "problem": "prev_hash_mismatch"})
        expected = record_hash(r.prev_hash, r)
        if expected != r.record_hash:
            problems.append({"chain_index": r.chain_index, "id": r.id, "problem": "record_hash_mismatch"})
        prev = r.record_hash
    seqs = sorted(r.device_seq for r in records)
    missing = []
    if seqs:
        have = set(seqs)
        missing = [s for s in range(seqs[0], seqs[-1] + 1) if s not in have]
    return {
        "ok": not problems,
        "records": len(records),
        "head_hash": prev,
        "problems": problems,
        # Gaps in the device's own sequence = records not yet synced (or withheld).
        "missing_device_seqs": missing,
    }
