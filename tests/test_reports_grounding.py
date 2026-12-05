import pytest
from reports_fixtures import full_table

from reports.grounding import GroundingConfig, render_text, untraced_digits, validate_text

T = full_table()
CAVEAT_EN = "This is a screening signal, not proof."


def check(text, **kw):
    kw.setdefault("lang", "en")
    return validate_text(text, T, **kw)


def test_clean_text_with_placeholders_passes_and_reports_ids():
    res = check(f"{{{{fact:cases_total_count}}}} cases were opened. {CAVEAT_EN}")
    assert res.ok and res.fact_ids == ["cases_total_count"]


@pytest.mark.parametrize("text", [
    "12 cases were opened.",                                 # ASCII digits
    "About 12.5% were flagged.",
    "१२ केस खुले हैं।",                                        # Devanagari digits
    "૧૨ કેસ ખુલ્લા છે.",                                        # Gujarati digits
    "Ｆｕｌｌ１２ width digits",                                # full-width digits
    "Two cases and twelve samples were opened.",            # spelled-out numbers
    "Cases rose by ² this month",                           # superscript digit
])
def test_hallucinated_numbers_are_rejected(text):
    res = check(f"{text} {CAVEAT_EN}", lang="en")
    assert not res.ok and any("digit" in e or "spells out" in e for e in res.errors)


def test_hallucinated_number_next_to_valid_placeholder():
    res = check(f"{{{{fact:cases_total_count}}}} cases, of which 3 are urgent. {CAVEAT_EN}")
    assert not res.ok and "3" in res.errors[0]


def test_unknown_fact_id_rejected():
    res = check(f"{{{{fact:cases_imaginary_count}}}} cases. {CAVEAT_EN}")
    assert not res.ok and "unknown fact ID 'cases_imaginary_count'" in res.errors[0]


def test_fact_not_offered_for_this_report_rejected():
    res = check(f"{{{{fact:records_processed}}}} {CAVEAT_EN}", allowed={"cases_total_count"})
    assert not res.ok and "not offered" in res.errors[0]


@pytest.mark.parametrize("text", ["{fact:cases_total_count}", "{{fact:cases_total_count", "{{ fact cases_total_count }}",
                                  "{{number:cases_total_count}}", "{{fact:}}"])
def test_malformed_placeholders_rejected(text):
    assert not check(f"{text} {CAVEAT_EN}").ok


def test_unknown_slot_rejected():
    assert not check(f"{{{{slot:password}}}} {CAVEAT_EN}").ok


@pytest.mark.parametrize("word", ["fraud", "Cheating", "guilty", "tampering", "culprit", "theft"])
def test_accusatory_english_rejected_everywhere(word):
    res = check(f"The society is involved in {word}. {CAVEAT_EN}")
    assert not res.ok and "accusation" in res.errors[0]


def test_adulterant_allowed_in_internal_text_but_not_farmer_text():
    text = f"Water added is not established. {CAVEAT_EN}"
    assert check(text, farmer_facing=False).ok
    assert not check(text, farmer_facing=True).ok


@pytest.mark.parametrize("lang,text", [
    ("hi", "आप पर धोखा देने का आरोप है। यह स्क्रीनिंग संकेत है, प्रमाण नहीं।"),
    ("hi", "यह धोखाधड़ी है। स्क्रीनिंग संकेत, प्रमाण नहीं।"),
    ("hi", "धोखाधड़ी है। स्क्रीनिंग संकेत, प्रमाण नहीं।"),     # decomposed ड + nukta
    ("hi", "आप दोषी हैं। स्क्रीनिंग संकेत, प्रमाण नहीं।"),
    ("hi", "दूध में मिलावट मिली। स्क्रीनिंग संकेत, प्रमाण नहीं।"),
    ("gu", "તમે છેતરપિંડી કરી છે. સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી."),
    ("gu", "તમે ગુનેગાર છો. સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી."),
    ("gu", "દૂધમાં ભેળસેળ છે. સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી."),
    ("gu", "તમને સજા થશે. સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી."),
])
def test_accusatory_hindi_and_gujarati_farmer_text_rejected(lang, text):
    res = check(text, lang=lang, farmer_facing=True)
    assert not res.ok and any("accusation" in e for e in res.errors)


def test_english_accusation_inside_hindi_farmer_text_also_rejected():
    res = check("यह fraud नहीं है। स्क्रीनिंग संकेत, प्रमाण नहीं।", lang="hi", farmer_facing=True)
    assert not res.ok


@pytest.mark.parametrize("lang,text", [
    ("en", "A screening signal was seen."),                  # no 'not proof'
    ("en", "This proves nothing."),
    ("hi", "यह एक जाँच है।"),
    ("gu", "આ એક તપાસ છે."),
])
def test_missing_caveat_rejected(lang, text):
    res = check(text, lang=lang)
    assert not res.ok and "required caveat" in res.errors[0]


def test_caveat_not_required_when_disabled_and_blocklist_is_configurable():
    assert check("A plain sentence.", require_caveat=False).ok
    cfg = GroundingConfig()
    cfg.accusation_terms = {**cfg.accusation_terms, "en": cfg.accusation_terms["en"] + ("irregular",)}
    assert not check(f"An irregular reading. {CAVEAT_EN}", cfg=cfg).ok
    assert check(f"An irregular reading. {CAVEAT_EN}").ok


def test_required_refs():
    assert not check(f"{CAVEAT_EN}", required_refs=["slot:contact"]).ok
    assert check(f"{CAVEAT_EN} Ask {{{{slot:contact}}}}.", required_refs=["slot:contact"]).ok


@pytest.mark.parametrize("text", ["See https://evil.example now", "Click [here](x)", "<b>bold</b>", "<script>x</script>"])
def test_links_and_html_rejected(text):
    assert not check(f"{text} {CAVEAT_EN}").ok


def test_render_substitutes_and_tracks_use():
    out, used, slots = render_text("{{fact:cases_total_count}} cases for {{fact:period_label}}. {{slot:contact}}", T,
                                   {"contact": "the QA desk"})
    assert out == "5 cases for 2026-04. the QA desk" and used == ["cases_total_count", "period_label"] and slots == ["contact"]
    with pytest.raises(KeyError):
        render_text("{{slot:contact}}", T, {})


def test_untraced_digits_detects_anything_not_substituted():
    out, used, _ = render_text("{{fact:cases_total_count}} cases", T)
    assert untraced_digits(out, T, used) == []
    assert untraced_digits(out + " and 7 more", T, used) == ["7"]
    assert untraced_digits("१२ more", T, []) == ["१२"]
