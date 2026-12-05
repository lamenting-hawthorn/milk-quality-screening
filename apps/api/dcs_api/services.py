"""Ingest + alert generation."""
from __future__ import annotations

import logging
from datetime import timedelta
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import hashing
from .models import Alert, CollectionRecord, Device, Farmer, Society
from .schemas import CollectionIn
from .scoring import RecordView, Scorer
from .security import Principal, scoped

HISTORY_LIMIT = 30


def view(r: CollectionRecord) -> RecordView:
    return RecordView(
        r.id, r.farmer_code, r.shift, r.collected_at, r.quantity_l, r.fat_pct, r.snf_pct, r.clr,
        society_id=r.society_id, day=r.day,
    )


def ingest_batch(db: Session, p: Principal, raw_records: list[dict], scorer: Scorer, decision=None) -> dict:
    assert p.device_id and p.society_id
    society = db.get(Society, p.society_id)
    tz = ZoneInfo(society.timezone)

    results: dict[str, dict] = {}
    valid: list[CollectionIn] = []
    for i, raw in enumerate(raw_records):
        rid = str(raw.get("id", f"#{i}")) if isinstance(raw, dict) else f"#{i}"
        try:
            valid.append(CollectionIn.model_validate(raw))
        except ValidationError as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
            results[rid] = {"id": rid, "status": "rejected", "error": msg}
        except Exception as e:  # noqa: BLE001
            results[rid] = {"id": rid, "status": "rejected", "error": str(e)}

    # Late / out-of-order sync: process in the device's own order, not arrival order.
    valid.sort(key=lambda r: (r.device_seq, r.collected_at))

    # Serialise chain appends per device (row lock on Postgres; SQLite is single-writer).
    db.scalar(select(Device).where(Device.id == p.device_id).with_for_update())
    last = db.scalar(
        select(CollectionRecord).where(CollectionRecord.device_id == p.device_id)
        .order_by(CollectionRecord.chain_index.desc()).limit(1)
    )
    next_index = 0 if last is None else last.chain_index + 1
    prev_hash = hashing.GENESIS if last is None else last.record_hash

    farmers = {f.code: f for f in db.scalars(select(Farmer).where(Farmer.society_id == p.society_id))}
    created: list[CollectionRecord] = []
    seen_in_batch: set[str] = set()

    for item in valid:
        rec = CollectionRecord(
            id=item.id, union_id=p.union_id, society_id=p.society_id, device_id=p.device_id,
            farmer_code=item.farmer_code, shift=item.shift, collected_at=item.collected_at,
            device_seq=item.device_seq, quantity_l=item.quantity_l, fat_pct=item.fat_pct,
            snf_pct=item.snf_pct, clr=item.clr, amount_inr=item.amount_inr, source=item.source,
        )
        digest = hashing.payload_digest(rec)
        if item.id in seen_in_batch:
            results[item.id] = {"id": item.id, "status": "duplicate"}
            continue
        seen_in_batch.add(item.id)

        existing = db.get(CollectionRecord, item.id)
        if existing is not None:
            mine = (existing.union_id, existing.society_id, existing.device_id) == (p.union_id, p.society_id, p.device_id)
            if not mine:
                results[item.id] = {"id": item.id, "status": "rejected", "error": "id_unavailable"}
            elif existing.payload_digest == digest:
                results[item.id] = {"id": item.id, "status": "duplicate", "chain_index": existing.chain_index}
            else:
                results[item.id] = {"id": item.id, "status": "conflict",
                                    "error": "record id already stored with different content"}
            continue
        if db.scalar(select(CollectionRecord.id).where(
                CollectionRecord.device_id == p.device_id, CollectionRecord.device_seq == item.device_seq)):
            results[item.id] = {"id": item.id, "status": "rejected", "error": "device_seq already used"}
            continue
        farmer = farmers.get(item.farmer_code)
        if farmer is None or not farmer.active:
            # Transient: the farmer may simply not have reached this device yet. Clients retry
            # after their next farmer-list pull (`retryable`).
            results[item.id] = {"id": item.id, "status": "rejected", "error": "unknown_farmer", "retryable": True}
            continue

        rec.farmer_id = farmer.id
        rec.day = item.collected_at.astimezone(tz).date()
        rec.payload_digest = digest
        rec.chain_index = next_index
        rec.prev_hash = prev_hash
        rec.record_hash = hashing.record_hash(prev_hash, rec)
        db.add(rec)
        db.flush()
        prev_hash, next_index = rec.record_hash, next_index + 1
        created.append(rec)
        results[item.id] = {"id": item.id, "status": "created", "chain_index": rec.chain_index,
                            "record_hash": rec.record_hash}

    summary: dict = {}
    alerts = generate_alerts(db, p, created, scorer, decision, summary)
    for r in created:
        results[r.id]["alerts"] = alerts.get(r.id, 0)
    return {"results": list(results.values()), "created": len(created),
            "alerts_created": sum(alerts.values()), "decision": summary or None}


