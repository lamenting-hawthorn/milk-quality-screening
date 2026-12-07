"""Read-only numbers for the console: overview, societies and devices. Every query is tenant scoped."""
from __future__ import annotations

import statistics
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import hashing
from .models import Alert, CollectionRecord, Device, Farmer, Society
from .out_schemas import (
    AttentionItem,
    CountBy,
    DayCases,
    DeviceChain,
    DeviceOut,
    LabConfirmation,
    OverviewOut,
    SocietyOut,
)
from .security import Principal, scoped

BASELINE_DAYS = 60  # the window before the reporting window that gives a society its own baseline
MIN_BASELINE_READINGS = 200
INFER_WINDOW_DAYS = 60
ACTIVE = ("open", "acknowledged", "retest_pending", "lab_pending")
STATUS_ORDER = ("open", "acknowledged", "retest_pending", "lab_pending", "resolved")


def priority_of(a: Alert) -> int:
    """Same rule as the console: the decision layer value wins, otherwise the severity decides."""
    d = (a.details or {}).get("decision_layer")
    if isinstance(d, dict) and isinstance(d.get("priority"), int):
        return d["priority"]
    return 4 if a.severity == "review" else 3 if a.severity == "watch" else 2


def is_escalated(a: Alert) -> bool:
    d = (a.details or {}).get("decision_layer")
    return isinstance(d, dict) and d.get("escalate_to_human") is True


def needs_attention(a: Alert) -> bool:
    return a.status in ACTIVE and (is_escalated(a) or priority_of(a) >= 4) and a.status != "lab_pending"


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def overview(db: Session, p: Principal, days: int, as_of: date, names: dict[str, str]) -> OverviewOut:
    since = as_of - timedelta(days=days - 1)
    alerts = list(db.scalars(scoped(select(Alert).where(Alert.day >= since, Alert.day <= as_of), Alert, p)))
    by_priority = {k: 0 for k in (5, 4, 3, 2, 1)}
    by_status = {s: 0 for s in STATUS_ORDER}
    per_day = {since + timedelta(days=i): [0, 0, 0, 0] for i in range(days)}
    for a in alerts:
        pr = priority_of(a)
        by_priority[pr] = by_priority.get(pr, 0) + 1
        by_status[a.status] = by_status.get(a.status, 0) + 1
        slot = 0 if pr >= 5 else 1 if pr == 4 else 2 if pr == 3 else 3
        per_day[a.day][slot] += 1
    resolved = [a for a in alerts if a.status == "resolved"]
    sampled = [a for a in resolved if a.sample_id]
    confirmed = sum(1 for a in sampled if a.resolution == "confirmed_by_lab")
    hours = [(a.updated_at - a.created_at).total_seconds() / 3600 for a in resolved]
    attention = sorted((a for a in alerts if needs_attention(a)),
                       key=lambda a: (-priority_of(a), not is_escalated(a), -a.score, a.updated_at), reverse=False)
    items = []
    for a in attention[:10]:
        d = (a.details or {}).get("decision_layer")
        conf = d.get("confidence") if isinstance(d, dict) and isinstance(d.get("confidence"), (int, float)) else None
        codes = (a.details or {}).get("reason_codes")
        items.append(AttentionItem(
            id=a.id, society_id=a.society_id, society_name=names.get(a.society_id, ""), priority=priority_of(a),
            status=a.status, escalated=is_escalated(a), kind=a.kind,
            reason_codes=[c for c in codes if isinstance(c, str)] if isinstance(codes, list) else [],
            day=a.day.isoformat(), score=a.score, confidence=conf, updated_at=a.updated_at.isoformat()))
    return OverviewOut(
        days=days, since=since, until=as_of, total_cases=len(alerts),
        active_cases=sum(1 for a in alerts if a.status in ACTIVE),
        needs_attention_count=len(attention),
        escalations=sum(1 for a in alerts if is_escalated(a) and a.status in ACTIVE),
        by_priority=[CountBy(key=str(k), count=v) for k, v in by_priority.items()],
        by_status=[CountBy(key=k, count=v) for k, v in by_status.items()],
        lab_confirmation=LabConfirmation(rate=(confirmed / len(sampled)) if sampled else None,
                                         resolved_with_sample=len(sampled)),
        median_hours_to_resolve=round(statistics.median(hours), 2) if hours else None,
        cases_per_day=[DayCases(day=d.isoformat(), urgent=v[0], high=v[1], medium=v[2], low=v[3])
                       for d, v in per_day.items()],
        needs_attention=items)


