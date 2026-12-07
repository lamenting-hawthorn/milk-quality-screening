"""Photo extraction + strip-reading integration. Heavy backends are faked: no network, no model downloads."""
import io
import sys
import uuid
from pathlib import Path

import pytest
from conftest import make_world
from dcs_api.config import Settings
from dcs_api.models import AuditLog, CollectionRecord, LabResult, RapidTest
from dcs_api.vision_service import VisionService
from sqlalchemy import func, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from vision.backends import FakeBackend  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
SLIP = ["DEMO SOCIETY", "DATE: 12/11/2026  SHIFT: M", "FARMER ID: 001", "QTY(L): 12.50", "FAT %: 4.2", "SNF %: 8.60",
        "CLR: 28.4", "RATE: 38.50", "AMOUNT: 481.25"]


class FakeReading:
    def __init__(self, result="positive", status="read"):
        self._d = {"status": status, "kit_id": "fake-kit", "calibrated": False, "notes": [],
                   "tests": [{"test": "urea", "zone": "urea", "result": result, "confidence": 0.9, "reasons": []}],
                   "control": None, "quality": {"problems": []}, "disclaimer": "d"}

    def to_dict(self):
        return self._d


def vworld(tmp_path, lines=SLIP, strip=None, **settings):
    s = Settings(database_url="sqlite://", media_dir=tmp_path / "media", **settings)
    svc = VisionService(s, backend=FakeBackend(lines), strip_reader=strip or (lambda data, analyte: FakeReading()))
    return make_world(tmp_path, vision=svc, **settings)


def post_photo(w, key="sec1", doc_type="receipt", data=PNG, **kw):
    return w.client.post("/v1/extractions", headers=w.h(key), data={"doc_type": doc_type},
                         files={"photo": ("p.png", io.BytesIO(data), "image/png")}, **kw)


# ---------------------------------------------------------------- /v1/extractions
def test_extraction_returns_proposal_and_saves_nothing(tmp_path):
    w = vworld(tmp_path)
    r = post_photo(w)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "proposed" and j["requires_confirmation"] is True and "accredited laboratory" in j["disclaimer"]
    assert j["proposed"]["farmer_id"] == "001" and j["proposed"]["quantity_l"] == 12.5
    assert j["proposed"]["shift"] == "AM" and j["proposed"]["date"] == "2026-11-12"
    assert j["fields"]["fat_pct"]["status"] == "ok" and len(j["photo_sha256"]) == 64
    with Session(w.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(CollectionRecord)) == 0  # never auto-saved
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "extraction.propose")).one()
        assert entry.detail["doc_type"] == "receipt" and entry.society_id == w.ids["s1"]
        assert "12.5" not in str(entry.detail) and "481" not in str(entry.detail)  # counts only, no values


def test_extraction_flags_low_confidence_and_implausible_values(tmp_path):
    lines = [(x, 0.95) for x in SLIP]
    lines[4] = ("FAT %: 14.2", 0.95)  # implausible
    lines[5] = ("SNF %: 8.60", 0.3)  # low confidence
    w = vworld(tmp_path, lines=lines)
    j = post_photo(w).json()
    assert j["fields"]["fat_pct"]["status"] == "review" and any("implausible" in i for i in j["fields"]["fat_pct"]["issues"])
    assert j["fields"]["snf_pct"]["status"] == "review" and "low_confidence" in j["fields"]["snf_pct"]["issues"]
    assert "fat_pct" in j["review_fields"] and j["summary"]["needs_review"] is True


def test_unknown_farmer_is_checked_inside_the_callers_society_only(tmp_path):
    w = vworld(tmp_path, lines=[x.replace("001", "777") for x in SLIP])
    c = w.client
    assert c.post("/v1/farmers", headers=w.h("sec1"), json={"code": "777", "name": "Only in S1"}).status_code == 201
    mine = post_photo(w, "sec1").json()["fields"]["farmer_id"]
    other_society = post_photo(w, "sec1b").json()["fields"]["farmer_id"]
    other_union = post_photo(w, "sec2").json()["fields"]["farmer_id"]
    assert "unknown_farmer_code" not in mine["issues"]
    assert "unknown_farmer_code" in other_society["issues"] and other_society["status"] == "review"
    assert "unknown_farmer_code" in other_union["issues"]