def _society_history(db: Session, p: Principal, rec: CollectionRecord, lookback_days: int) -> list[RecordView]:
    rows = db.scalars(scoped(
        select(CollectionRecord).where(
            CollectionRecord.society_id == rec.society_id,
            CollectionRecord.day <= rec.day,
            CollectionRecord.day >= rec.day - timedelta(days=lookback_days),
        ).order_by(CollectionRecord.day, CollectionRecord.collected_at),
        CollectionRecord, p)).all()
    return [view(r) for r in rows]


def generate_alerts(db: Session, p: Principal, records: list[CollectionRecord], scorer: Scorer,
                    decision=None, summary: dict | None = None) -> dict[str, int]:
    """Score new records and store alerts. ``decision`` (dcs_api.decision.DecisionHook) annotates those alerts."""
    out: dict[str, int] = {}
    created_alerts: list[tuple[Alert, CollectionRecord]] = []
    needs_society = bool(getattr(scorer, "needs_society_history", False))
    lookback = int(getattr(scorer, "society_lookback_days", 60))
    society_cache: dict[tuple, list[RecordView]] = {}  # one query per society-day, shared by that day's records
    for rec in records:
        hist_rows = db.scalars(scoped(
            select(CollectionRecord).where(
                CollectionRecord.farmer_id == rec.farmer_id,
                CollectionRecord.shift == rec.shift,
                CollectionRecord.collected_at < rec.collected_at,
                CollectionRecord.id != rec.id,
            ).order_by(CollectionRecord.collected_at.desc()).limit(HISTORY_LIMIT),
            CollectionRecord, p)).all()
        history = [view(h) for h in reversed(hist_rows)]
        kwargs = {}
        if needs_society:
            key = (rec.society_id, rec.day)
            if key not in society_cache:
                society_cache[key] = _society_history(db, p, rec, lookback)
            kwargs["society_history"] = society_cache[key]  # includes this record and same-day peers
        for sig in scorer.score(view(rec), history, **kwargs):
            alert = Alert(
                union_id=rec.union_id, society_id=rec.society_id, farmer_id=rec.farmer_id,
                record_id=rec.id, day=rec.day, shift=rec.shift, kind=sig.kind, severity=sig.severity,
                score=sig.score, message=sig.message, details=sig.details,
                scorer=scorer.name, scorer_version=scorer.version,
            )
            db.add(alert)
            created_alerts.append((alert, rec))
            out[rec.id] = out.get(rec.id, 0) + 1
    if decision is not None and created_alerts:
        try:
            result = decision.annotate(created_alerts, db.info.setdefault("decision_audit_pending", []))
        except Exception:  # noqa: BLE001 - the layer is advisory; ingest must never fail because of it
            logging.getLogger(__name__).exception("decision layer failed; alerts stored without annotation")
            result = {"annotated": 0, "error": True}
        if summary is not None:
            summary.update(result)
    db.flush()
    return out
