import itertools
import json
import random

import pytest
from _dl_fakes import FARMER_ALERT, ScriptedBackend, case_answers

from decision_layer import (
    Answer,
    AuditLog,
    DecisionLayer,
    DecisionResponse,
    JsonlAuditSink,
    MemoryAuditSink,
    Pseudonymiser,
    SafetyPolicy,
    farmer_alert_request,
    text_request,
    verify_chain,
)
from decision_layer.baseline import engine_baseline
from decision_layer.questions import ACTION_SEVERITY, ACTIONS


def req(**over):
    return farmer_alert_request(dict(FARMER_ALERT, **over), Pseudonymiser("s"))


def decide(answers, **alert):
    r = req(**alert)
    resp = DecisionResponse(answers, "scripted", "v1")
    return SafetyPolicy().apply_case(r.state, resp)


NO_PERSIST = dict(reason_codes="LOW_FAT_AND_SNF;VOLUME_UP")  # engine: lab_sample, priority 4


def test_confident_lower_is_applied_but_capped():
    d = decide(case_answers(2, "re_test", 0.9), **NO_PERSIST)
    assert (d.engine_priority, d.engine_next_action) == (4, "lab_sample")
    assert (d.final_priority, d.final_next_action) == (2, "re_test") and d.lowered and not d.escalate_to_human


def test_low_confidence_escalates_and_keeps_engine_values():
    d = decide(case_answers(1, "monitor", 0.5), **NO_PERSIST)
    assert d.escalate_to_human and "low_confidence" in d.notes
    assert (d.final_priority, d.final_next_action) == (4, "lab_sample") and not d.lowered


def test_medium_confidence_does_not_lower_but_does_not_escalate():
    d = decide(case_answers(2, "re_test", 0.68), **NO_PERSIST)
    assert (d.final_priority, d.final_next_action) == (4, "lab_sample")
    assert not d.escalate_to_human and not d.lowered and "action_not_lowered" in d.notes


def test_layer_can_never_raise_only_route():
    d = decide(case_answers(5, "lab_sample", 0.95), score=1.05, action="re-test", reason_codes="LOW_SNF")
    assert (d.engine_priority, d.engine_next_action) == (2, "re_test")
    assert d.final_priority == 2 and d.final_next_action == "re_test"
    assert d.escalate_to_human and "layer_suggested_heavier_action_ignored" in d.notes


def test_drop_larger_than_allowed_routes_to_human_instead():
    d = decide(case_answers(1, "monitor", 0.95), **NO_PERSIST)  # lab_sample -> monitor is two steps
    assert d.final_next_action == "lab_sample" and d.escalate_to_human


def test_persistent_alert_floor():
    d = decide(case_answers(1, "re_test", 0.95), score=1.05, action="re-test", reason_codes="PERSISTENT")
    d2 = decide(case_answers(1, "monitor", 0.95), score=1.05, action="re-test", reason_codes="PERSISTENT")
    assert d.final_priority >= 3 and d2.final_next_action == "re_test" and "persistent_floor_action" in d2.notes


def test_missing_or_out_of_schema_answer_escalates():
    answers = case_answers(2, "re_test", 0.9)
    del answers["next_action"]
    d = decide(answers)
    assert d.escalate_to_human and (d.final_priority, d.final_next_action) == (d.engine_priority, d.engine_next_action)
    bad = case_answers(2, "re_test", 0.9)
    bad["next_action"] = Answer("next_action", "choice", "reject_milk", {"reject_milk": 1.0}, 1.0)
    assert decide(bad).escalate_to_human


def test_backend_review_route_escalates():
    d = decide(case_answers(2, "re_test", 0.95, meta={"route": "review"}), **NO_PERSIST)
    assert d.escalate_to_human and "backend_routed_to_review" in d.notes


