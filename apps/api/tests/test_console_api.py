"""Tests for the endpoints that serve the web console."""
import io
import uuid
from datetime import datetime, timezone

import pytest
from conftest import rec
from dcs_api.config import Settings
from dcs_api.main import create_app
from dcs_api.models import AuditLog, CollectionRecord, ScreeningRun, Society
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def post_batch(w, key, records):
    r = w.client.post("/v1/collections/batch", json={"records": records}, headers=w.h(key))
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- collections limit
def test_collections_limit_returns_the_newest_rows_in_time_order(world):
    post_batch(world, "sec1", [rec(i, minutes=i) for i in range(12)])
    rows = world.client.get("/v1/collections?limit=5", headers=world.h("sec1")).json()
    assert [r["device_seq"] for r in rows] == [7, 8, 9, 10, 11]
    everything = world.client.get("/v1/collections", headers=world.h("sec1")).json()
    assert [r["device_seq"] for r in everything] == list(range(12))

AS_OF = "2026-11-30"


def make_alert(world, key="sec1"):
    post_batch(world, key, [rec(i, fat=4.2 + (0.05 if i % 2 else -0.05), minutes=i * 1440) for i in range(8)])
    out = post_batch(world, key, [rec(8, fat=2.4, snf=7.4, minutes=8 * 1440)])
    assert out["alerts_created"] == 1


def get(world, path, key, **params):
    return world.client.get(path, headers=world.h(key), params=params)


# ---------------------------------------------------------------- /v1/me and farmer codes
def test_me_lists_report_providers_for_union_qa_only(world):
    assert get(world, "/v1/me", "qa1").json()["enabled_report_providers"] == ["template"]
    assert get(world, "/v1/me", "sec1").json()["enabled_report_providers"] == []
    assert get(world, "/v1/me", "lab1").json()["enabled_report_providers"] == []


def test_farmer_codes_have_no_names_or_phones_and_are_scoped(world):
    rows = get(world, "/v1/farmers/codes", "qa1").json()
    assert {r["code"] for r in rows} == {"001", "002"} and len(rows) == 4  # two societies of union 1
    assert all(set(r) == {"id", "society_id", "code", "language", "notify_consent"} for r in rows)  # no name, no phone
    assert all(r["notify_consent"] is True and r["language"] == "en" for r in rows)
    assert len(get(world, "/v1/farmers/codes", "sec1").json()) == 2
    assert get(world, "/v1/farmers/codes", "lab1").status_code == 403
    assert get(world, "/v1/farmers/codes", "qa2", society_id=world.ids["s1"]).json() == []


# ---------------------------------------------------------------- /v1/overview
def test_overview_roles(world):
    assert get(world, "/v1/overview", "qa1").status_code == 200
    for key in ("sec1", "lab1"):
        assert get(world, "/v1/overview", key).status_code == 403
    assert world.client.get("/v1/overview").status_code == 401
    assert get(world, "/v1/overview", "qa1", days=0).status_code == 422
    assert get(world, "/v1/overview", "qa1", days=400).status_code == 422


def test_overview_numbers_and_tenant_scope(world):
    make_alert(world)
    out = get(world, "/v1/overview", "qa1", days=30, as_of=AS_OF).json()
    assert out["total_cases"] == 1 and out["active_cases"] == 1
    assert {c["key"]: c["count"] for c in out["by_status"]}["open"] == 1
    assert sum(c["count"] for c in out["by_priority"]) == 1
    assert len(out["cases_per_day"]) == 30 and sum(d["high"] + d["urgent"] + d["medium"] + d["low"] for d in out["cases_per_day"]) == 1
    assert out["lab_confirmation"] == {"rate": None, "resolved_with_sample": 0}
    assert out["median_hours_to_resolve"] is None
    assert len(out["needs_attention"]) == out["needs_attention_count"]
    item = out["needs_attention"][0]
    assert item["society_id"] == world.ids["s1"] and item["priority"] >= 4
    # Another union sees nothing of it.
    other = get(world, "/v1/overview", "qa2", days=30, as_of=AS_OF).json()
    assert other["total_cases"] == 0 and other["needs_attention"] == []


