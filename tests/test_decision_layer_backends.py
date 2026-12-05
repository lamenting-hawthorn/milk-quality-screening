import json

import pytest
from _dl_fakes import FARMER_ALERT, FakeLayaAgent

from decision_layer import (
    BackendError,
    JevBackend,
    LayaBackend,
    PplxDeciderBackend,
    Pseudonymiser,
    RuleBackend,
    build_backend,
    farmer_alert_request,
    text_request,
)
from decision_layer.core import Question, answer_from_wire


def case_req(**over):
    return farmer_alert_request(dict(FARMER_ALERT, **over), Pseudonymiser("s"))


# ------------------------------------------------------------------ rule
def test_rule_backend_maps_engine_output_and_is_deterministic():
    b = RuleBackend()
    r1 = b.decide(case_req())
    r2 = b.decide(case_req())
    assert r1.answers["next_action"].value == "lab_sample"
    assert r1.answers["priority"].value == 4.0  # score 1.82 -> priority 4, +1 for PERSISTENT -> 5 (0-based 4)
    assert {k: v.to_dict() for k, v in r1.answers.items()} == {k: v.to_dict() for k, v in r2.answers.items()}
    assert b.available()[0] and not b.produces_probabilities and not b.sends_data_off_premises
    low = b.decide(case_req(score=1.05, reason_codes="LOW_FAT_SNF_NOT_LOW", action="re-test"))
    assert low.answers["next_action"].value == "re_test" and low.answers["priority"].value == 1.0


@pytest.mark.parametrize(
    "text,category",
    [
        ("The analyser at our society shows wrong readings", "analyser_problem"),
        ("someone is adding water, mixing urea", "adulteration_report"),
        ("मेरा भुगतान नहीं मिला, हिसाब देखें", "payment_dispute"),
        ("ફેટ ઓછું છે, દૂધ ખાટું કહ્યું", "quality_complaint"),
        ("What time is the van coming?", "other"),
    ],
)
def test_rule_triage_three_languages(text, category):
    resp = RuleBackend().decide(text_request(text))
    assert resp.answers["text_triage"].value == category
    if category == "other":
        assert resp.answers["text_triage"].confidence < 0.6  # below the escalation threshold by design


# ------------------------------------------------------------------ laya (fake agent, no model)
def test_laya_backend_uses_documented_api_and_subfolders():
    case_agent, text_agent = FakeLayaAgent(choice="re_test", level=2), FakeLayaAgent(choice="payment_dispute")
    b = LayaBackend(agents={"case": case_agent, "text": text_agent}, batch_size=4)
    out = b.decide_many([case_req(), case_req(score=1.2), text_request("my payment is late")])
    assert [r.backend for r in out] == ["laya"] * 3
    assert len(case_agent.calls) == 1 and len(text_agent.calls) == 1  # grouped by question set, one call each
    call = case_agent.calls[0]
    assert len(call["states"]) == 2 and call["batch_size"] == 4
    assert call["questions"]["next_action"]["criteria"].keys() == {"re_test", "lab_sample", "monitor"}
    assert "F042" not in call["states"][0]  # the model only sees the identifier-free text
    assert out[0].answers["next_action"].value == "re_test" and out[0].answers["priority"].value == 2.0
    assert out[2].answers["text_triage"].value == "payment_dispute"
    assert 0 < out[0].answers["next_action"].confidence <= 1
    assert "abc12345" in b.model_version() and "typed-decisions" in b.model_version()


def test_laya_backend_maps_vega_route_into_meta():
    class Vega(FakeLayaAgent):
        def predict_batch(self, states, questions, **kw):
            res = super().predict_batch(states, questions, **kw)
            for r in res:
                for a in r["answers"].values():
                    a["route"] = "review"
            return res

    resp = LayaBackend(agents={"case": Vega(), "text": Vega()}).decide(case_req())
    assert resp.answers["priority"].meta["route"] == "review"


def test_laya_backend_unavailable_without_package(monkeypatch):
    import importlib.util as iu

    monkeypatch.setattr(iu, "find_spec", lambda name, *a, **k: None if name in ("laya", "torch") else object())
    ok, reason = LayaBackend().available()
    assert not ok and "laya" in reason
    with pytest.raises(BackendError):
        LayaBackend().decide(case_req())


