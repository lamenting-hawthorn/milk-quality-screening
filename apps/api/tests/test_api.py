import io
import uuid
from datetime import date

from conftest import rec
from dcs_api import receipts
from dcs_api.models import ApiKey, CollectionRecord
from dcs_api.security import hash_key
from sqlalchemy import text
from sqlalchemy.orm import Session


def post_batch(w, key, records):
    r = w.client.post("/v1/collections/batch", json={"records": records}, headers=w.h(key))
    assert r.status_code == 200, r.text
    return r.json()


def statuses(out):
    return [x["status"] for x in out["results"]]


# ---------------------------------------------------------------- auth
def test_auth_required_and_role_checks(world):
    c = world.client
    assert c.get("/v1/farmers").status_code == 401
    assert c.get("/v1/farmers", headers={"X-API-Key": "nope"}).status_code == 401
    assert c.post("/v1/lab-results", headers=world.h("sec1"), json={}).status_code == 403
    assert c.post("/v1/collections/batch", json={"records": []}, headers=world.h("qa1")).status_code == 403


# ---------------------------------------------------------------- idempotency
def test_ingest_is_idempotent(world):
    batch = [rec(0), rec(1, farmer="002")]
    first = post_batch(world, "sec1", batch)
    assert statuses(first) == ["created", "created"]
    again = post_batch(world, "sec1", batch)  # client retry after a lost response
    assert statuses(again) == ["duplicate", "duplicate"]
    rows = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    assert len(rows) == 2
    assert world.client.get("/v1/collections/verify-chain", headers=world.h("sec1")).json()["records"] == 2


def test_same_id_different_content_is_conflict_not_overwrite(world):
    r = rec(0)
    post_batch(world, "sec1", [r])
    changed = {**r, "fat_pct": 1.0}
    out = post_batch(world, "sec1", [changed])
    assert statuses(out) == ["conflict"]
    rows = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    assert rows[0]["fat_pct"] == 4.2


def test_bad_rows_rejected_individually(world):
    bad = rec(1)
    bad["fat_pct"] = 99
    unknown = rec(2, farmer="999")
    out = post_batch(world, "sec1", [rec(0), bad, unknown, {"nonsense": True}])
    assert sorted(statuses(out)) == ["created", "rejected", "rejected", "rejected"]
    assert out["created"] == 1


# ---------------------------------------------------------------- late sync
def test_late_out_of_order_sync(world):
    r = [rec(i) for i in range(6)]
    # Batch B (seq 3-5) syncs first, batch A (seq 0-2, collected earlier, device was offline) arrives late,
    # with its own rows shuffled.
    post_batch(world, "sec1", r[3:])
    first_verify = world.client.get("/v1/collections/verify-chain", headers=world.h("sec1")).json()
    assert first_verify["ok"] and first_verify["missing_device_seqs"] == [] and first_verify["records"] == 3
    post_batch(world, "sec1", [r[2], r[0], r[1]])
    rows = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    # Listing is by collection time, independent of arrival order.
    assert [x["device_seq"] for x in rows] == [0, 1, 2, 3, 4, 5]
    # Chain reflects acceptance order and is still valid.
    assert sorted(x["chain_index"] for x in rows) == list(range(6))
    assert [x["chain_index"] for x in rows if x["device_seq"] >= 3] == [0, 1, 2]
    v = world.client.get("/v1/collections/verify-chain", headers=world.h("sec1")).json()
    assert v["ok"] and v["records"] == 6


def test_gap_in_device_sequence_is_reported(world):
    post_batch(world, "sec1", [rec(0), rec(1), rec(4)])
    v = world.client.get("/v1/collections/verify-chain", headers=world.h("sec1")).json()
    assert v["ok"] and v["missing_device_seqs"] == [2, 3]