def test_overview_lab_confirmation_and_resolution_time(world):
    make_alert(world)
    aid = get(world, "/v1/alerts", "sec1").json()[0]["id"]
    post = lambda body: world.client.post(f"/v1/alerts/{aid}/actions", headers=world.h("sec1"),  # noqa: E731
                                          json={"action_id": str(uuid.uuid4()), **body})
    assert post({"action": "lab_sample_taken", "sample_id": "S-1"}).status_code == 200
    assert post({"action": "resolve", "resolution": "confirmed_by_lab"}).status_code == 200
    out = get(world, "/v1/overview", "qa1", days=30, as_of=AS_OF).json()
    assert out["lab_confirmation"] == {"rate": 1.0, "resolved_with_sample": 1}
    assert out["median_hours_to_resolve"] is not None and out["needs_attention_count"] == 0


# ---------------------------------------------------------------- /v1/societies
def test_societies_roles_and_scope(world):
    assert get(world, "/v1/societies", "sec1").status_code == 403
    assert get(world, "/v1/societies", "lab1").status_code == 403
    rows = get(world, "/v1/societies", "qa1", days=30, as_of=AS_OF).json()["societies"]
    assert {r["code"] for r in rows} == {"S1", "S1B"}
    assert {r["code"] for r in get(world, "/v1/societies", "qa2", as_of=AS_OF).json()["societies"]} == {"S2"}


def test_societies_alert_rate_against_own_baseline(world):
    make_alert(world)
    rows = {r["code"]: r for r in get(world, "/v1/societies", "qa1", days=10, as_of="2026-11-11").json()["societies"]}
    s1 = rows["S1"]
    assert s1["member_farmers"] == 2 and s1["analyser_ids"] == ["S1"] and s1["alerts"] == 1
    assert s1["readings"] == 9 and s1["alert_rate_per_1000"] == pytest.approx(111.11, abs=0.01)
    assert s1["baseline_status"] == "insufficient" and s1["baseline_rate_per_1000"] is None
    assert s1["last_collection_at"].startswith("2026-11-10")
    assert rows["S1B"]["readings"] == 0 and rows["S1B"]["alert_rate_per_1000"] is None and rows["S1B"]["last_collection_at"] is None


# ---------------------------------------------------------------- /v1/devices
def test_devices_roles_and_scope(world):
    post_batch(world, "sec1", [rec(0), rec(1), rec(3)])  # sequence 2 is missing
    qa = get(world, "/v1/devices", "qa1").json()["devices"]
    assert {d["society_code"] for d in qa} == {"S1", "S1B"}
    d1 = next(d for d in qa if d["society_code"] == "S1")
    assert d1["records"] == 3 and d1["max_device_seq"] == 3 and d1["missing_seqs"] == [2] and d1["missing_seq_count"] == 1
    assert d1["chain"]["ok"] is True and d1["chain"]["records"] == 3 and d1["last_sync"]
    assert [d["society_code"] for d in get(world, "/v1/devices", "sec1").json()["devices"]] == ["S1"]
    assert [d["society_code"] for d in get(world, "/v1/devices", "sec1b").json()["devices"]] == ["S1B"]
    assert [d["society_code"] for d in get(world, "/v1/devices", "qa2").json()["devices"]] == ["S2"]
    assert get(world, "/v1/devices", "lab1").status_code == 403


def test_devices_report_a_broken_chain(world):
    post_batch(world, "sec1", [rec(i) for i in range(3)])
    with Session(world.app.state.engine) as db:
        db.query(CollectionRecord).filter(CollectionRecord.chain_index == 1).update({"quantity_l": 999})
        db.commit()
    d1 = next(d for d in get(world, "/v1/devices", "qa1").json()["devices"] if d["society_code"] == "S1")
    assert d1["chain"]["ok"] is False and d1["chain"]["problem_count"] == 1


