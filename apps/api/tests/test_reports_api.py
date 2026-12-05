import re
import sys
import uuid
from pathlib import Path

from conftest import rec
from test_api import post_batch

ROOT = Path(__file__).resolve().parents[3]  # the repository checkout that holds the `reports` package
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeModel:
    name, model, is_model, data_leaves_host = "anthropic", "fake-claude", True, True

    def __init__(self, text):
        self.text, self.calls = text, 0

    def complete(self, system, user):
        self.calls += 1
        return self.text


def make_alert(world):
    hist = [rec(i, fat=4.2 + (0.05 if i % 2 else -0.05), minutes=i * 1440) for i in range(8)]
    post_batch(world, "sec1", hist)
    assert post_batch(world, "sec1", [rec(8, fat=2.4, snf=7.4, minutes=8 * 1440)])["alerts_created"] == 1
    return world.client.get("/v1/alerts", headers=world.h("sec1")).json()[0]["id"]


def with_sample_and_lab(world, aid):
    c = world.client
    r = c.post(f"/v1/alerts/{aid}/actions", headers=world.h("sec1"),
               json={"action_id": str(uuid.uuid4()), "action": "lab_sample_taken", "sample_id": "LAB-1"})
    assert r.status_code == 200
    r = c.post("/v1/lab-results", headers=world.h("lab1"), json={
        "sample_id": "LAB-1", "test": "urea", "outcome": "within_limits", "value": 12.5, "unit": "mg/dL",
        "reported_at": "2026-11-12T10:00:00+05:30", "lab_ref": "R-9"})
    assert r.status_code == 201


def audit_rows(world, key="qa1"):
    return [a for a in world.client.get("/v1/audit", headers=world.h(key)).json() if a["action"] == "report.generate"]


def test_case_report_template_is_grounded_scoped_and_audited(world):
    aid = make_alert(world)
    with_sample_and_lab(world, aid)
    r = world.client.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid})
    assert r.status_code == 200, r.text
    out = r.json()
    md = out["markdown"]
    assert out["provenance"]["mode"] == "template" and out["review_status"] == "source"
    assert "screening signal, not proof" in md.lower()
    assert "LAB-1" in md and "within_limits" in md and "12.5 mg/dL" in md
    ids = {f["id"] for f in out["facts_used"]}
    assert any(i.endswith("_farmer_id") for i in ids) and all(f["source"] for f in out["facts_used"])
    assert f"alert:{aid}" in {f["source"] for f in out["facts_used"]}
    rows = audit_rows(world)
    assert len(rows) == 1 and rows[0]["entity_id"] == aid and rows[0]["actor_role"] == "union_qa"
    d = rows[0]["detail"]
    assert d["report_type"] == "case" and d["provider"] == "template" and d["facts_used"] == len(out["facts_used"])
    assert "markdown" not in d and "Farmer" not in str(d)  # the report text itself is never stored


def test_case_report_is_union_scoped_and_role_checked(world):
    aid = make_alert(world)
    c = world.client
    assert c.post("/v1/reports/case", headers=world.h("qa2"), json={"alert_id": aid}).status_code == 404
    for key in ("sec1", "lab1", "sec2"):
        assert c.post("/v1/reports/case", headers=world.h(key), json={"alert_id": aid}).status_code == 403
    assert c.post("/v1/reports/case", json={"alert_id": aid}).status_code == 401
    assert c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": "missing"}).status_code == 404
    assert audit_rows(world, "qa1") == [] and audit_rows(world, "qa2") == []


def test_lab_results_of_another_union_never_reach_a_report(world):
    aid = make_alert(world)
    with_sample_and_lab(world, aid)
    # union 2 happens to use the same sample label
    s2 = world.client.post("/v1/samples", headers=world.h("sec2"), json={"sample_id": "LAB-1"})
    assert s2.status_code == 201
    assert world.client.post("/v1/lab-results", headers=world.h("lab2"), json={
        "sample_id": "LAB-1", "test": "SECRET-U2-TEST", "outcome": "outside_limits",
        "reported_at": "2026-11-12T10:00:00+05:30"}).status_code == 201
    out = world.client.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid}).json()
    assert "SECRET-U2-TEST" not in out["markdown"]
    assert "outside_limits" not in {f["value"] for f in out["facts_used"]}


def test_monthly_report_scoped_to_caller_union(world):
    make_alert(world)
    c = world.client
    r = c.post("/v1/reports/monthly", headers=world.h("qa1"), json={"month": "2026-11"})
    assert r.status_code == 200, r.text
    md = r.json()["markdown"]
    facts = {f["id"]: f for f in r.json()["facts_used"]}
    assert facts["farmer_alerts_count"]["value"] == 1 and facts["alerts_status_open_count"]["value"] == 1
    assert md.startswith("# Monthly union quality report - 2026-11")
    other = c.post("/v1/reports/monthly", headers=world.h("qa2"), json={"month": "2026-11"}).json()
    assert {f["id"]: f for f in other["facts_used"]}["farmer_alerts_count"]["value"] == 0
    assert "U1" not in other["markdown"]
    empty = c.post("/v1/reports/monthly", headers=world.h("qa1"), json={"month": "2026-10"}).json()
    assert {f["id"]: f for f in empty["facts_used"]}["farmer_alerts_count"]["value"] == 0
    a = audit_rows(world)
    assert [x["detail"]["month"] for x in a] == ["2026-10", "2026-11"] or {x["detail"]["month"] for x in a} == {"2026-10", "2026-11"}
    assert all(x["detail"]["report_type"] == "monthly" for x in a)


