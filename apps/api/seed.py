"""Seed a demo union / societies / farmers / keys and three months of synthetic history with lab reference readings.
All data is synthetic. Prints API keys ONCE (only hashes are stored).

  python seed.py [--db sqlite:///./dcs_dev.db] [--write-env ../dcs-pwa/.env.local]
"""
from __future__ import annotations

import argparse
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dcs_api import services
from dcs_api.db import make_engine
from dcs_api.decision import build_decision_hook
from dcs_api.migrations import migrate
from dcs_api.models import (
    Alert,
    AlertEvent,
    ApiKey,
    CollectionRecord,
    Device,
    Farmer,
    LabResult,
    ReferenceReading,
    Sample,
    Society,
    Union,
)
from dcs_api.scoring import DeviationScorer
from dcs_api.security import Principal, generate_key, hash_key
from sqlalchemy import select
from sqlalchemy.orm import Session

NAMES = [("Ramilaben Patel", "gu"), ("Kanjibhai Desai", "gu"), ("Savitaben Rabari", "gu"), ("Mohan Lal", "hi"),
         ("Geeta Devi", "hi"), ("Bhikhabhai Chaudhari", "gu"), ("Sunita Yadav", "hi"), ("Dahyabhai Parmar", "gu"),
         ("Lalita Ben", "gu"), ("Raju Thakor", "gu"), ("Meena Kumari", "hi"), ("Jayesh Solanki", "en")]


HISTORY_DAYS = 90           # three months of collections
DRIFT_START_DAY = 35        # days before today when the DCS-001 analyser starts to read high
DRIFT_BIAS_FAT = 0.35       # percentage points
REF_FARMERS = (1, 2, 3)     # farmers of DCS-001 that have a lab reference reading each day


def _seed_history(db: Session, union: Union, socs: list[Society]) -> None:
    """Synthetic history, the same on each run. The scorer needs a baseline before it flags a record, so the days
    are ingested in order. A few records deviate (every 6th day for one society), and the DCS-001 analyser drifts
    in the last weeks, which the reference readings show."""
    scorer = DeviationScorer()
    hook = build_decision_hook("rule", None, "seed-salt")
    base = datetime.now(timezone.utc).replace(hour=0, minute=30, second=0, microsecond=0)
    rng = random.Random(7)
    seq = {s.id: 0 for s in socs}
    record_ids: dict[tuple[str, int, int], str] = {}
    lab_key_id = f"seed-lab-{union.id[:8]}"
    for d in range(HISTORY_DAYS, -1, -1):
        for soc_i, soc in enumerate(socs):
            dev = db.scalar(select(Device).where(Device.society_id == soc.id))
            p = Principal("seed", "device", union.id, soc.id, dev.id)
            batch = []
            for farmer_i in range(1, len(NAMES) + 1):
                t = base - timedelta(days=d) + timedelta(minutes=farmer_i * 3 + soc_i)
                fat = rng.gauss(4.2 + farmer_i * 0.03, 0.12)
                snf = rng.gauss(8.5, 0.1)
                clr = rng.gauss(27.5, 0.4)
                deviates = (d == 0 and soc_i == 0 and farmer_i == 4) or (d % 6 == 2 and farmer_i == 3 + soc_i * 5)
                if deviates:  # fat and SNF well below this farmer's norm
                    fat, snf = 2.6, 7.6
                if soc_i == 0 and d <= DRIFT_START_DAY and farmer_i in REF_FARMERS:
                    fat += DRIFT_BIAS_FAT  # the analyser reads high against the lab
                qty = round(rng.uniform(2, 12), 1)
                rid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"seed/{soc.code}/{d}/{farmer_i}"))
                record_ids[(soc.id, d, farmer_i)] = rid
                batch.append({"id": rid, "device_seq": seq[soc.id], "farmer_code": f"{farmer_i:03d}",
                              "shift": "AM", "collected_at": t.isoformat(), "quantity_l": qty,
                              "fat_pct": round(fat, 2), "snf_pct": round(snf, 2), "clr": round(clr, 1),
                              "amount_inr": round(qty * (fat * 8 + snf * 4), 2), "source": "amcu"})
                seq[soc.id] += 1
            services.ingest_batch(db, p, batch, scorer, hook)
        db.commit()
        _add_reference_readings(db, union, socs[0], d, record_ids, lab_key_id, rng)
    db.commit()
    _age_old_cases(db, union)