# ---------------------------------------------------------------- reference readings and /v1/drift
def seed_pairs(world, days=30, step_from=15, step=0.4):
    """AMCU fat reads `step` too high from day `step_from`. Reference readings come from the lab."""
    post_batch(world, "sec1", [rec(i, minutes=i * 1440, fat=4.2 + (step if i >= step_from else 0.0) + (0.03 if i % 2 else -0.03))
                               for i in range(days)])
    for i in range(days):
        day = (datetime(2026, 11, 2, 0, 30, tzinfo=timezone.utc).date().toordinal() + i)
        d = datetime.fromordinal(day).date().isoformat()
        r = world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={
            "society_code": "S1", "farmer_code": "001", "day": d, "shift": "AM", "source": "lab",
            "ref_fat_pct": 4.2, "ref_snf_pct": 8.5, "lab_ref": f"L-{i}"})
        assert r.status_code == 201, r.text


def test_reference_reading_roles_validation_and_idempotency(world):
    post_batch(world, "sec1", [rec(0)])
    body = {"society_code": "S1", "farmer_code": "001", "day": "2026-11-02", "shift": "AM", "ref_fat_pct": 4.1}
    for key in ("sec1", "qa1"):
        assert world.client.post("/v1/reference-readings", headers=world.h(key), json=body).status_code == 403
    assert world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**body, "ref_fat_pct": None}).status_code == 422
    assert world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**body, "ref_fat_pct": 99}).status_code == 422
    assert world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**body, "shift": "PM"}).status_code == 404
    rid = str(uuid.uuid4())
    first = world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**body, "id": rid})
    assert first.status_code == 201 and first.json()["society_code"] == "S1"
    again = world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**body, "id": rid})
    assert again.status_code == 201 and again.json()["duplicate"] is True
    assert world.client.post("/v1/reference-readings", headers=world.h("lab1"), json=body).status_code == 409
    with Session(world.app.state.engine) as db:
        assert db.query(AuditLog).filter(AuditLog.action == "reference_reading.create").count() == 1
    assert len(get(world, "/v1/reference-readings", "lab1").json()) == 1
    assert get(world, "/v1/reference-readings", "sec1").status_code == 403


def test_reference_reading_cannot_cross_tenants(world):
    post_batch(world, "sec1", [rec(0)])
    body = {"society_code": "S1", "farmer_code": "001", "day": "2026-11-02", "shift": "AM", "ref_fat_pct": 4.1}
    assert world.client.post("/v1/reference-readings", headers=world.h("lab2"), json=body).status_code == 404
    assert get(world, "/v1/reference-readings", "lab2").json() == []


def test_drift_detects_a_planted_offset_and_is_tenant_scoped(world):
    seed_pairs(world)
    out = get(world, "/v1/drift", "lab1", days=90, as_of="2026-12-05").json()
    assert out["pairs_total"] == 30 and out["method"] == "cusum"
    fat = next(u for u in out["units"] if u["metric"] == "fat")
    snf = next(u for u in out["units"] if u["metric"] == "snf")
    assert fat["flagged"] is True and fat["bias_estimate"] == pytest.approx(0.4, abs=0.08)
    assert fat["onset_estimate_date"] and fat["detection_date"] and len(fat["series"]) == 30
    assert fat["society_code"] == "S1" and fat["threshold"] == 0.2
    assert snf["flagged"] is False
    assert get(world, "/v1/drift", "qa1", days=90, as_of="2026-12-05").json()["pairs_total"] == 30
    assert get(world, "/v1/drift", "sec1").status_code == 403
    other = get(world, "/v1/drift", "qa2", days=90, as_of="2026-12-05").json()
    assert other["units"] == [] and other["pairs_total"] == 0
    assert get(world, "/v1/drift", "qa2", society_id=world.ids["s1"]).status_code == 404