def test_invariant_final_never_exceeds_engine_over_random_answers():
    rng = random.Random(0)
    policy = SafetyPolicy()
    for _ in range(400):
        alert = dict(
            FARMER_ALERT,
            score=rng.choice([1.0, 1.2, 1.4, 1.8, 3.0]),
            action=rng.choice(["re-test", "send lab sample"]),
            reason_codes=rng.choice(["LOW_SNF", "LOW_FAT_AND_SNF;PERSISTENT", "COLD_START", ""]),
            cold_start=rng.random() < 0.3,
        )
        r = farmer_alert_request(alert, Pseudonymiser("s"))
        eng_p, eng_a = engine_baseline(r.state)
        answers = case_answers(rng.randint(1, 5), rng.choice(ACTIONS), rng.choice([0.34, 0.5, 0.65, 0.8, 0.99]))
        d = policy.apply_case(r.state, DecisionResponse(answers, "scripted", "v"))
        persistent = "PERSISTENT" in r.state["engine"]["reason_codes"]
        assert d.final_next_action in ACTIONS
        assert 1 <= d.final_priority <= 5
        if not persistent:
            assert d.final_priority <= eng_p and ACTION_SEVERITY[d.final_next_action] <= ACTION_SEVERITY[eng_a]
        else:  # the only way up is the floor, and the floor never exceeds re_test / priority 3
            assert d.final_priority <= max(eng_p, policy.persistent_floor_priority)
            assert ACTION_SEVERITY[d.final_next_action] <= max(ACTION_SEVERITY[eng_a], ACTION_SEVERITY["re_test"])
        assert not (d.lowered and (d.final_priority, d.final_next_action) == (eng_p, eng_a))


def test_policy_rejects_inconsistent_thresholds():
    with pytest.raises(ValueError):
        SafetyPolicy(min_confidence=0.9, lower_min_confidence=0.5)


# ------------------------------------------------------------------ text
def triage_answers(category, conf, p_human):
    cats = ["quality_complaint", "payment_dispute", "analyser_problem", "adulteration_report", "other"]
    probs = {c: (conf if c == category else (1 - conf) / 4) for c in cats}
    return {
        "text_triage": Answer("text_triage", "choice", category, probs, conf),
        "needs_human_followup": Answer("needs_human_followup", "noul", p_human, {"false": 1 - p_human, "true": p_human}, max(p_human, 1 - p_human)),
    }


def test_text_policy_routes_never_acts():
    p = SafetyPolicy()
    low = p.apply_text(DecisionResponse(triage_answers("other", 0.4, 0.2), "b", "v"))
    assert low.escalate_to_human and low.needs_human_followup
    ok = p.apply_text(DecisionResponse(triage_answers("analyser_problem", 0.9, 0.1), "b", "v"))
    assert not ok.escalate_to_human and not ok.needs_human_followup
    always = p.apply_text(DecisionResponse(triage_answers("adulteration_report", 0.95, 0.05), "b", "v"))
    assert always.needs_human_followup and "category_always_human" in always.notes
    assert p.apply_text(DecisionResponse({}, "b", "v")).escalate_to_human


# ------------------------------------------------------------------ layer + audit
def test_layer_audits_every_decision_without_identifiers():
    sink = MemoryAuditSink()
    layer = DecisionLayer(ScriptedBackend(case_answers(2, "re_test", 0.9)), audit=AuditLog(sink))
    r = req(**NO_PERSIST)
    decision = layer.assess_case(r)
    rec = sink.records[0]
    assert rec["backend"] == "scripted" and rec["model_version"] == "scripted-1"
    assert rec["inputs_hash"] == r.inputs_hash() == decision.inputs_hash and rec["case_ref"] == r.case_ref
    assert rec["answers"]["next_action"]["probabilities"]["re_test"] == 0.9
    assert rec["outcome"]["final_next_action"] == "re_test" and rec["policy_version"]
    assert rec["audit_id"] == decision.audit_id and rec["degraded"] is False
    blob = json.dumps(rec)
    assert "F042" not in blob and "DCS001" not in blob and "fat" not in rec["inputs_hash"]