def test_laya_backend_rejects_out_of_schema_agent_answers():
    class Bad(FakeLayaAgent):
        def predict_batch(self, states, questions, **kw):
            res = super().predict_batch(states, questions, **kw)
            res[0]["answers"]["next_action"]["choice"] = "reject_milk"
            return res

    with pytest.raises(BackendError, match="reject_milk"):
        LayaBackend(agents={"case": Bad(), "text": Bad()}).decide(case_req())


# ------------------------------------------------------------------ pplx (fake decider, no GPU)
class FakeDecider:
    def __init__(self):
        self.requests = []

    def decide(self, requests):
        self.requests.append(requests)
        out = []
        for r in requests:
            ans = {}
            for qid, q in r["questions"].items():
                if q["type"] == "choice":
                    labels = list(q["criteria"])
                    ans[qid] = {"type": "choice", "choice": labels[0], "probabilities": {k: (0.7 if i == 0 else 0.3 / (len(labels) - 1)) for i, k in enumerate(labels)}, "confidence": 0.7}
                elif q["type"] == "score":
                    n = len(q["criteria"])
                    ans[qid] = {"type": "score", "score": (n - 1) / 2, "probabilities": {str(i): 1 / n for i in range(n)}, "confidence": 0.2}
                else:
                    ans[qid] = {"type": "noul", "noul": 0.3}
            out.append({"answers": ans, "usage": {}})
        return out


def test_pplx_sends_one_question_per_request_by_default():
    fake = FakeDecider()
    b = PplxDeciderBackend(decider=fake, model_revision="0123456789abcdef")
    resp = b.decide(case_req())
    sent = fake.requests[0]
    assert len(sent) == 2 and all(len(r["questions"]) == 1 for r in sent)  # model card: independent answers
    assert set(resp.answers) == {"priority", "next_action"} and "0123456789ab" in resp.model_version
    joint = PplxDeciderBackend(decider=FakeDecider(), one_question_per_request=False)
    joint.decide(case_req())
    assert len(joint._decider.requests[0]) == 1


def test_pplx_skips_gracefully_without_gpu():
    ok, reason = PplxDeciderBackend(device="cuda").available()
    if ok:  # a machine that really has a GPU: nothing to assert about the skip path
        pytest.skip("CUDA available")
    assert reason
    with pytest.raises(BackendError):
        PplxDeciderBackend(device="cuda").decide(case_req())


# ------------------------------------------------------------------ jev (fake transport, no network)
def jev_transport(sent):
    def transport(body):
        sent.append(body)
        answers = {}
        for qid, q in body["questions"].items():
            if q["type"] == "choice":
                labels = list(q["criteria"])
                answers[qid] = {"type": "choice", "choice": labels[0], "confidence": 0.9,
                                "probabilities": {k: (0.9 if i == 0 else 0.1 / (len(labels) - 1)) for i, k in enumerate(labels)}}
            elif q["type"] == "score":
                n = len(q["criteria"])
                answers[qid] = {"type": "score", "score": 3.0, "confidence": 0.9, "legend": {},
                                "probabilities": {str(i): (0.9 if i == 3 else 0.1 / (n - 1)) for i in range(n)}}
        return {"model": "jev-1.14.0", "answers": answers, "usage": {"input_tokens": 100, "output_tokens": 5}}

    return transport


def test_jev_is_off_unless_cloud_use_is_acknowledged(monkeypatch):
    monkeypatch.delenv("DECISION_LAYER_ALLOW_CLOUD", raising=False)
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    ok, reason = JevBackend().available()
    assert not ok and "leave the union" in reason
    sent = []
    with pytest.raises(BackendError):
        JevBackend(transport=jev_transport(sent)).decide(case_req())
    assert sent == []  # nothing was transmitted


def test_jev_needs_key_and_records_answering_version(monkeypatch):
    monkeypatch.setenv("DECISION_LAYER_ALLOW_CLOUD", "1")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    assert not JevBackend().available()[0]
    sent = []
    b = JevBackend(transport=jev_transport(sent), model="jev-latest")
    resp = b.decide(case_req())
    assert sent[0]["model"] == "jev-latest" and "F042" not in sent[0]["state"]
    assert resp.model_version == "jev-1.14.0" and b.sends_data_off_premises
    assert resp.answers["priority"].value == 3.0


def test_build_backend_registry():
    assert build_backend("rule").name == "rule" and build_backend(" LAYA ").name == "laya"
    with pytest.raises(ValueError):
        build_backend("gpt")