def test_reference_reading_rejects_a_bad_id_and_non_finite_numbers(world):
    post_batch(world, "sec1", [rec(0)])
    body = {"society_code": "S1", "farmer_code": "001", "day": "2026-11-02", "shift": "AM", "ref_fat_pct": 4.1}
    url, headers = "/v1/reference-readings", world.h("lab1")
    for bad_id in ("not-a-uuid", "x" * 5000, ""):
        assert world.client.post(url, headers=headers, json={**body, "id": bad_id}).status_code == 422
    for literal in ("NaN", "Infinity", "-Infinity"):
        raw = '{"society_code":"S1","farmer_code":"001","day":"2026-11-02","shift":"AM","ref_fat_pct":%s}' % literal
        r = world.client.post(url, headers={**headers, "content-type": "application/json"}, content=raw)
        assert r.status_code == 422, literal
    ok = world.client.post(url, headers=headers, json={**body, "id": str(uuid.uuid4()).upper()})
    assert ok.status_code == 201 and ok.json()["id"] == ok.json()["id"].lower()


def test_drift_uses_one_reference_source_and_defaults_to_lab(world):
    seed_pairs(world)  # 30 lab readings that show the offset
    post_batch(world, "sec1", [rec(40, minutes=40 * 1440)])
    plant = {"society_code": "S1", "farmer_code": "001", "shift": "AM", "source": "plant", "ref_fat_pct": 9.0}
    day = datetime.fromordinal(datetime(2026, 11, 2, tzinfo=timezone.utc).toordinal() + 40).date().isoformat()
    assert world.client.post("/v1/reference-readings", headers=world.h("lab1"), json={**plant, "day": day}).status_code == 201
    default = get(world, "/v1/drift", "lab1", days=90, as_of="2026-12-31").json()
    assert default["pairs_total"] == 30
    assert get(world, "/v1/drift", "lab1", days=90, as_of="2026-12-31", source="lab").json()["pairs_total"] == 30
    only_plant = get(world, "/v1/drift", "lab1", days=90, as_of="2026-12-31", source="plant").json()
    assert only_plant["pairs_total"] == 1
    assert get(world, "/v1/drift", "lab1", source="other").status_code == 422


def test_drift_without_reference_readings_is_empty(world):
    post_batch(world, "sec1", [rec(0)])
    assert get(world, "/v1/drift", "qa1").json()["units"] == []


# ---------------------------------------------------------------- /v1/screening-runs
@pytest.fixture(scope="module")
def workbooks(tmp_path_factory):
    synthetic = pytest.importorskip("synthetic_data")
    out = tmp_path_factory.mktemp("workbooks")
    synthetic.generate_synthetic_workbooks(out)
    return {p.name.split("month of ")[1].split()[0]: p for p in out.glob("*.xlsx")}