def _rate(alerts: int, readings: int) -> float | None:
    return round(alerts / readings * 1000, 2) if readings else None


def societies(db: Session, p: Principal, days: int, as_of: date, infer_class) -> list[SocietyOut]:
    """One row per society of the caller's union. `infer_class(fat_mean, clr_mean)` is the engine's rule."""
    start = as_of - timedelta(days=days - 1)
    base_start = start - timedelta(days=BASELINE_DAYS)
    socs = list(db.scalars(select(Society).where(Society.union_id == p.union_id).order_by(Society.code)))

    def count_by_society(model, day_col, lo, hi):
        rows = db.execute(scoped(select(model.society_id, func.count()).where(day_col >= lo, day_col <= hi)
                                 .group_by(model.society_id), model, p)).all()
        return {sid: n for sid, n in rows}

    readings = count_by_society(CollectionRecord, CollectionRecord.day, start, as_of)
    alerts = count_by_society(Alert, Alert.day, start, as_of)
    base_readings = count_by_society(CollectionRecord, CollectionRecord.day, base_start, start - timedelta(days=1))
    base_alerts = count_by_society(Alert, Alert.day, base_start, start - timedelta(days=1))
    farmers = {sid: n for sid, n in db.execute(scoped(
        select(Farmer.society_id, func.count()).where(Farmer.active.is_(True)).group_by(Farmer.society_id), Farmer, p))}
    last = {sid: ts for sid, ts in db.execute(scoped(
        select(CollectionRecord.society_id, func.max(CollectionRecord.collected_at)).group_by(CollectionRecord.society_id),
        CollectionRecord, p))}
    infer_start = as_of - timedelta(days=INFER_WINDOW_DAYS)
    means = {sid: (f, c) for sid, f, c in db.execute(scoped(
        select(CollectionRecord.society_id, func.avg(CollectionRecord.fat_pct), func.avg(CollectionRecord.clr))
        .where(CollectionRecord.day >= infer_start, CollectionRecord.day <= as_of)
        .group_by(CollectionRecord.society_id), CollectionRecord, p))}
    analysers: dict[str, list[str]] = {}
    for d in db.scalars(scoped(select(Device).order_by(Device.label), Device, p)):
        analysers.setdefault(d.society_id, []).append(d.label)
    out = []
    for s in socs:
        r, a = readings.get(s.id, 0), alerts.get(s.id, 0)
        br, ba = base_readings.get(s.id, 0), base_alerts.get(s.id, 0)
        rate, brate = _rate(a, r), _rate(ba, br)
        klass = source = None
        if s.id in means and means[s.id][0] is not None and means[s.id][1] is not None:
            klass, source = infer_class(means[s.id][0], means[s.id][1]), "inferred_from_records"
        out.append(SocietyOut(
            id=s.id, code=s.code, name=s.name, milk_class=klass, milk_class_source=source,
            analyser_ids=analysers.get(s.id, []), member_farmers=farmers.get(s.id, 0), readings=r, alerts=a,
            alert_rate_per_1000=rate, baseline_readings=br, baseline_alerts=ba, baseline_rate_per_1000=brate,
            rate_vs_baseline=round(rate / brate, 2) if rate is not None and brate else None,
            baseline_status="ok" if br >= MIN_BASELINE_READINGS else "insufficient",
            last_collection_at=_iso(last.get(s.id))))
    return out


def devices(db: Session, p: Principal) -> list[DeviceOut]:
    socs = {s.id: s for s in db.scalars(select(Society).where(Society.union_id == p.union_id))}
    out = []
    for d in db.scalars(scoped(select(Device).order_by(Device.label), Device, p)):
        rows = list(db.scalars(select(CollectionRecord).where(CollectionRecord.device_id == d.id)
                               .order_by(CollectionRecord.chain_index)))
        report = hashing.verify_chain(rows)
        missing = report["missing_device_seqs"]
        soc = socs.get(d.society_id)
        out.append(DeviceOut(
            id=d.id, label=d.label, society_id=d.society_id, society_code=soc.code if soc else "",
            society_name=soc.name if soc else "",
            last_sync=_iso(max((r.received_at for r in rows), default=None)),
            last_collected_at=_iso(max((r.collected_at for r in rows), default=None)),
            records=len(rows), max_device_seq=max((r.device_seq for r in rows), default=None),
            missing_seq_count=len(missing), missing_seqs=missing[:50],
            chain=DeviceChain(ok=report["ok"], records=report["records"], head_hash=report["head_hash"],
                              problem_count=len(report["problems"]))))
    return out


def today_utc() -> date:
    return datetime.now(timezone.utc).date()