def test_extraction_auth_roles_limits_and_switches(tmp_path):
    w = vworld(tmp_path)
    c = w.client
    assert c.post("/v1/extractions", files={"photo": ("p.png", io.BytesIO(PNG))}).status_code == 401
    assert post_photo(w, "qa1").status_code == 403  # secretaries, devices and the lab only
    assert post_photo(w, doc_type="passport").status_code == 422
    assert post_photo(w, data=b"<html>not an image</html>").status_code == 415
    too_big = PNG + b"0" * (5 * 1024 * 1024)
    assert post_photo(w, data=too_big).status_code == 413
    svc = w.app.state.vision
    assert svc.acquire() and svc.acquire()  # both slots taken -> 429, not an unbounded queue
    try:
        assert post_photo(w).status_code == 429
    finally:
        svc.release()
        svc.release()
    assert post_photo(w).status_code == 200


def test_lab_key_can_scan_a_printout_and_nothing_is_saved(tmp_path):
    lab_lines = ["SAMPLE ID: S-20261112-0001", "DATE: 12/11/2026", "Urea 36.9 mg/100mL Colorimetric"]
    w = vworld(tmp_path, lines=lab_lines)
    r = post_photo(w, "lab1", doc_type="lab_result")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["requires_confirmation"] is True and j["doc_type"] == "lab_result"
    with Session(w.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(LabResult)) == 0
        entry = db.scalars(select(AuditLog).where(AuditLog.action == "extraction.propose")).one()
        assert entry.actor_role == "lab" and entry.society_id is None
        assert "36.9" not in str(entry.detail)
    # A union_qa key still cannot scan photos.
    assert post_photo(w, "qa1", doc_type="lab_result").status_code == 403


def test_extraction_disabled_and_unavailable(tmp_path):
    assert post_photo(vworld(tmp_path, vision_enabled=False)).status_code == 503

    class Boom(VisionService):
        def backend(self):
            from dcs_api.vision_service import VisionUnavailable

            raise VisionUnavailable("rapidocr is not installed")

    s = Settings(database_url="sqlite://", media_dir=tmp_path / "m2")
    w = make_world(tmp_path / "x", vision=Boom(s))
    r = post_photo(w)
    assert r.status_code == 503 and "not available" in r.json()["detail"]


# ---------------------------------------------------------------- rapid test + strip reader
def rt_form(**kw):
    return {"id": str(uuid.uuid4()), "analyte": "urea", "result": "negative", "tested_at": "2026-11-02T06:10:00+05:30",
            "farmer_code": "001", **kw}


