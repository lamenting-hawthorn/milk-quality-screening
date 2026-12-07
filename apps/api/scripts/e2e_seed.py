"""Seed the database for the console end-to-end run.

Runs the repository seed (the demo union with three months of history), then adds a second union with its own
society, farmers, history and QA key. The second union lets the test check that one union never sees the rows of
another. All data is synthetic.

The API keys go to a JSON file with mode 0600. They are never printed.

  python e2e_seed.py --db sqlite:////tmp/e2e.db --keys-out /tmp/e2e-keys.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(API_DIR.parents[1]))  # repository root: reports, vision, pipeline

import seed as seed_module  # noqa: E402
from dcs_api.db import make_engine  # noqa: E402
from dcs_api.models import ApiKey, Device, Farmer, Society, Union  # noqa: E402
from dcs_api.security import generate_key, hash_key  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

SECOND_HISTORY_DAYS = 40  # enough baseline for the scorer; keeps the run short


def seed_second_union(db_url: str) -> dict[str, str]:
    engine = make_engine(db_url)
    keys: dict[str, str] = {}
    with Session(engine) as db:
        union = Union(code="E2E-UNION-B", name="Second Test Milk Union")
        db.add(union)
        db.flush()
        soc = Society(union_id=union.id, code="DCS-B01", name="Second Union Village Society")
        db.add(soc)
        db.flush()
        dev = Device(union_id=union.id, society_id=soc.id, label="AMCU tablet DCS-B01")
        db.add(dev)
        db.flush()
        for i, (name, lang) in enumerate(seed_module.NAMES, 1):
            db.add(Farmer(union_id=union.id, society_id=soc.id, code=f"{i:03d}", name=name, language=lang,
                          phone=f"+91800000{i:04d}", notify_consent=False))
        raw = generate_key("union_qa")
        db.add(ApiKey(key_hash=hash_key(raw), role="union_qa", union_id=union.id, label="union_qa B"))
        keys["union_qa_b"] = raw
        db.commit()
        previous = seed_module.HISTORY_DAYS
        seed_module.HISTORY_DAYS = SECOND_HISTORY_DAYS
        try:
            seed_module._seed_history(db, union, [soc])
        finally:
            seed_module.HISTORY_DAYS = previous
    return keys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--keys-out", required=True, type=Path)
    a = ap.parse_args()
    keys = seed_module.seed(a.db)  # three months of history for the first union
    keys.update(seed_second_union(a.db))
    fd = os.open(a.keys_out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(keys, f)
    print(f"seeded 2 unions; wrote {len(keys)} keys to {a.keys_out.name} (values not printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