def test_monthly_society_filter_cannot_cross_unions(world):
    make_alert(world)
    c = world.client
    assert c.post("/v1/reports/monthly", headers=world.h("qa1"), json={"month": "2026-11", "society_id": world.ids["s2"]}).status_code == 404
    ok = c.post("/v1/reports/monthly", headers=world.h("qa1"), json={"month": "2026-11", "society_id": world.ids["s1b"]})
    assert ok.status_code == 200
    assert {f["id"]: f for f in ok.json()["facts_used"]}["farmer_alerts_count"]["value"] == 0


def test_bad_requests(world):
    c = world.client
    for body in ({"month": "2026-13"}, {"month": "nov"}, {"month": "2026-11", "lang": "hi"}):
        assert c.post("/v1/reports/monthly", headers=world.h("qa1"), json=body).status_code == 422
    assert c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": "x", "lang": "gu"}).status_code == 422


def test_model_providers_must_be_enabled_by_the_deployment(world, monkeypatch):
    aid = make_alert(world)
    c = world.client
    r = c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid, "provider": "anthropic"})
    assert r.status_code == 403 and "not enabled" in r.json()["detail"]
    assert c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid, "provider": "bogus"}).status_code == 403

    world.app.state.settings.report_providers = ("template", "anthropic")
    import reports.providers as prov

    p = f"{{{{fact:alert_{aid.replace('-', '')[:8]}_date}}}}"
    good = ("### summary\nAn alert for " + p + " is a screening signal, not proof of any cause.\n"
            "### follow_up\nA re-test or laboratory check is the next step.")
    fake = FakeModel(good)
    monkeypatch.setattr(prov, "make_provider", lambda name, **kw: fake)
    r = c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid, "provider": "anthropic"})
    assert r.status_code == 200, r.text
    assert r.json()["provenance"]["mode"] == "model" and fake.calls == 1
    d = audit_rows(world)[0]["detail"]
    assert d["provider"] == "anthropic" and d["data_leaves_host"] is True and d["mode"] == "model"

    bad = FakeModel("It was fraud, 12 times.")
    monkeypatch.setattr(prov, "make_provider", lambda name, **kw: bad)
    r = c.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid, "provider": "anthropic"})
    assert r.json()["provenance"]["mode"] == "template_fallback" and bad.calls == 2
    assert "fraud" not in r.json()["markdown"] and not re.search(r"\b12 times\b", r.json()["markdown"])
    assert audit_rows(world)[0]["detail"]["mode"] == "template_fallback"


HOSTILE_RES = "Ramesh 9876543210 caught cheating, 99 litres water added"
HOSTILE_MSG = "Farmer Sunil is a thief"
HOSTILE = ["Ramesh", "9876543210", "cheating", "99 litres", "water added", "Sunil", "thief"]


def poison_alert(world, aid):
    """Simulate legacy/direct-DB free text that never passed the API enum."""
    from dcs_api.models import Alert
    from sqlalchemy.orm import Session

    with Session(world.app.state.engine) as db:
        a = db.get(Alert, aid)
        a.message, a.resolution, a.status = HOSTILE_MSG, HOSTILE_RES, "resolved"
        a.details = {**(a.details or {}), "reason_codes": [HOSTILE_MSG, "LOW_FAT_AND_SNF"]}
        db.commit()


def test_free_text_in_alert_message_and_resolution_never_reaches_case_report(world, monkeypatch):
    aid = make_alert(world)
    poison_alert(world, aid)
    r = world.client.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid})
    assert r.status_code == 200, r.text
    blob = r.json()["markdown"] + str(r.json()["facts_used"])
    assert not [h for h in HOSTILE if h in blob]
    assert "Other (free-text note kept in the audit record only)" in r.json()["markdown"]

    # model mode: the prompt must not contain it either, and the model may cite the controlled facts
    world.app.state.settings.report_providers = ("template", "anthropic")
    import reports.providers as prov

    pre = f"alert_{aid.replace('-', '')[:8]}"
    good = ("### summary\nThe alert for {{fact:%s_date}} has resolution {{fact:%s_resolution}}; this is a screening "
            "signal, not proof.\n### follow_up\nA re-test is next." % (pre, pre))
    seen = []

    class Spy(FakeModel):
        def complete(self, system, user):
            seen.append(user)
            return super().complete(system, user)

    monkeypatch.setattr(prov, "make_provider", lambda name, **kw: Spy(good))
    r = world.client.post("/v1/reports/case", headers=world.h("qa1"), json={"alert_id": aid, "provider": "anthropic"})
    assert r.status_code == 200 and r.json()["provenance"]["mode"] == "model", r.text
    assert seen and not [h for h in HOSTILE if h in seen[0]]
    assert not [h for h in HOSTILE if h in r.json()["markdown"]]


def test_resolve_action_accepts_only_the_controlled_vocabulary(world):
    aid = make_alert(world)
    def act(res):
        return world.client.post(f"/v1/alerts/{aid}/actions", headers=world.h("sec1"),
                                 json={"action_id": str(uuid.uuid4()), "action": "resolve", "resolution": res})
    assert act(HOSTILE_RES).status_code == 422
    assert act("other").status_code == 200