def test_rapid_test_stores_proposal_beside_human_result(tmp_path):
    w = vworld(tmp_path)
    c = w.client
    form = rt_form(read_strip="true")
    r = c.post("/v1/rapid-tests", headers=w.h("sec1"), data=form, files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["result"] == "negative"  # the human-entered result is untouched
    pr = j["proposed_reading"]
    assert pr["result"] == "positive" and pr["requires_confirmation"] is True and pr["calibrated"] is False
    assert pr["agrees_with_entered_result"] is False
    listed = c.get("/v1/rapid-tests", headers=w.h("sec1")).json()[0]
    assert listed["proposed_reading"]["result"] == "positive"
    assert c.get("/v1/rapid-tests", headers=w.h("sec2")).json() == []  # tenant scoping
    with Session(w.app.state.engine) as db:
        a = db.scalars(select(AuditLog).where(AuditLog.action == "rapid_test.create")).one()
        assert a.detail["strip_reading"]["result"] == "positive"


def test_rapid_test_without_flag_or_photo_has_no_proposal(tmp_path):
    w = vworld(tmp_path)
    c = w.client
    a = c.post("/v1/rapid-tests", headers=w.h("sec1"), data=rt_form(), files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    b = c.post("/v1/rapid-tests", headers=w.h("sec1"), data=rt_form(read_strip="true"))
    assert a.status_code == b.status_code == 201
    assert a.json()["proposed_reading"] is None and b.json()["proposed_reading"] is None


def test_strip_reader_failure_never_blocks_the_human_record(tmp_path):
    def boom(data, analyte):
        raise RuntimeError("segfault in native code")

    w = vworld(tmp_path, strip=boom)
    r = w.client.post("/v1/rapid-tests", headers=w.h("sec1"), data=rt_form(read_strip="true"),
                      files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201 and r.json()["proposed_reading"]["status"] == "error"
    assert "segfault" not in r.text
    with Session(w.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(RapidTest)) == 1


def test_strip_reading_off_when_vision_disabled(tmp_path):
    w = vworld(tmp_path, vision_enabled=False)
    r = w.client.post("/v1/rapid-tests", headers=w.h("sec1"), data=rt_form(read_strip="true"),
                      files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201 and r.json()["proposed_reading"] is None


def test_idempotent_retry_does_not_rerun_or_change_proposal(tmp_path):
    calls = []

    def reader(data, analyte):
        calls.append(1)
        return FakeReading("positive")

    w = vworld(tmp_path, strip=reader)
    form = rt_form(read_strip="true")
    files = {"photo": ("p.png", io.BytesIO(PNG), "image/png")}
    assert w.client.post("/v1/rapid-tests", headers=w.h("sec1"), data=form, files=files).status_code == 201
    again = w.client.post("/v1/rapid-tests", headers=w.h("sec1"), data=form,
                          files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    assert again.json()["duplicate"] is True and len(calls) == 1


# ---------------------------------------------------------------- real strip reader through the API
def test_real_strip_reader_end_to_end(tmp_path):
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    import numpy as np

    from vision.strips import load_kit
    from vision.synth.strips import make_strip

    kit = load_kit("demo_panel6")
    s = make_strip(np.random.default_rng(5), kit, labels={t: "positive" for t in kit.tests})
    buf = io.BytesIO()
    s.image.save(buf, "JPEG", quality=92)
    st = Settings(database_url="sqlite://", media_dir=tmp_path / "media")
    w = make_world(tmp_path, vision=VisionService(st))  # default strip reader, no fakes
    r = w.client.post("/v1/rapid-tests", headers=w.h("sec1"), data=rt_form(result="positive", read_strip="true"),
                      files={"photo": ("p.jpg", io.BytesIO(buf.getvalue()), "image/jpeg")})
    assert r.status_code == 201, r.text
    pr = r.json()["proposed_reading"]
    assert pr["status"] == "read" and pr["result"] == "positive" and pr["calibrated"] is False
    assert pr["agrees_with_entered_result"] is True


# ---------------------------------------------------------------- migration
def test_migration_adds_strip_reading_to_an_existing_database(tmp_path):
    from dcs_api.db import make_engine
    from dcs_api.migrations import migrate
    from dcs_api.models import Base, SchemaVersion
    from sqlalchemy import inspect, text

    eng = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    Base.metadata.create_all(eng)
    with eng.begin() as conn:
        conn.execute(text("ALTER TABLE rapid_tests DROP COLUMN strip_reading"))
    with Session(eng) as db:
        db.add(SchemaVersion(version=1))
        db.commit()
    assert "strip_reading" not in {c["name"] for c in inspect(eng).get_columns("rapid_tests")}
    assert migrate(eng) == 3
    assert "strip_reading" in {c["name"] for c in inspect(eng).get_columns("rapid_tests")}
    assert migrate(eng) == 3  # idempotent
