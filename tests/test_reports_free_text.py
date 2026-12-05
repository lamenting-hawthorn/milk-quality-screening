"""B1/B2 regression: free text from the database/engine never reaches a report or an LLM prompt."""

import pytest
from reports_fixtures import make_bundle, make_cases, make_engine_alerts

from reports.facts import FactTable, add_alerts, build_fact_table
from reports.writer import generate_report

RESOLUTION = "Ramesh 9876543210 caught cheating, 99 litres water added"
MESSAGE = "Farmer Sunil is a thief"
BAD_STRINGS = ["Ramesh", "9876543210", "cheating", "99 litres", "water added", "Sunil", "thief", "Farmer Sunil"]


def hostile_api_alert(**over):
    row = {"id": "abcdef12-0000", "society_code": "S1", "farmer_code": "001", "day": "2026-11-02", "kind": "composition",
           "severity": "review", "score": 3.5, "message": MESSAGE, "status": "resolved", "resolution": RESOLUTION,
           "sample_id": "LAB-1", "reason_codes": "LOW_FAT_AND_SNF;PERSISTENT"}
    row.update(over)
    return row


def table_with_hostile_alert(**over):
    t = FactTable()
    add_alerts(t, [hostile_api_alert(**over)], flavor="api")
    return t


class Recorder:
    name, model, is_model, data_leaves_host = "fake", "fake-1", True, False

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def complete(self, system, user):
        self.calls.append((system, user))
        return self.reply


def assert_clean(text):
    for bad in BAD_STRINGS:
        assert bad not in text, bad


def test_free_text_never_becomes_a_fact():
    t = table_with_hostile_alert()
    blob = " ".join(f.display + str(f.value) for f in t.facts.values())
    assert_clean(blob)
    p = t.alerts[0]
    assert t.value(f"{p}_resolution") == "other"  # unknown text collapses to the controlled "other"
    assert not any(k.endswith("_reason") or k.endswith("_message") for k in t.facts)
    assert "PERSISTENT" in t.value(f"{p}_reason_codes")


@pytest.mark.parametrize("rtype,lang", [("case", "en"), ("farmer", "en"), ("farmer", "hi"), ("farmer", "gu"),
                                        ("monthly", "en")])
def test_template_reports_have_no_free_text(rtype, lang):
    t = table_with_hostile_alert()
    t.add("period_label", "Reporting period", "2026-11", "text", "request")
    rep = generate_report(rtype, t, lang=lang, subject=t.alerts[0] if rtype == "farmer" else None)
    assert rep.provenance["mode"] == "template"
    assert_clean(rep.to_markdown())


@pytest.mark.parametrize("lang", ["en", "hi", "gu"])
def test_reason_wording_is_fixed_validator_clean_and_machine_flagged(lang):
    from reports import lang as L
    from reports.grounding import validate_text

    for code, sentence in L.REASON_TEXT[lang].items():
        res = validate_text(sentence + " screening signal, not proof" if lang == "en" else sentence, FactTable(), lang=lang,
                            farmer_facing=True, require_caveat=False)
        assert res.ok, (code, res.errors)
    assert set(L.REASON_TEXT[lang]) == set(L.REASON_TEXT["en"])


def test_model_mode_prompt_and_output_have_no_free_text():
    t = table_with_hostile_alert()
    p = t.alerts[0]
    reply = ("### summary\nThe alert for {{fact:%s_date}} has resolution {{fact:%s_resolution}} and reasons "
             "{{fact:%s_reason_codes}}; this is a screening signal, not proof.\n### follow_up\nA re-test is next." % (p, p, p))
    model = Recorder(reply)
    rep = generate_report("case", t, provider=model, lang="en")
    assert rep.provenance["mode"] == "model"
    assert_clean(model.calls[0][1])  # B2: nothing hostile was ever in the user prompt (facts block)
    assert not any(x in model.calls[0][0] for x in ("Ramesh", "9876543210", "Sunil", "99 litres"))  # nor the system prompt
    assert_clean(rep.to_markdown())
    assert "Other (free-text note kept in the audit record only)" in rep.to_markdown()


def test_legacy_synonym_resolution_maps_to_controlled_category():
    t = table_with_hostile_alert(resolution="retest_clear")
    assert t.value(f"{t.alerts[0]}_resolution") == "cleared_on_retest"


def test_engine_free_text_reason_and_caveat_are_ignored_but_codes_render_in_fixed_wording():
    alerts = make_engine_alerts()
    alerts[0]["reason"] = f"{MESSAGE}; {RESOLUTION}"
    alerts[0]["caveat"] = RESOLUTION
    b = make_bundle()
    t = build_fact_table(b, review_cases=make_cases(b), farmer_alerts=alerts)
    assert_clean(" ".join(f.display for f in t.facts.values()))
    rep = generate_report("case", t, lang="en", subject=t.alerts[0])
    md = rep.to_markdown()
    assert_clean(md)
    assert "fat and SNF were both lower than this farmer's usual" in md


def test_unknown_reason_codes_are_dropped_not_echoed():
    t = table_with_hostile_alert(reason_codes=f"{MESSAGE};LOW_SNF;{RESOLUTION}")
    assert t.value(f"{t.alerts[0]}_reason_codes") == ("LOW_SNF",)


@pytest.mark.parametrize("value,reason", [
    ("Farmer Sunil is a thief", "accusatory_language"),
    ("call 9876543210 now", "phone_number"),
    ("+91 98765 43210", "phone_number"),
    ("mail ramesh@example.com", "email_address"),
    ("see evil.com/x", "url_or_markup"),
    ("Shri Ramesh Patel", "person_name"),
])
def test_defence_in_depth_withholds_text_fact_values(value, reason):
    t = FactTable()
    f = t.add("x_name", "Society name", value, "text", "src")
    assert f.display == "[withheld]" and f.value == "[withheld]"
    assert reason in t.meta["withheld_facts"]["x_name"]
    assert value not in str(t.meta)  # the reason is recorded, never the value


def test_defence_in_depth_withholds_bare_phone_id_and_long_sentences_but_keeps_normal_values():
    t = FactTable()
    assert t.add("a", "id", "9876543210", "id", "s").display == "[withheld]"
    assert t.add("b", "id", "COC-2026-0042", "id", "s").display == "COC-2026-0042"
    assert t.add("c", "t", "Society 12", "text", "s").display == "Society 12"
    assert t.add("d", "t", "2026-11", "text", "s").display == "2026-11"
    assert t.add("e", "t", "99 litres of something odd went missing", "text", "s").display == "[withheld]"
    assert t.add("f", "t", "x" * 200, "text", "s").display == "[withheld]"


def test_unknown_kind_status_severity_do_not_pass_through():
    t = table_with_hostile_alert(kind="Farmer Sunil is a thief", severity=MESSAGE, status=RESOLUTION)
    p = t.alerts[0]
    assert t.value(f"{p}_action") == "other" and t.value(f"{p}_severity") == "other" and t.value(f"{p}_status") == "other"
