"""Defence-in-depth screening of text that arrives from data (databases, CSV/JSON, CLI) rather than from code.

Free text typed by people (alert messages, resolutions, dispositions, sample IDs, society names, ...) must never reach
a report or an LLM prompt verbatim. The primary controls are controlled vocabularies (:mod:`reports.lang` reason codes,
:func:`controlled_resolution`); this module is the backstop for the text-like facts that remain (names, IDs, labels):
every ``text``/``id`` fact value is screened when it is added to the :class:`~reports.facts.FactTable` and replaced by
:data:`WITHHELD` if it looks like an accusation, a phone number, an e-mail address, a URL, a person's name
(honorific heuristic) or an overlong/numeric-heavy sentence. Detection is heuristic: it cannot recognise every personal
name, which is why free text is excluded by construction and not merely screened.
"""

from __future__ import annotations

import re
from typing import Any

from reports import lang as L

WITHHELD = "[withheld]"

RESOLUTION_CODES = {
    "cleared_on_retest": "Cleared on re-test",
    "confirmed_by_lab": "Confirmed by laboratory result",
    "normal_variation": "Normal variation",
    "instrument_or_process_issue": "Instrument or process issue",
    "farmer_unreachable": "Farmer could not be reached",
    "inconclusive": "Inconclusive",
    "other": "Other (free-text note kept in the audit record only)",
}
# Common synonyms/legacy values map onto the controlled set; anything else becomes "other".
_RESOLUTION_ALIASES = {
    "retest_normal": "cleared_on_retest", "retest_clear": "cleared_on_retest", "lab_confirmed_normal": "cleared_on_retest",
    "lab_confirmed_issue": "confirmed_by_lab", "analyser_fault": "instrument_or_process_issue",
    "analyzer_fault": "instrument_or_process_issue",
}

_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[A-Za-z]{2,}")
_URLISH_RE = re.compile(r"(https?://|www\.|<[^>]*>|javascript:|\]\()", re.IGNORECASE)
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{2}[-/]\d{2}[-/]\d{4}")
_PHONE_RE = re.compile(r"(?<![\d])(?:\+?\d{1,3}[\s\-.]?)?(?:\(?\d{2,5}\)?[\s\-.]?){1,4}\d{2,5}(?!\d)")
_MOBILE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?|0)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)")
_HONORIFIC_NAME_RE = re.compile(
    r"\b(?:mr|mrs|ms|shri|shree|smt|sri|dr|farmer|sir|madam|bhai|ben|behen|bhaiya|kumar|devi|singh)\.?\s+[A-Z][a-z]+", re.I)
_DEVANAGARI_NAME_RE = re.compile(r"(?:श्री|श्रीमती|भाई|बहन|श्રી|શ્રી|ભાઈ|બેન)\s*\S+")
_ID_OK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/ ]{0,63}$")


def _digit_count(s: str) -> int:
    return sum(ch.isdigit() for ch in s)


def has_phone(text: str) -> bool:
    t = _ISO_DATE_RE.sub(" ", text)
    if _MOBILE_RE.search(t):
        return True
    for m in _PHONE_RE.finditer(t):
        if _digit_count(m.group(0)) >= 8:
            return True
    return False


def accusation_hits(text: str) -> list[str]:
    """Accusation/penalty terms of every language in ``text`` (shared with the report validator)."""
    hay = L.norm(text)
    hits = []
    for lg in L.LANGUAGES:
        for term in L.ACCUSATION_TERMS.get(lg, ()):
            t = L.norm(term)
            if not t:
                continue
            if t.isascii():
                if re.search(r"(?<![a-z])" + re.escape(t), hay):
                    hits.append(term)
            elif t in hay:
                hits.append(term)
    return hits


def screen_text(value: str, *, unit: str = "text") -> list[str]:
    """Reasons ``value`` must not be rendered ([] = acceptable). Reasons never echo the value."""
    why: list[str] = []
    text = L.strip_invisible(value)
    if accusation_hits(text):
        why.append("accusatory_language")
    if _EMAIL_RE.search(text):
        why.append("email_address")
    if _URLISH_RE.search(text) or L.BARE_DOMAIN_RE.search(text):
        why.append("url_or_markup")
    if unit == "id":  # codes legitimately contain digit groups; only a bare phone-number-shaped ID is withheld
        if re.fullmatch(r"[\d\s+\-().]+", text) and has_phone(text):
            why.append("phone_number")
    elif has_phone(text):
        why.append("phone_number")
    if _HONORIFIC_NAME_RE.search(text) or _DEVANAGARI_NAME_RE.search(text):
        why.append("person_name")
    if unit == "text":
        words = len(text.split())
        if len(text) > 80 or words > 8:
            why.append("free_text_too_long")
        elif _digit_count(text) and words > 3:
            why.append("digits_in_sentence")
    elif unit == "id" and not _ID_OK_RE.match(text):
        why.append("unusual_identifier")
    return why


def controlled_resolution(value: Any) -> str:
    """Map any stored resolution/disposition string to the controlled vocabulary (unknown -> ``other``)."""
    if value is None:
        return "other"
    key = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")
    key = _RESOLUTION_ALIASES.get(key, key)
    return key if key in RESOLUTION_CODES else "other"


def controlled_choice(value: Any, allowed: tuple[str, ...], default: str = "other") -> str:
    key = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_") if value is not None else ""
    return key if key in allowed else default


def final_document_problems(rendered: str, slot_values=()) -> list[str]:
    """Last gate on the fully rendered body: accusation terms, e-mail, mobile numbers or links that survived substitution.
    Caller-supplied slot values (for example a contact number the operator chose to print) are removed first."""
    text = rendered
    for v in sorted({str(v) for v in slot_values if v}, key=len, reverse=True):
        text = text.replace(v, " ")
    text = L.strip_invisible(text)
    why = []
    if accusation_hits(text):
        why.append("accusatory_language")
    if _EMAIL_RE.search(text):
        why.append("email_address")
    if _URLISH_RE.search(text) or L.BARE_DOMAIN_RE.search(text):
        why.append("url_or_markup")
    if _MOBILE_RE.search(_ISO_DATE_RE.sub(" ", text)):
        why.append("phone_number")
    return why