def _age_old_cases(db: Session, union: Union) -> None:
    """Give the older cases a history: some resolved after a re-test, some resolved after a lab sample.
    Cases of the last 10 days stay open so the inbox has work in it."""
    cutoff = datetime.now(timezone.utc).date() - timedelta(days=10)
    old = list(db.scalars(select(Alert).where(Alert.union_id == union.id, Alert.day < cutoff).order_by(Alert.day, Alert.id)))
    for i, a in enumerate(old):
        now = datetime.combine(a.day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
        a.created_at = now

        def event(action: str, frm: str, to: str, role: str, minutes: int) -> None:
            db.add(AlertEvent(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"seed-event/{a.id}/{action}")), alert_id=a.id,
                              union_id=a.union_id, society_id=a.society_id, action=action, from_status=frm, to_status=to,
                              note=None, actor_key_id="seed", actor_role=role))
            a.updated_at = now + timedelta(minutes=minutes)

        if i % 4 == 3:
            continue  # left open
        event("acknowledge", "open", "acknowledged", "dcs_secretary", 20)
        if i % 4 == 0:
            event("resolve", "acknowledged", "resolved", "union_qa", 90)
            a.status, a.resolution = "resolved", "normal_variation"
        elif i % 4 == 1:
            sid = f"S-{a.day:%Y%m%d}-{a.id[:6].upper()}"
            sample = Sample(union_id=a.union_id, society_id=a.society_id, sample_id=sid, farmer_id=a.farmer_id,
                            record_id=a.record_id, alert_id=a.id, taken_by_key="seed", note=None)
            db.add(sample)
            db.flush()
            event("lab_sample_taken", "acknowledged", "lab_pending", "dcs_secretary", 60)
            outside = (i // 4) % 2 == 0
            db.add(LabResult(union_id=a.union_id, society_id=a.society_id, sample_pk=sample.id, sample_id=sid,
                             created_by_key="seed", test="Added water (freezing point)", method="Cryoscope",
                             value=-0.489 if outside else -0.531, unit="C", outcome="outside_limits" if outside else "within_limits",
                             reported_at=now + timedelta(days=1), lab_ref=f"LAB-{i:04d}", note=None))
            event("resolve", "lab_pending", "resolved", "union_qa", 1500)
            a.status, a.sample_id = "resolved", sid
            a.resolution = "confirmed_by_lab" if outside else "cleared_on_retest"
        else:
            a.status = "acknowledged"
    db.commit()


def _add_reference_readings(db: Session, union: Union, soc: Society, d: int, record_ids: dict, key_id: str,
                            rng: random.Random) -> None:
    """A lab value for the same milk. The reference has its own small noise and no drift."""
    dev = db.scalar(select(Device).where(Device.society_id == soc.id))
    for farmer_i in REF_FARMERS:
        rec = db.get(CollectionRecord, record_ids[(soc.id, d, farmer_i)])
        if rec is None:
            continue
        drift = DRIFT_BIAS_FAT if d <= DRIFT_START_DAY else 0.0
        db.add(ReferenceReading(union_id=union.id, society_id=soc.id, device_id=dev.id, record_id=rec.id, day=rec.day,
                                source="lab", ref_fat_pct=round(rec.fat_pct - drift + rng.gauss(0, 0.04), 2),
                                ref_snf_pct=round(rec.snf_pct + rng.gauss(0, 0.04), 2), lab_ref=f"LAB-{d:03d}-{farmer_i}",
                                created_by_key=key_id))


def seed(db_url: str) -> dict[str, str]:
    engine = make_engine(db_url)
    migrate(engine)
    keys: dict[str, str] = {}
    with Session(engine) as db:
        if db.scalar(select(Union).where(Union.code == "DEMO-UNION")):
            raise SystemExit("Demo data already present; delete the dev DB to reseed.")
        union = Union(code="DEMO-UNION", name="Demo District Milk Union")
        db.add(union)
        db.flush()
        socs = [Society(union_id=union.id, code=c, name=n) for c, n in
                [("DCS-001", "Demo Village Dairy Cooperative"), ("DCS-002", "Other Village Dairy Cooperative")]]
        db.add_all(socs)
        db.flush()
        for soc in socs:
            dev = Device(union_id=union.id, society_id=soc.id, label=f"AMCU tablet {soc.code}")
            db.add(dev)
            db.flush()
            for i, (n, lang) in enumerate(NAMES, 1):
                db.add(Farmer(union_id=union.id, society_id=soc.id, code=f"{i:03d}", name=n, language=lang,
                              phone=f"+91900000{i:04d}", notify_consent=(i % 2 == 0)))
            suffix = soc.code[-3:]
            for role, dev_id in (("dcs_secretary", dev.id),):
                raw = generate_key(role)
                db.add(ApiKey(key_hash=hash_key(raw), role=role, union_id=union.id, society_id=soc.id,
                              device_id=dev_id, label=f"secretary {soc.code}"))
                keys[f"secretary_{suffix}"] = raw
        for role in ("union_qa", "lab"):
            raw = generate_key(role)
            db.add(ApiKey(key_hash=hash_key(raw), role=role, union_id=union.id, label=role))
            keys[role] = raw
        db.commit()

        _seed_history(db, union, socs)
    return keys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="sqlite:///./dcs_dev.db")
    ap.add_argument("--write-env", help="write PWA .env.local with the DCS-001 secretary key")
    a = ap.parse_args()
    keys = seed(a.db)
    print("Demo API keys (shown once; store them safely):")
    for k, v in keys.items():
        print(f"  {k:<16} {v}")
    if a.write_env:
        Path(a.write_env).write_text(
            f"VITE_API_URL=http://localhost:8000\nVITE_DEMO_API_KEY={keys['secretary_001']}\n")
        print(f"Wrote {a.write_env}")


if __name__ == "__main__":
    sys.exit(main())
