import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dcs_api.config import Settings  # noqa: E402
from dcs_api.main import create_app  # noqa: E402
from dcs_api.models import ApiKey, Device, Farmer, Society, Union  # noqa: E402
from dcs_api.security import generate_key, hash_key  # noqa: E402

T0 = datetime(2026, 11, 2, 0, 30, tzinfo=timezone.utc)  # 06:00 IST


class World:
    def __init__(self, app):
        self.app = app
        self.client = TestClient(app)
        self.keys: dict[str, str] = {}
        self.ids: dict[str, str] = {}

    def h(self, name: str) -> dict:
        return {"X-API-Key": self.keys[name]}


def _society(db, union, code, farmers=("001", "002")):
    soc = Society(union_id=union.id, code=code, name=code)
    db.add(soc)
    db.flush()
    dev = Device(union_id=union.id, society_id=soc.id, label=code)
    db.add(dev)
    db.flush()
    for c in farmers:
        db.add(Farmer(union_id=union.id, society_id=soc.id, code=c, name=f"Farmer {c}", language="en",
                      phone="+919000000000", notify_consent=True))
    return soc, dev


def _key(db, w, name, role, union, soc=None, dev=None):
    raw = generate_key(role)
    db.add(ApiKey(key_hash=hash_key(raw), role=role, union_id=union.id, society_id=soc.id if soc else None,
                  device_id=dev.id if dev else None, label=name))
    w.keys[name] = raw


def make_world(tmp_path, vision=None, **settings):
    app = create_app(Settings(database_url="sqlite://", media_dir=tmp_path / "media", **settings), vision=vision)
    w = World(app)
    with Session(app.state.engine) as db:
        u1, u2 = Union(code="U1", name="U1"), Union(code="U2", name="U2")
        db.add_all([u1, u2])
        db.flush()
        s1, d1 = _society(db, u1, "S1")
        s1b, d1b = _society(db, u1, "S1B")
        s2, d2 = _society(db, u2, "S2")
        _key(db, w, "sec1", "dcs_secretary", u1, s1, d1)
        _key(db, w, "sec1b", "dcs_secretary", u1, s1b, d1b)
        _key(db, w, "sec2", "dcs_secretary", u2, s2, d2)
        _key(db, w, "qa1", "union_qa", u1)
        _key(db, w, "qa2", "union_qa", u2)
        _key(db, w, "lab1", "lab", u1)
        _key(db, w, "lab2", "lab", u2)
        db.commit()
        w.ids.update(u1=u1.id, u2=u2.id, s1=s1.id, s1b=s1b.id, s2=s2.id, d1=d1.id)
    return w


@pytest.fixture()
def world(tmp_path):
    return make_world(tmp_path)


def rec(seq, farmer="001", minutes=None, fat=4.2, snf=8.5, clr=27.5, qty=5.0, rid=None, shift="AM"):
    t = T0 + timedelta(minutes=seq if minutes is None else minutes)
    return {"id": rid or str(uuid.uuid4()), "device_seq": seq, "farmer_code": farmer, "shift": shift,
            "collected_at": t.isoformat(), "quantity_l": qty, "fat_pct": fat, "snf_pct": snf, "clr": clr,
            "amount_inr": round(qty * 40, 2), "source": "manual"}
