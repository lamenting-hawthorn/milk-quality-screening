import json

from _dl_fakes import FARMER_ALERT

from decision_layer import (
    Pseudonymiser,
    farmer_alert_request,
    redact_text,
    signal_request,
    society_case_request,
    text_request,
)
from decision_layer.serialise import render_state


def test_farmer_state_is_minimal_and_identifier_free():
    req = farmer_alert_request(FARMER_ALERT, Pseudonymiser("s"))
    dumped = json.dumps(req.state) + req.state_text()
    for forbidden in ("DCS001", "F042", "2025-11-03", "society_id", "farmer_id"):
        assert forbidden not in dumped
    assert req.state["engine"]["action"] == "lab_sample"
    assert req.state["engine"]["reason_codes"] == ["LOW_FAT_AND_SNF", "PERSISTENT", "VOLUME_UP"]
    assert req.state["deviation_pct"] == {"fat": -9.0, "snf": -8.8, "clr": -5.0, "volume": 11.0}
    assert "fat -9%" in req.state_text() and "volume +11%" in req.state_text()
    assert set(req.state) == {"case_type", "engine", "deviation_pct", "flags"}


def test_case_ref_is_pseudonymous_keyed_and_stable():
    a = farmer_alert_request(FARMER_ALERT, Pseudonymiser("salt-1")).case_ref
    assert a == farmer_alert_request(FARMER_ALERT, Pseudonymiser("salt-1")).case_ref
    assert a != farmer_alert_request(FARMER_ALERT, Pseudonymiser("salt-2")).case_ref
    assert "F042" not in a and "DCS001" not in a and a.startswith("F-")
    other = dict(FARMER_ALERT, farmer_id="F043")
    assert a != farmer_alert_request(other, Pseudonymiser("salt-1")).case_ref


def test_unsalted_pseudonymiser_is_marked_unstable(monkeypatch):
    monkeypatch.delenv("DECISION_LAYER_SALT", raising=False)
    assert Pseudonymiser().stable is False
    monkeypatch.setenv("DECISION_LAYER_SALT", "x")
    assert Pseudonymiser().stable is True


def test_society_case_drops_names_and_vehicle():
    case = {
        "case_id": "abc", "facility": "Sabarkantha Dairy", "dcs": "S-17", "society_name": "Ramesh Patel Cooperative",
        "screening_date": "2026-01-02", "screening_category": "LOW_DENSITY_COMPOSITION_SCREEN", "priority": "RESAMPLE",
        "case_scope": "ROUTE", "vehicle": "KA-01-AB-1234", "societies_affected": 3, "pct_flagged": 42.5,
        "pattern_type": "ROUTE_CLUSTER",
    }
    req = society_case_request(case, Pseudonymiser("s"))
    blob = json.dumps(req.state) + req.state_text() + req.case_ref
    for needle in ("Sabarkantha", "Ramesh", "KA-01", "S-17"):
        assert needle not in blob
    assert req.state["engine"]["action"] == "lab_sample" and req.state["scope"] == "ROUTE"
    assert "3 societies" in req.state_text()


def test_signal_request_for_both_scorers():
    ids = dict(society_id="soc-uuid", farmer_code="001", day="2026-11-03", pseudonymiser=Pseudonymiser("s"))
    farmer = signal_request(
        scorer="farmer_screening", severity="review", score=1.9, **ids,
        details={"action": "send lab sample", "reason_codes": ["LOW_SNF"], "rank_in_society_day": 2, "cold_start": False,
                 "society_shift_day": True, "fat_vs_usual": -0.02, "snf_vs_usual": -0.1, "clr_vs_usual": 0.0,
                 "volume_vs_usual": 0.0},
    )
    assert farmer.state["engine"]["action"] == "lab_sample" and farmer.state["flags"]["society_shift_day"] is True
    stub = signal_request(
        scorer="per_farmer_deviation", severity="watch", score=7.0, **ids,
        details={"metrics": [{"metric": "fat_pct", "value": 2.4, "median": 4.2, "robust_z": -9.0}]},
    )
    assert stub.state["engine"]["action"] == "re_test"  # watch -> re-test
    assert stub.state["engine"]["score"] == 2.0  # 7.0 / 3.5: 1.0 is the alert threshold
    assert stub.state["deviation_pct"]["fat"] < -40
    assert "soc-uuid" not in stub.state_text() and "001" not in json.dumps(stub.state)


def test_inputs_hash_is_deterministic_and_changes_with_content():
    a = farmer_alert_request(FARMER_ALERT, Pseudonymiser("s"))
    b = farmer_alert_request(FARMER_ALERT, Pseudonymiser("other-salt"))
    assert a.inputs_hash() == b.inputs_hash()  # the hash covers what the model sees, not the audit reference
    c = farmer_alert_request(dict(FARMER_ALERT, score=1.1), Pseudonymiser("s"))
    assert a.inputs_hash() != c.inputs_hash() and len(a.inputs_hash()) == 64


def test_redact_text_removes_contact_details_in_three_scripts():
    text = "Call me on +91 98765 43210 or 98765-43210, aadhaar 123456789012, mail ramesh@example.com. फोन ९८७६५४३२१०"
    out = redact_text(text)
    assert "98765" not in out and "123456789012" not in out and "@" not in out and "९८७६५" not in out
    assert "[phone]" in out and "[email]" in out
    assert redact_text("a" * 5000, max_chars=100) == "a" * 100
    req = text_request("ફોન ૯૮૭૬૫૪૩૨૧૦ પર કૉલ કરો", source_ref="msg-1")
    assert "૯૮૭૬" not in req.state and req.kind == "text"


def test_render_state_is_deterministic():
    state = farmer_alert_request(FARMER_ALERT, Pseudonymiser("s")).state
    assert render_state(state) == render_state(dict(state))
