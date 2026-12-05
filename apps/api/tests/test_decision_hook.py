"""Decision-layer hook: annotations on alerts, tenant scoping, audit log, failure isolation, default = rule backend."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conftest import rec  # noqa: E402
from dcs_api.config import Settings  # noqa: E402
from dcs_api.decision import build_decision_hook  # noqa: E402
from dcs_api.main import create_app  # noqa: E402
from test_api import _make_alert, post_batch  # noqa: E402


def _alerts(world, key):
    return world.client.get("/v1/alerts", headers=world.h(key)).json()


def test_default_backend_is_rule_and_alert_gets_a_decision(world):
    assert world.client.get("/healthz").json()["decision_backend"] == "rule"
    out = _make_alert(world)
    assert out["decision"]["backend"] == "rule" and out["decision"]["annotated"] == 1
    alert = _alerts(world, "sec1")[0]
    d = alert["decision"]
    assert d["backend"] == "rule" and d["model_version"] == "rule-v1" and d["degraded"] is False
    assert d["next_action"] in {"re_test", "lab_sample", "monitor"} and 1 <= d["priority"] <= 5
    assert d["escalate_to_human"] is False and d["lowered"] is False
    assert (d["priority"], d["next_action"]) == (d["engine_priority"], d["engine_next_action"])
    # the engine's own signal is untouched and the annotation is also on the detail endpoint
    assert alert["severity"] in {"watch", "review"} and "decision_layer" in alert["details"]
    assert world.client.get(f"/v1/alerts/{alert['id']}", headers=world.h("qa1")).json()["decision"] == d


def test_no_identifiers_in_the_stored_annotation(world):
    _make_alert(world)
    blob = str(_alerts(world, "sec1")[0]["decision"])
    assert "'001'" not in blob and world.ids["s1"] not in blob


def test_decisions_are_tenant_scoped(world):
    _make_alert(world)
    assert _alerts(world, "sec2") == [] and _alerts(world, "qa2") == []
    assert _alerts(world, "sec1b") == []
    assert _alerts(world, "qa1")[0]["decision"]["backend"] == "rule"


def test_ingest_audit_row_records_the_decision_summary(world):
    _make_alert(world)
    rows = world.client.get("/v1/audit", headers=world.h("qa1"), params={"entity_type": "device"}).json()
    ingest = [r for r in rows if r["action"] == "collections.ingest" and r["detail"].get("decision_layer")]
    assert len(ingest) == 1
    summary = ingest[0]["detail"]["decision_layer"]
    assert summary["backend"] == "rule" and summary["annotated"] == 1 and summary["degraded"] is False
    # the alert workflow audit trail is unchanged
    aid = _alerts(world, "sec1")[0]["id"]
    import uuid
    r = world.client.post(f"/v1/alerts/{aid}/actions", headers=world.h("sec1"),
                          json={"action_id": str(uuid.uuid4()), "action": "acknowledge"})
    assert r.status_code == 200 and r.json()["decision"]["backend"] == "rule"
    audit = world.client.get("/v1/audit", headers=world.h("qa1"), params={"entity_type": "alert", "entity_id": aid}).json()
    assert [a["action"] for a in audit] == ["alert.acknowledge"]


def test_hook_off_leaves_alerts_unannotated(tmp_path):
    from fastapi.testclient import TestClient  # noqa: F401
    app = create_app(Settings(database_url="sqlite://", media_dir=tmp_path / "m", decision_backend="off"))
    assert app.state.decision is None


def test_unknown_backend_fails_at_startup(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        create_app(Settings(database_url="sqlite://", media_dir=tmp_path / "m", decision_backend="gpt"))


def test_unavailable_model_backend_degrades_to_rule_without_failing_ingest(world):
    hook = build_decision_hook("pplx")  # no GPU / no weights here: reports unavailable
    world.app.state.decision = hook
    out = _make_alert(world)
    assert out["alerts_created"] == 1
    d = _alerts(world, "sec1")[0]["decision"]
    assert d["degraded"] is True and d["backend"] == "rule"


def test_hook_exception_never_fails_ingest(world):
    class Boom:
        backend_name = "boom"

        def annotate(self, pairs, pending=None):
            raise RuntimeError("nope")

    world.app.state.decision = Boom()
    out = _make_alert(world)
    assert out["alerts_created"] == 1 and out["decision"] == {"annotated": 0, "error": True}
    assert _alerts(world, "sec1")[0]["decision"] is None


def test_audit_file_and_cap(world, tmp_path):
    path = tmp_path / "dl.jsonl"
    world.app.state.decision = build_decision_hook("rule", audit_path=str(path), salt="s")
    _make_alert(world)
    from decision_layer import JsonlAuditSink, verify_chain
    recs = JsonlAuditSink(path).read()
    assert len(recs) == 1 and recs[0]["backend"] == "rule" and verify_chain(recs)["ok"]
    assert "'001'" not in str(recs[0]) and len(recs[0]["inputs_hash"]) == 64  # inputs are hashes, never farmer codes


def test_cap_sends_overflow_to_rule_mapping():
    from types import SimpleNamespace

    from decision_layer import Answer, Backend, DecisionResponse

    class Modelish(Backend):
        name = "modelish"

        def model_version(self):
            return "m-1"

        def _decide_many(self, requests):
            ans = {"priority": Answer("priority", "score", 1.0, {str(i): 0.2 for i in range(5)}, 0.2),
                   "next_action": Answer("next_action", "choice", "re_test", {"re_test": 0.4, "lab_sample": 0.3, "monitor": 0.3}, 0.4)}
            return [DecisionResponse(ans, self.name, "m-1") for _ in requests]

    import decision_layer as dl
    hook = build_decision_hook("rule", salt="s")
    hook.layer = dl.DecisionLayer(Modelish())
    hook.max_per_batch = 1

    def pair(code):
        a = SimpleNamespace(scorer="farmer_screening", severity="watch", score=1.4, society_id="soc", day="2026-11-03",
                            details={"action": "re-test", "reason_codes": ["LOW_SNF"], "fat_vs_usual": -0.1,
                                     "snf_vs_usual": -0.1, "clr_vs_usual": 0.0, "volume_vs_usual": 0.0})
        return a, SimpleNamespace(farmer_code=code)

    pairs = [pair("001"), pair("002")]
    summary = hook.annotate(pairs)
    first, second = (a.details["decision_layer"] for a, _ in pairs)
    assert first["backend"] == "modelish" and first["escalate_to_human"] is True  # confidence 0.2 < 0.6
    assert second["backend"] == "rule" and second["escalate_to_human"] is False  # over the cap: rule mapping
    assert summary["annotated"] == 2 and summary["escalated"] == 1


def test_missing_package_disables_the_default_hook_but_not_an_explicit_model(monkeypatch):
    import dcs_api.decision as mod
    import pytest

    def boom():
        raise ImportError("decision_layer")

    monkeypatch.setattr(mod, "_import_layer", boom)
    assert mod.build_decision_hook("rule") is None
    with pytest.raises(ImportError):
        mod.build_decision_hook("laya")


# ---------------------------------------------------------------- S6: latency budget, S3: audit after commit
import time  # noqa: E402
from types import SimpleNamespace  # noqa: E402


def _slow_model(delay):
    from decision_layer import Answer, Backend, DecisionResponse

    class Slow(Backend):
        name = "slowmodel"

        def model_version(self):
            return "slow-1"

        def _decide_many(self, requests):
            time.sleep(delay)
            ans = {"priority": Answer("priority", "score", 1.0, {"0": 0.0, "1": 1.0, "2": 0.0, "3": 0.0, "4": 0.0}, 1.0),
                   "next_action": Answer("next_action", "choice", "re_test", {"re_test": 0.9, "lab_sample": 0.05, "monitor": 0.05}, 0.9)}
            return [DecisionResponse(ans, self.name, "slow-1") for _ in requests]

    return Slow()


def _pairs(n):
    def pair(i):
        a = SimpleNamespace(scorer="farmer_screening", severity="watch", score=1.4, society_id="soc", day="2026-11-03",
                            details={"action": "re-test", "reason_codes": ["LOW_SNF"], "fat_vs_usual": -0.1,
                                     "snf_vs_usual": -0.1, "clr_vs_usual": 0.0, "volume_vs_usual": 0.0})
        return a, SimpleNamespace(farmer_code=f"{i:03d}")
    return [pair(i) for i in range(n)]


def test_model_inference_is_bounded_by_the_ingest_time_budget():
    import decision_layer as dl

    hook = build_decision_hook("rule", salt="s", budget_s=0.6)
    hook.layer = dl.DecisionLayer(_slow_model(0.4))  # 50 alerts at 5 per chunk would take 4 s unbudgeted
    pairs, pending = _pairs(50), []
    t0 = time.monotonic()
    summary = hook.annotate(pairs, pending)
    elapsed = time.monotonic() - t0
    assert elapsed < 1.5, elapsed
    ds = [a.details["decision_layer"] for a, _ in pairs]
    by_model = [d for d in ds if d["backend"] == "slowmodel"]
    late = [d for d in ds if d.get("rescore_pending")]
    assert 0 < len(by_model) <= 10 and len(late) == 50 - len(by_model) == summary["rescore_pending"]
    assert all(d["backend"] == "rule" and d["requested_backend"] == "slowmodel" for d in late)
    assert summary["annotated"] == 50 and len(pending) == 50  # every alert has exactly one prepared audit record


def test_zero_budget_never_calls_the_model_inline():
    import decision_layer as dl

    hook = build_decision_hook("rule", salt="s", budget_s=0.0)
    model = _slow_model(0.0)
    hook.layer = dl.DecisionLayer(model)
    pairs = _pairs(3)
    hook.annotate(pairs, [])
    assert all(a.details["decision_layer"]["rescore_pending"] for a, _ in pairs)


def test_rescore_pending_runs_the_model_later(world):
    from sqlalchemy.orm import Session

    import decision_layer as dl

    hook = build_decision_hook("rule", salt="s", budget_s=0.0)
    hook.layer = dl.DecisionLayer(_slow_model(0.0))
    world.app.state.decision = hook
    _make_alert(world)
    assert _alerts(world, "sec1")[0]["decision"]["rescore_pending"] is True
    with Session(world.app.state.engine) as db:
        assert hook.rescore_pending(db) == 1
    d = _alerts(world, "sec1")[0]["decision"]
    assert d["backend"] == "slowmodel" and not d.get("rescore_pending")


def test_decision_audit_is_written_only_after_the_transaction_commits(world, tmp_path, monkeypatch):
    import pytest
    from dcs_api import routes

    from decision_layer import JsonlAuditSink, verify_chain

    path = tmp_path / "dl.jsonl"
    world.app.state.decision = build_decision_hook("rule", audit_path=str(path), salt="s")
    seen = []
    real_audit = routes.audit

    def spy(*a, **kw):  # runs just before commit: nothing may have been written to the decision audit yet
        seen.append(len(JsonlAuditSink(path).read()))
        return real_audit(*a, **kw)

    monkeypatch.setattr(routes, "audit", spy)
    _make_alert(world)
    recs = JsonlAuditSink(path).read()
    assert seen == [0] or seen[0] == 0
    assert len(recs) == 1 and recs[0]["transaction"] == "committed" and verify_chain(recs)["ok"]

    def failing(*a, **kw):
        raise RuntimeError("database went away")

    monkeypatch.setattr(routes, "audit", failing)
    with pytest.raises(RuntimeError):
        post_batch(world, "sec1", [rec(9, fat=2.3, snf=7.3, minutes=9 * 1440)])
    recs = JsonlAuditSink(path).read()
    assert [r["transaction"] for r in recs] == ["committed", "rolled_back"] and verify_chain(recs)["ok"]