def test_answer_from_wire_validates():
    q = Question("c", "choice", "?", {"a": "x", "b": "y"})
    assert answer_from_wire(q, {"choice": "a", "probabilities": {"a": 0.6, "b": 0.4}}).confidence == 0.6
    for bad in ({"choice": "z", "probabilities": {"a": 1.0}}, {"probabilities": {}}, {"choice": "a", "probabilities": {"q": 1}}):
        with pytest.raises(BackendError):
            answer_from_wire(q, bad)
    n = Question("n", "noul", "?")
    with pytest.raises(BackendError):
        answer_from_wire(n, {"noul": 1.5})
    assert json.dumps(answer_from_wire(n, {"noul": 0.25}).to_dict())


# ---------------------------------------------------------------- S2: wire-answer validation
import math  # noqa: E402

from decision_layer.core import BackendError, DecisionResponse, InvalidAnswerError  # noqa: E402

CHOICE_Q = Question("c", "choice", "x", {"a": "A", "b": "B"})
SCORE_Q = Question("s", "score", "x", ("l0", "l1", "l2"))


@pytest.mark.parametrize("wire", [
    {"choice": "a", "probabilities": {"a": float("nan"), "b": 0.5}},
    {"choice": "a", "probabilities": {"a": float("inf"), "b": 0.0}},
    {"choice": "a", "probabilities": {"a": 1.5, "b": -0.5}},
    {"choice": "a", "probabilities": {"a": 0.2, "b": 0.2}},
    {"choice": "a", "probabilities": {"a": 0.9, "b": 0.9}},
    {"choice": "a", "probabilities": {}},
    {"choice": "z", "probabilities": {"a": 0.5, "b": 0.5}},
    {"choice": "a", "probabilities": {"a": 0.5, "zz": 0.5}},
])
def test_invalid_choice_answers_are_rejected(wire):
    with pytest.raises(InvalidAnswerError):
        answer_from_wire(CHOICE_Q, wire)


@pytest.mark.parametrize("wire", [
    {"score": float("nan"), "probabilities": {"0": 0.5, "1": 0.5}},
    {"score": 1.9, "probabilities": {"0": 0.9, "1": 0.1}},  # inconsistent with the probabilities (expected 0.1)
    {"score": 0.0, "probabilities": {"0": 0.3, "1": 0.3}},  # does not sum to 1
    {"score": 0.5, "probabilities": {"0": 0.5, "7": 0.5}},  # level out of range
    {"score": 3.0, "probabilities": {"0": 0.0, "1": 0.0, "2": 1.0}},
    {"score": 1.0, "probabilities": {"0": 2.0, "1": -1.0}},
])
def test_invalid_score_answers_are_rejected(wire):
    with pytest.raises(InvalidAnswerError):
        answer_from_wire(SCORE_Q, wire)


def test_valid_answers_still_pass_and_noul_rejects_nan():
    assert answer_from_wire(CHOICE_Q, {"choice": "a", "probabilities": {"a": 0.7, "b": 0.3}}).confidence == 0.7
    ok = answer_from_wire(SCORE_Q, {"score": 1.0, "probabilities": {"0": 0.25, "1": 0.5, "2": 0.25}})
    assert ok.value == 1.0
    for bad in (float("nan"), 2.0, -0.1, math.inf):
        with pytest.raises(InvalidAnswerError):
            answer_from_wire(Question("n", "noul", "x"), {"noul": bad})
    assert issubclass(InvalidAnswerError, BackendError)


def test_invalid_backend_answer_falls_back_to_rules_and_escalates():
    from _dl_fakes import FARMER_ALERT

    from decision_layer import DecisionLayer, Pseudonymiser, farmer_alert_request
    from decision_layer.backends.base import Backend

    class Broken(Backend):
        name = "broken"

        def model_version(self):
            return "b"

        def _decide_many(self, requests):
            return [DecisionResponse({"x": answer_from_wire(CHOICE_Q, {"choice": "a", "probabilities": {"a": 9, "b": 0}})},
                                     "broken", "b") for _ in requests]

    layer = DecisionLayer(Broken())
    d = layer.assess_case(farmer_alert_request(FARMER_ALERT, Pseudonymiser("s")))
    assert d.degraded and d.escalate_to_human and "backend_returned_invalid_answer" in d.notes
    assert d.backend == "rule" and not d.lowered
