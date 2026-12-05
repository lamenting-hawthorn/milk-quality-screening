"""Seed a demo union / society / farmers / keys and ~2 weeks of synthetic history.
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
from dcs_api.migrations import migrate
from dcs_api.models import ApiKey, Device, Farmer, Society, Union
from dcs_api.scoring import DeviationScorer
from dcs_api.security import Principal, generate_key, hash_key
from sqlalchemy import select
from sqlalchemy.orm import Session

NAMES = [("Ramilaben Patel", "gu"), ("Kanjibhai Desai", "gu"), ("Savitaben Rabari", "gu"), ("Mohan Lal", "hi"),
         ("Geeta Devi", "hi"), ("Bhikhabhai Chaudhari", "gu"), ("Sunita Yadav", "hi"), ("Dahyabhai Parmar", "gu"),
         ("Lalita Ben", "gu"), ("Raju Thakor", "gu"), ("Meena Kumari", "hi"), ("Jayesh Solanki", "en")]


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

        # Synthetic history for DCS-001 so the stub scorer has baselines, plus one deviating record today.
        soc, dev = socs[0], db.scalar(select(Device).where(Device.society_id == socs[0].id))
        rng = random.Random(7)
        p = Principal("seed", "device", union.id, soc.id, dev.id)
        scorer = DeviationScorer()
        base = datetime.now(timezone.utc).replace(hour=0, minute=30, second=0, microsecond=0)
        records, seq = [], 0
        for d in range(14, -1, -1):
            for farmer_i in range(1, len(NAMES) + 1):
                t = base - timedelta(days=d) + timedelta(minutes=farmer_i * 3)
                fat = rng.gauss(4.2 + farmer_i * 0.03, 0.12)
                snf = rng.gauss(8.5, 0.1)
                clr = rng.gauss(27.5, 0.4)
                if d == 0 and farmer_i == 4:  # controlled demo signal: fat and SNF well below this farmer's norm
                    fat, snf = 2.6, 7.6
                qty = round(rng.uniform(2, 12), 1)
                records.append({"id": str(uuid.uuid4()), "device_seq": seq, "farmer_code": f"{farmer_i:03d}",
                                "shift": "AM", "collected_at": t.isoformat(), "quantity_l": qty,
                                "fat_pct": round(fat, 2), "snf_pct": round(snf, 2), "clr": round(clr, 1),
                                "amount_inr": round(qty * (fat * 8 + snf * 4), 2), "source": "amcu"})
                seq += 1
        # Ingest day by day so history exists when later days are scored.
        per_day = len(NAMES)
        for i in range(0, len(records), per_day):
            services.ingest_batch(db, p, records[i:i + per_day], scorer)
        db.commit()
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