# ---------------------------------------------------------------- audit hash chain
def test_hash_chain_links_and_detects_tampering(world):
    post_batch(world, "sec1", [rec(i) for i in range(4)])
    rows = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    by_idx = sorted(rows, key=lambda x: x["chain_index"])
    from dcs_api.hashing import GENESIS
    with Session(world.app.state.engine) as db:
        recs = db.query(CollectionRecord).order_by(CollectionRecord.chain_index).all()
        assert recs[0].prev_hash == GENESIS
        for a, b in zip(recs, recs[1:]):
            assert b.prev_hash == a.record_hash
    assert [r["record_hash"] for r in by_idx] == [r.record_hash for r in recs]

    # Tamper directly in the DB: change a quantity.
    with Session(world.app.state.engine) as db:
        db.execute(text("UPDATE collection_records SET quantity_l = 999 WHERE chain_index = 1"))
        db.commit()
    v = world.client.get("/v1/collections/verify-chain", headers=world.h("qa1") | {}, params={"device_id": world.ids["d1"]}).json()
    assert not v["ok"]
    assert {p["problem"] for p in v["problems"]} == {"record_hash_mismatch"}
    assert v["problems"][0]["chain_index"] == 1


def test_hash_chain_detects_deletion(world):
    post_batch(world, "sec1", [rec(i) for i in range(4)])
    with Session(world.app.state.engine) as db:
        db.execute(text("DELETE FROM collection_records WHERE chain_index = 1"))
        db.commit()
    v = world.client.get("/v1/collections/verify-chain", headers=world.h("sec1")).json()
    assert not v["ok"]


# ---------------------------------------------------------------- tenant isolation
def test_tenant_isolation(world):
    c = world.client
    out1 = post_batch(world, "sec1", [rec(0)])
    post_batch(world, "sec2", [rec(0)])
    rid = out1["results"][0]["id"]

    # Society in the same union: cannot read.
    assert c.get("/v1/collections", headers=world.h("sec1b")).json() == []
    assert c.get(f"/v1/receipts/{rid}", headers=world.h("sec1b")).status_code == 404
    # Other union: cannot read, cannot widen with society_id, cannot see audit.
    assert c.get("/v1/collections", headers=world.h("sec2")).json()[0]["id"] != rid
    assert c.get(f"/v1/receipts/{rid}", headers=world.h("sec2")).status_code == 404
    assert c.get("/v1/collections", headers=world.h("qa2"), params={"society_id": world.ids["s1"]}).json() == []
    assert c.get("/v1/farmers", headers=world.h("qa2"), params={"society_id": world.ids["s1"]}).json() == []
    # Secretary with society_id param cannot widen to another society.
    assert c.get("/v1/collections", headers=world.h("sec1b"), params={"society_id": world.ids["s1"]}).json() == []
    # Union QA sees every society of ITS union, nothing of the other.
    assert len(c.get("/v1/collections", headers=world.h("qa1")).json()) == 1
    assert len(c.get("/v1/collections", headers=world.h("qa2")).json()) == 1
    # Verify-chain on another tenant's device is a 404.
    assert c.get("/v1/collections/verify-chain", headers=world.h("qa2"), params={"device_id": world.ids["d1"]}).status_code == 404
    # Audit logs are tenant-scoped.
    assert all(a["society_id"] == world.ids["s2"] for a in c.get("/v1/audit", headers=world.h("sec2")).json())


def test_record_id_collision_across_tenants_does_not_leak_or_overwrite(world):
    r = rec(0)
    post_batch(world, "sec1", [r])
    out = post_batch(world, "sec2", [{**r, "device_seq": 0}])
    assert out["results"][0] == {"id": r["id"], "status": "rejected", "error": "id_unavailable"}


def test_alert_and_sample_isolation(world):
    c = world.client
    _make_alert(world)
    alerts = c.get("/v1/alerts", headers=world.h("sec1")).json()
    assert len(alerts) == 1
    aid = alerts[0]["id"]
    assert c.get("/v1/alerts", headers=world.h("sec2")).json() == []
    assert c.get(f"/v1/alerts/{aid}", headers=world.h("sec2")).status_code == 404
    assert c.get(f"/v1/alerts/{aid}", headers=world.h("qa2")).status_code == 404
    act = {"action_id": str(uuid.uuid4()), "action": "acknowledge"}
    assert c.post(f"/v1/alerts/{aid}/actions", headers=world.h("sec1b"), json=act).status_code == 404
    assert c.post(f"/v1/alerts/{aid}/actions", headers=world.h("qa2"), json=act).status_code == 404


