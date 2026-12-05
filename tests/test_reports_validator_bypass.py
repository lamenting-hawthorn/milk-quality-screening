"""S4: bypasses found in review of the grounding validator. Each must now be rejected."""

import pytest
from reports_fixtures import full_table

from reports.grounding import validate_text

T = full_table()
P = "{{fact:period_label}}"


def bad(text, lang="en", farmer=False):
    return not validate_text(text, T, lang=lang, farmer_facing=farmer, require_caveat=False).ok


def good(text, lang="en"):
    return validate_text(text, T, lang=lang, require_caveat=False).ok


@pytest.mark.parametrize("text", [
    "The farmer will che​at again", "a th‍ief", "fr⁠aud", "chéat", "ｃｈｅａｔ", "‮thief",
    "a thіef",  # Cyrillic i
    "It was fraud­",
])
def test_invisible_combining_fullwidth_and_lookalike_characters_do_not_hide_accusations(text):
    assert bad(text)


@pytest.mark.parametrize("text", [
    "zero readings", "one sample", "a single sample", "eleven samples", "thirty-five samples", "thirtyfive samples",
    "Thirtyfive samples", "the first sample", "the third check", "tenth day", "hundreds of litres", "thousands", "a dozen",
    "twenty one", "th​ree", "nineteen", "forty", "lakhs of litres",
])
def test_english_number_words_are_rejected(text):
    assert bad(text)


@pytest.mark.parametrize("text,lang", [
    ("ग्यारह नमूने", "hi"), ("बीस नमूने", "hi"), ("एक नमूना", "hi"), ("शून्य", "hi"), ("पचास", "hi"),
    ("અગિયાર નમૂના", "gu"), ("વીસ નમૂના", "gu"), ("એક નમૂનો", "gu"), ("સિત્તેર", "gu"),
])
def test_hindi_and_gujarati_number_words_are_rejected(text, lang):
    assert bad(text, lang)
    assert bad(text, "en")  # numeral words of every supported language are checked whatever the report language


@pytest.mark.parametrize("text", [
    "see evil.com/x", "go to evil.com", "mail me at a@b.co", f"evil.com/{P}", f"{P}/path", f"x.{P}",
    f"{P}.com", f"user@{P}", "http://evil", "WWW.evil.org", "bit.ly/abc", f"a/{P}",
])
def test_bare_domains_and_placeholders_inside_urls_or_paths_are_rejected(text):
    assert bad(text)


@pytest.mark.parametrize("word", ["swindled", "swindler", "forged papers", "deliberately", "intentionally", "adulterator",
                                  "knowingly", "conspiracy", "bribed", "embezzled"])
def test_extended_accusation_terms(word):
    assert bad(f"The farmer {word}.")


def test_digits_hidden_by_invisible_characters_or_fullwidth_forms_are_rejected():
    assert bad("about 1​2 samples")
    assert bad("about ３ samples")


def test_normal_prose_with_placeholders_still_passes():
    assert good(f"For {P} the screening is a screening signal, not proof. Report (see {P}). Next: re-test.")
    assert good(f"Share {P}% of societies; value {P}, then {P}.")


def test_farmer_template_only_mode_never_calls_the_model():
    from reports.grounding import GroundingConfig
    from reports.writer import generate_report

    class M:
        name, model, is_model, data_leaves_host = "fake", "m", True, True
        calls = 0

        def complete(self, s, u):
            M.calls += 1
            return "x"

    rep = generate_report("farmer", T, provider=M(), lang="en", subject=T.alerts[0],
                          config=GroundingConfig(farmer_template_only=True))
    assert M.calls == 0 and rep.provenance["mode"] == "template" and rep.provenance["data_leaves_host"] is False