def upload(world, key, path=None, name=None, data=None):
    data = data if data is not None else path.read_bytes()
    return world.client.post("/v1/screening-runs", headers=world.h(key),
                             files={"file": (name or path.name, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


def test_screening_run_roles(world, workbooks):
    for key in ("sec1", "lab1"):
        assert upload(world, key, workbooks["January"]).status_code == 403
        assert get(world, "/v1/screening-runs", key).status_code == 403
    assert world.client.post("/v1/screening-runs").status_code == 401


def test_screening_run_upload_limits(world, workbooks, tmp_path):
    assert upload(world, "qa1", name="notes.txt", data=b"hello").status_code == 415
    assert upload(world, "qa1", name="x month of April 2026.xlsx", data=b"not a zip file").status_code == 415
    assert upload(world, "qa1", name="no-month.xlsx", data=workbooks["January"].read_bytes()).status_code == 422
    assert upload(world, "qa1", name="bad;name month of April 2026.xlsx", data=workbooks["January"].read_bytes()).status_code == 422
    world.app.state.settings.max_workbook_bytes = 1000
    assert upload(world, "qa1", workbooks["January"]).status_code == 413
    world.app.state.settings.max_workbook_bytes = 10 * 1024 * 1024
    world.app.state.settings.max_workbook_unpacked_bytes = 1000
    assert upload(world, "qa1", workbooks["January"]).status_code == 413
    assert get(world, "/v1/screening-runs", "qa1").json() == {"runs": []}


def test_screening_run_history_builds_up_and_flags_the_injected_event(world, workbooks):
    first = upload(world, "qa1", workbooks["January"])
    assert first.status_code == 202 and first.json()["status"] in ("queued", "running", "done")
    run = get(world, f"/v1/screening-runs/{first.json()['id']}", "qa1").json()  # the background task has finished
    assert run["status"] == "done" and run["mode"] == "seed_only" and run["rejected_rows"] == 0
    assert run["accepted_rows"] == 310 and run["review_cases"] == [] and len(run["societies"]) == 5
    assert upload(world, "qa1", workbooks["January"]).status_code == 409  # the same month is not run twice
    for month in ("February", "March"):
        assert upload(world, "qa1", workbooks[month]).status_code == 202
    april = upload(world, "qa1", workbooks["April"]).json()
    detail = get(world, f"/v1/screening-runs/{april['id']}", "qa1").json()
    assert detail["status"] == "done" and detail["mode"] == "detection"
    assert [c["dcs"] for c in detail["review_cases"]] == ["101"] and detail["review_cases"][0]["scope"] == "SOCIETY"
    assert detail["review_cases"][0]["screening_date"] == "2026-04-30" and detail["review_cases"][0]["society_id"] is None
    assert detail["societies"][0]["milk_class"] in ("cow", "mixed", "buffalo")
    assert {r["vehicle"] for r in detail["routes"]} == {f"SYN-0{i}" for i in range(1, 6)}
    assert get(world, "/v1/screening-runs", "qa1").json()["runs"][0]["id"] == april["id"]
    with Session(world.app.state.engine) as db:
        assert db.query(AuditLog).filter(AuditLog.action == "screening_run.create").count() == 4
    # Societies picks up the class from the latest run when a society code equals the DCS number.
    assert get(world, "/v1/societies", "qa1").status_code == 200


def test_screening_run_is_tenant_scoped(world, workbooks):
    rid = upload(world, "qa1", workbooks["January"]).json()["id"]
    assert get(world, f"/v1/screening-runs/{rid}", "qa2").status_code == 404
    assert get(world, "/v1/screening-runs", "qa2").json() == {"runs": []}
    assert upload(world, "qa2", workbooks["January"]).status_code == 202  # the other union may run the same month


def test_screening_run_rejects_bad_rows_without_dropping_them_silently(world, workbooks):
    import pandas as pd
    frame = pd.read_excel(workbooks["January"], engine="openpyxl")
    frame["Fat %"] = frame["Fat %"].astype(object)
    frame.loc[0, "Fat %"] = "abc"
    frame.loc[1, "Shift"] = "Noon"
    buf = io.BytesIO()
    frame.to_excel(buf, index=False, engine="openpyxl")
    rid = upload(world, "qa1", name=workbooks["January"].name, data=buf.getvalue()).json()["id"]
    run = get(world, f"/v1/screening-runs/{rid}", "qa1").json()
    assert run["status"] == "done" and run["rejected_rows"] == 2 and run["accepted_rows"] == 308
    assert {r["source_row"] for r in run["rejected"]} == {2, 3}
    assert "missing_or_invalid_fat_pct" in run["rejection_counts"] and "missing_or_invalid_shift" in run["rejection_counts"]


def test_screening_run_fails_clearly_on_an_unsupported_layout(world):
    import pandas as pd
    buf = io.BytesIO()
    pd.DataFrame({"a": [1], "b": [2]}).to_excel(buf, index=False, engine="openpyxl")
    rid = upload(world, "qa1", name="Fac month of May 2026.xlsx", data=buf.getvalue()).json()["id"]
    run = get(world, f"/v1/screening-runs/{rid}", "qa1").json()
    assert run["status"] == "failed" and "Unsupported workbook schema" in run["error"]


def test_interrupted_runs_are_marked_failed_on_start(world):
    from dcs_api.run_service import mark_interrupted
    with Session(world.app.state.engine) as db:
        db.add(ScreeningRun(union_id=world.ids["u1"], status="running", filename="f.xlsx", facility="F", file_year=2026,
                            file_month=1, size_bytes=1, file_sha256="0" * 64, created_by_key="k"))
        db.commit()
    mark_interrupted(world.app.state.session_factory)
    runs = get(world, "/v1/screening-runs", "qa1").json()["runs"]
    assert runs[0]["status"] == "failed" and "stopped" in runs[0]["error"]


def test_screening_run_links_cases_to_a_society_with_the_same_code(world, workbooks):
    """A society whose code is the DCS number maps its case to the console society and its open cases that day."""
    with Session(world.app.state.engine) as db:
        soc = db.get(Society, world.ids["s1"])
        soc.code = "101"
        db.commit()
    for month in ("January", "February", "March"):
        assert upload(world, "qa1", workbooks[month]).status_code == 202
    detail = get(world, f"/v1/screening-runs/{upload(world, 'qa1', workbooks['April']).json()['id']}", "qa1").json()
    case = detail["review_cases"][0]
    assert case["society_id"] == world.ids["s1"] and case["alert_ids"] == []
    soc_row = next(r for r in get(world, "/v1/societies", "qa1", as_of="2026-12-01").json()["societies"] if r["code"] == "101")
    assert soc_row["milk_class"] == detail["societies"][0]["milk_class"] and soc_row["milk_class_source"] in ("inferred", "supplied")


def test_screening_run_shows_a_route_cluster_with_highlighted_societies(world):
    import numpy as np
    synthetic = pytest.importorskip("synthetic_data")
    rng = np.random.default_rng(1)
    last = None
    for month in (1, 2, 3, 4):
        frame = synthetic._month_frame(month, rng)
        frame["Veh No."] = frame["Veh No."].map(lambda v: "SYN-01" if v in ("SYN-01", "SYN-02", "SYN-03") else v)
        if month == 4:
            hit = (frame["Date"] == "15-04-2026") & (frame["Shift"] == "Morning") & frame["DCS No."].isin([101, 102, 103])
            frame.loc[hit, "Snf %"], frame.loc[hit, "Clr"] = 7.6, 24.5
        buf = io.BytesIO()
        frame.to_excel(buf, index=False, engine="openpyxl")
        last = upload(world, "qa1", name=f"FacilityAlpha milk collection for the month of {datetime(2026, month, 1):%B} 2026.xlsx",
                      data=buf.getvalue())
        assert last.status_code == 202
    detail = get(world, f"/v1/screening-runs/{last.json()['id']}", "qa1").json()
    assert [c["pattern"] for c in detail["route_clusters"]] == ["ROUTE_CLUSTER"]
    assert detail["route_clusters"][0]["vehicle"] == "SYN-01" and detail["route_clusters"][0]["societies_affected"] == 3
    assert [c["pattern"] for c in detail["facility_clusters"]] == ["FACILITY_CLUSTER"]
    row = next(r for r in detail["routes"] if r["vehicle"] == "SYN-01")
    assert row["clustered"] is True and {c["dcs"] for c in row["societies"] if c["clustered"]} == {"101", "102", "103"}
    assert all(not r["clustered"] for r in detail["routes"] if r["vehicle"] != "SYN-01")


def test_a_failure_at_the_final_commit_leaves_the_run_failed_and_frees_the_union(world, workbooks, monkeypatch):
    from dcs_api import run_service

    real_transition = run_service._transition

    def refuse_done(db, run_id, from_states, **values):  # a database error at the last write: the row would turn `done`
        if values.get("status") == "done":
            raise RuntimeError("disk full")
        return real_transition(db, run_id, from_states, **values)

    monkeypatch.setattr(run_service, "_transition", refuse_done)
    first = upload(world, "qa1", workbooks["January"])  # the background task runs before the call returns
    monkeypatch.setattr(run_service, "_transition", real_transition)
    assert first.status_code == 202
    run = get(world, f"/v1/screening-runs/{first.json()['id']}", "qa1").json()
    assert run["status"] == "failed" and "could not be saved" in run["error"] and run["finished_at"]
    assert run_service.STALE_RUN_ERROR not in run["error"]
    again = upload(world, "qa1", workbooks["January"])  # the failed run does not block the union or the month
    assert again.status_code == 202
    assert get(world, f"/v1/screening-runs/{again.json()['id']}", "qa1").json()["status"] == "done"


def test_a_run_marked_stale_keeps_failed_when_its_engine_finishes_late(world, workbooks, monkeypatch):
    from dcs_api import run_service

    real_analyse = run_service._analyse

    def slow_then_stale(db, run, data, max_rows):  # the stale deadline fires while the engine still works
        out = real_analyse(db, run, data, max_rows)
        with Session(world.app.state.engine) as other:
            other.get(ScreeningRun, run.id).status = "failed"
            other.commit()
        return out

    monkeypatch.setattr(run_service, "_analyse", slow_then_stale)
    late = upload(world, "qa1", workbooks["January"])
    monkeypatch.setattr(run_service, "_analyse", real_analyse)
    assert late.status_code == 202
    late_run = get(world, f"/v1/screening-runs/{late.json()['id']}", "qa1").json()
    assert late_run["status"] == "failed"
    retry = upload(world, "qa1", workbooks["January"])  # the retry of the month is the only `done` row
    assert retry.status_code == 202
    runs = get(world, "/v1/screening-runs", "qa1").json()["runs"]
    assert [r["status"] for r in runs if r["file_month"] == 1].count("done") == 1


def test_a_stale_active_run_does_not_block_a_new_upload(world, workbooks):
    from datetime import timedelta

    from dcs_api.models import utcnow
    with Session(world.app.state.engine) as db:
        for status, age in (("running", timedelta(minutes=45)), ("queued", timedelta(minutes=31))):
            db.add(ScreeningRun(union_id=world.ids["u1"], status=status, filename="f.xlsx", facility="F", file_year=2026,
                                file_month=1, size_bytes=1, file_sha256="0" * 64, created_by_key="k",
                                created_at=utcnow() - age))
        db.commit()
    assert upload(world, "qa1", workbooks["January"]).status_code == 202
    runs = get(world, "/v1/screening-runs", "qa1").json()["runs"]
    stale = [r for r in runs if r["filename"] == "f.xlsx"]
    assert len(stale) == 2 and all(r["status"] == "failed" and "in time" in r["error"] for r in stale)


def test_a_fresh_active_run_still_blocks_a_new_upload(world, workbooks):
    from datetime import timedelta

    from dcs_api.models import utcnow
    with Session(world.app.state.engine) as db:
        db.add(ScreeningRun(union_id=world.ids["u1"], status="running", filename="f.xlsx", facility="F", file_year=2026,
                            file_month=1, size_bytes=1, file_sha256="0" * 64, created_by_key="k",
                            created_at=utcnow() - timedelta(minutes=5)))
        db.commit()
    assert upload(world, "qa1", workbooks["January"]).status_code == 409


def test_upload_limits_for_request_size_rows_and_zip_entries(world, workbooks):
    import re
    import zipfile
    settings = world.app.state.settings
    data = workbooks["January"].read_bytes()
    name = workbooks["January"].name
    headers = world.h("qa1")
    settings.max_workbook_bytes = 1000  # Content-Length above the limit plus 64 KiB: refused before the body is read
    big = world.client.post("/v1/screening-runs", headers=headers, files={"file": (name, b"x" * 70_000)})
    assert big.status_code == 413 and "request" in big.json()["detail"]
    settings.max_workbook_bytes = 10 * 1024 * 1024
    settings.max_workbook_rows = 100  # the January sheet has 310 rows
    rows = upload(world, "qa1", name=name, data=data)
    assert rows.status_code == 422 and "100 rows" in rows.json()["detail"]
    settings.max_workbook_rows = 200000
    settings.max_workbook_zip_entries = 3
    assert upload(world, "qa1", name=name, data=data).status_code == 413
    settings.max_workbook_zip_entries = 2000
    buf = io.BytesIO()  # a workbook that hides its size: the real row count is checked after the read
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(buf, "w") as dst:
        for item in src.infolist():
            content = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                content = re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:K1"/>', content)
            dst.writestr(item, content)
    settings.max_workbook_rows = 100
    hidden = upload(world, "qa1", name=name, data=buf.getvalue())
    assert hidden.status_code == 202
    run = get(world, f"/v1/screening-runs/{hidden.json()['id']}", "qa1").json()
    assert run["status"] == "failed" and "100 rows" in run["error"]


def test_dcs_key_ignores_prefix_and_leading_zeros_and_skips_shared_keys():
    from dcs_api.run_service import dcs_key, society_links
    assert dcs_key("DCS-001") == dcs_key("1") == dcs_key("001") == "1"
    assert dcs_key("0") == "0" and dcs_key("S") == "" and dcs_key(None) == ""
    assert dcs_key(12) == dcs_key("dcs_012") == dcs_key(" DCS 12 ") == "12"
    for unrelated in ("10A", "S1", "B1", "a0b1", "12.0", "1.5", "1e3", "DCS-12-3", "S-2024-001", "-1", "１２", "٣"):
        assert dcs_key(unrelated) == "", unrelated
    assert society_links([("DCS-001", "a"), ("DCS-002", "b")]) == {"1": "a", "2": "b"}
    assert society_links([("DCS-001", "a"), ("1", "b"), ("X", "c")]) == {}  # two societies share the key: no link


def test_screening_run_links_cases_to_a_society_with_a_prefixed_code(world, workbooks):
    with Session(world.app.state.engine) as db:
        db.get(Society, world.ids["s1"]).code = "DCS-101"
        db.commit()
    for month in ("January", "February", "March"):
        assert upload(world, "qa1", workbooks[month]).status_code == 202
    detail = get(world, f"/v1/screening-runs/{upload(world, 'qa1', workbooks['April']).json()['id']}", "qa1").json()
    assert detail["review_cases"][0]["dcs"] == "101" and detail["review_cases"][0]["society_id"] == world.ids["s1"]
    row = next(r for r in get(world, "/v1/societies", "qa1", as_of="2026-12-01").json()["societies"] if r["code"] == "DCS-101")
    assert row["milk_class_source"] in ("inferred", "supplied")


# ---------------------------------------------------------------- seed (used by the live end-to-end run)
def test_seed_builds_three_months_with_reference_readings_and_drift(tmp_path):
    import seed as seed_module

    url = f"sqlite:///{tmp_path / 'seed.db'}"
    keys = seed_module.seed(url)
    app = create_app(Settings(database_url=url, media_dir=tmp_path / "media"))
    client = TestClient(app)
    qa = {"X-API-Key": keys["union_qa"]}
    overview = client.get("/v1/overview", params={"days": 90}, headers=qa).json()
    assert overview["total_cases"] > 20 and overview["lab_confirmation"]["resolved_with_sample"] > 0
    assert overview["median_hours_to_resolve"] > 0
    assert len(client.get("/v1/reference-readings", params={"limit": 500}, headers=qa).json()) == 3 * 91
    drift = client.get("/v1/drift", params={"days": 90}, headers=qa).json()
    fat = next(u for u in drift["units"] if u["metric"] == "fat")
    assert fat["flagged"] is True and fat["detection_date"] is not None and len(fat["series"]) >= 80
    assert client.get("/v1/collections", params={"limit": 2000}, headers={"X-API-Key": keys["secretary_001"]}).json()