# ---------------------------------------------------------------- alerts + workflow
def _make_alert(world):
    hist = [rec(i, fat=4.2 + (0.05 if i % 2 else -0.05), minutes=i * 1440 // 1) for i in range(8)]
    post_batch(world, "sec1", hist)
    out = post_batch(world, "sec1", [rec(8, fat=2.4, snf=7.4, minutes=8 * 1440)])
    assert out["alerts_created"] == 1
    return out


def test_scorer_flags_deviation_not_normal(world):
    hist = [rec(i, fat=4.2 + (0.05 if i % 2 else -0.05), minutes=i * 1440) for i in range(8)]
    post_batch(world, "sec1", hist)
    ok = post_batch(world, "sec1", [rec(8, fat=4.25, minutes=8 * 1440)])
    assert ok["alerts_created"] == 0
    flagged = post_batch(world, "sec1", [rec(9, fat=2.4, snf=7.4, minutes=9 * 1440)])
    assert flagged["alerts_created"] == 1
    a = world.client.get("/v1/alerts", headers=world.h("sec1")).json()[0]
    assert a["severity"] == "review" and "Screening signal only" in a["message"]
    assert a["scorer"] == "per_farmer_deviation"


def test_alert_workflow_and_audit(world):
    c = world.client
    _make_alert(world)
    aid = c.get("/v1/alerts", headers=world.h("sec1")).json()[0]["id"]
    url = f"/v1/alerts/{aid}/actions"

    def act(key, action, **kw):
        return c.post(url, headers=world.h(key), json={"action_id": str(uuid.uuid4()), "action": action, **kw})

    assert act("sec1", "resolve").status_code == 422  # needs a resolution
    r = act("sec1", "acknowledge")
    assert r.status_code == 200 and r.json()["status"] == "acknowledged"
    assert act("sec1", "acknowledge").status_code == 409  # illegal repeat transition
    r = act("sec1", "request_retest", note="retesting")
    assert r.json()["status"] == "retest_pending"
    r = act("sec1", "lab_sample_taken", sample_id="LAB-1")
    assert r.json()["status"] == "lab_pending"
    assert r.json()["sample_id"] == "LAB-1"
    assert act("sec1", "reopen").status_code == 403  # only QA reopens

    # Idempotent replay of the same action_id (offline queue retry) is not a second transition.
    rep = {"action_id": str(uuid.uuid4()), "action": "resolve", "resolution": "confirmed_by_lab"}
    assert c.post(url, headers=world.h("qa1"), json=rep).json()["status"] == "resolved"
    again = c.post(url, headers=world.h("qa1"), json=rep).json()
    assert again["idempotent_replay"] is True and again["status"] == "resolved"
    assert act("sec1", "acknowledge").status_code == 409  # resolved is terminal for secretaries
    assert act("qa1", "reopen").json()["status"] == "open"

    detail = c.get(f"/v1/alerts/{aid}", headers=world.h("qa1")).json()
    assert [e["to"] for e in detail["events"]] == ["acknowledged", "retest_pending", "lab_pending", "resolved", "open"]
    audit = c.get("/v1/audit", headers=world.h("qa1"), params={"entity_type": "alert", "entity_id": aid}).json()
    assert [a["action"] for a in reversed(audit)] == ["alert.acknowledge", "alert.request_retest",
                                                       "alert.lab_sample_taken", "alert.resolve", "alert.reopen"]
    # Lab result linked to the sample created by the alert action.
    lr = c.post("/v1/lab-results", headers=world.h("lab1"), json={
        "sample_id": "LAB-1", "test": "urea", "outcome": "within_limits",
        "reported_at": "2026-11-03T10:00:00+05:30", "lab_ref": "R-9"})
    assert lr.status_code == 201
    assert c.post("/v1/lab-results", headers=world.h("lab2"), json={
        "sample_id": "LAB-1", "test": "urea", "outcome": "within_limits",
        "reported_at": "2026-11-03T10:00:00+05:30"}).status_code == 404  # other union cannot see sample
    assert c.get("/v1/lab-results", headers=world.h("sec1"), params={"sample_id": "LAB-1"}).json()[0]["test"] == "urea"


# ---------------------------------------------------------------- rapid tests
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def test_rapid_test_with_photo(world):
    c = world.client
    tid = str(uuid.uuid4())
    form = {"id": tid, "analyte": "urea", "result": "positive", "tested_at": "2026-11-02T06:10:00+05:30",
            "farmer_code": "001"}
    r = c.post("/v1/rapid-tests", headers=world.h("sec1"), data=form, files={"photo": ("p.png", io.BytesIO(PNG), "image/png")})
    assert r.status_code == 201 and r.json()["has_photo"]
    photo = c.get(f"/v1/rapid-tests/{tid}/photo", headers=world.h("sec1"))
    assert photo.content == PNG and photo.headers["x-content-type-options"] == "nosniff"
    assert c.get(f"/v1/rapid-tests/{tid}/photo", headers=world.h("sec2")).status_code == 404
    again = c.post("/v1/rapid-tests", headers=world.h("sec1"), data=form)
    assert again.status_code == 201 and again.json()["duplicate"]
    bad = c.post("/v1/rapid-tests", headers=world.h("sec1"), data={**form, "id": str(uuid.uuid4())},
                 files={"photo": ("x.png", io.BytesIO(b"<html>"), "image/png")})
    assert bad.status_code == 415
    assert c.post("/v1/rapid-tests", headers=world.h("sec1"), data={**form, "id": str(uuid.uuid4()), "analyte": "water"}).status_code == 422


# ---------------------------------------------------------------- receipts
def test_receipts_within_160_chars_all_languages():
    for lang in receipts.LANGUAGES:
        for name in ("Ram", "Bhikhabhai Chaudhari Ramanbhai Patel Senior Farmer Extra Long Name Here",
                     "ભીખાભાઈ ચૌધરી રમણભાઈ પટેલ સિનિયર ખેડૂત ખૂબ લાંબુ નામ અહીં"):
            t = receipts.render_receipt(lang=lang, name=name, day=date(2026, 11, 2), shift="PM",
                                        quantity_l=123.4, fat=4.25, snf=8.55, amount=12345.6)
            assert len(t) <= 160, (lang, len(t), t)
            assert "123.4" in t


def test_receipt_endpoint_and_stub_notifier(world):
    c = world.client
    rid = post_batch(world, "sec1", [rec(0, qty=7.5, fat=4.3, snf=8.6)])["results"][0]["id"]
    r = c.get(f"/v1/receipts/{rid}", headers=world.h("sec1"), params={"lang": "hi"}).json()
    assert r["chars"] <= 160 and "7.5" in r["text"] and "4.3" in r["text"] and "8.6" in r["text"] and "300" in r["text"]
    assert r["translation_review"] == "machine_generated_needs_native_review"
    s = c.post(f"/v1/receipts/{rid}/send", headers=world.h("sec1")).json()
    assert s["status"] == "stubbed_not_sent"
    assert c.get("/healthz").json()["ok"]


# ---------------------------------------------------------------- device sequence recovery
def test_device_seq_endpoint_is_scoped_to_the_calling_device(world):
    c = world.client
    assert c.get("/v1/device/seq", headers=world.h("sec1")).json()["max_device_seq"] is None
    post_batch(world, "sec1", [rec(i) for i in range(5)])
    post_batch(world, "sec1b", [rec(0)])
    mine = c.get("/v1/device/seq", headers=world.h("sec1")).json()
    assert mine == {"device_id": world.ids["d1"], "max_device_seq": 4}
    assert c.get("/v1/device/seq", headers=world.h("sec1b")).json()["max_device_seq"] == 0
    assert c.get("/v1/device/seq", headers=world.h("qa1")).status_code == 403
    assert c.get("/v1/device/seq").status_code == 401


def test_unknown_farmer_is_marked_retryable_and_succeeds_after_farmer_exists(world):
    c = world.client
    r = rec(0, farmer="777")
    out = post_batch(world, "sec1", [r])
    assert out["results"][0]["status"] == "rejected" and out["results"][0]["retryable"] is True
    body = {"code": "777", "name": "New Farmer", "language": "en"}
    assert c.post("/v1/farmers", headers=world.h("sec1"), json=body).status_code == 201
    assert statuses(post_batch(world, "sec1", [r])) == ["created"]  # same id and device_seq, retried


def test_bare_device_key_cannot_create_farmers(world):
    with Session(world.app.state.engine) as db:
        db.add(ApiKey(key_hash=hash_key("dev-key"), role="device", union_id=world.ids["u1"], society_id=world.ids["s1"],
                      device_id=world.ids["d1"], label="dev"))
        db.commit()
    h = {"X-API-Key": "dev-key"}
    assert world.client.get("/v1/farmers", headers=h).status_code == 200
    assert world.client.post("/v1/farmers", headers=h, json={"code": "900", "name": "X", "language": "en"}).status_code == 403