def test_text_audit_stores_hash_not_message():
    sink = MemoryAuditSink()
    layer = DecisionLayer(ScriptedBackend(text_answers=triage_answers("other", 0.9, 0.1)), audit=AuditLog(sink))
    layer.triage_text(text_request("Please call Ramesh Patel about my payment", "msg-9"))
    assert "Ramesh" not in json.dumps(sink.records[0]) and len(sink.records[0]["inputs_hash"]) == 64


def test_backend_failure_falls_back_to_rules_and_is_logged():
    sink = MemoryAuditSink()
    layer = DecisionLayer(ScriptedBackend(fail=True), audit=AuditLog(sink))
    d = layer.assess_case(req())
    assert d.degraded and d.backend == "rule" and not d.lowered
    assert (d.final_priority, d.final_next_action) == (d.engine_priority, d.engine_next_action)
    assert sink.records[0]["requested_backend"] == "scripted" and "model exploded" in sink.records[0]["error"]


def test_unavailable_backend_falls_back_too():
    from decision_layer import PplxDeciderBackend

    try:  # torch is optional; on a CUDA machine pin a device index that does not exist so the backend is unavailable
        import torch

        device = "cuda:99" if torch.cuda.is_available() else "cuda"
    except ImportError:
        device = "cuda"
    layer = DecisionLayer(PplxDeciderBackend(device=device))
    assert layer.assess_case(req()).backend == "rule"


def test_layer_preserves_order_and_length():
    layer = DecisionLayer(ScriptedBackend(case_answers(3, "re_test", 0.9)))
    reqs = [req(score=s) for s in (1.1, 1.6, 2.4)]
    out = layer.assess_cases(reqs)
    assert [o.case_ref for o in out] == [r.case_ref for r in reqs] or len({r.case_ref for r in reqs}) == 1
    assert len(out) == 3 and layer.assess_cases([]) == []


def test_audit_chain_detects_edit_and_deletion(tmp_path):
    log = AuditLog(JsonlAuditSink(tmp_path / "audit" / "dl.jsonl"))
    layer = DecisionLayer(ScriptedBackend(case_answers(2, "re_test", 0.9)), audit=log)
    for s in (1.1, 1.3, 1.5, 1.9):
        layer.assess_case(req(score=s, **NO_PERSIST))
    recs = JsonlAuditSink(tmp_path / "audit" / "dl.jsonl").read()
    assert len(recs) == 4 and verify_chain(recs)["ok"]
    edited = [dict(r) for r in recs]
    edited[1]["outcome"] = dict(edited[1]["outcome"], final_priority=1)
    assert not verify_chain(edited)["ok"]
    assert not verify_chain(recs[:1] + recs[2:])["ok"]
    # a restarted process continues the chain
    again = DecisionLayer(ScriptedBackend(case_answers(2, "re_test", 0.9)), audit=AuditLog(JsonlAuditSink(tmp_path / "audit" / "dl.jsonl")))
    again.assess_case(req())
    assert verify_chain(JsonlAuditSink(tmp_path / "audit" / "dl.jsonl").read())["ok"]


def test_from_env_defaults_to_rule_and_writes_audit(monkeypatch, tmp_path):
    monkeypatch.delenv("DECISION_LAYER_BACKEND", raising=False)
    monkeypatch.setenv("DECISION_LAYER_AUDIT", str(tmp_path / "a.jsonl"))
    layer = DecisionLayer.from_env()
    assert layer.backend.name == "rule"
    layer.assess_case(req())
    assert (tmp_path / "a.jsonl").exists()


def test_no_output_action_can_reject_or_penalise():
    from decision_layer import questions

    assert set(questions.ACTIONS) == {"re_test", "lab_sample", "monitor"}
    wire = json.dumps({k: q.to_wire() for k, q in {**questions.CASE_QUESTIONS, **questions.TEXT_QUESTIONS}.items()}).lower()
    for word in ("reject milk", "penalt", "fine ", "ban", "suspend"):
        assert word not in wire.replace("no option rejects milk or penalises", "")
    assert list(itertools.chain(questions.ACTIONS))
