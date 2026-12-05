"""Grounding contract: placeholders, substitution and the validator.

The model writes prose containing ``{{fact:ID}}`` (and ``{{slot:name}}`` for caller-supplied text such as a contact
placeholder) and never types a figure. This module:

* parses placeholders and substitutes ``Fact.display`` (:func:`render_text`);
* validates model text (:func:`validate_text`): no digits of any script, no spelled-out numbers, no unknown or
  out-of-scope fact IDs, no malformed braces, no URLs/HTML, no accusatory language, required caveats present and
  required references used;
* re-checks a rendered document (:func:`untraced_digits`): after removing every substituted fact/slot value, no digit
  may remain.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Mapping

from reports import lang as L
from reports.facts import FactTable

PLACEHOLDER_RE = re.compile(r"\{\{\s*(fact|slot)\s*:\s*([A-Za-z0-9_.\-]+)\s*\}\}")
URL_RE = re.compile(r"(https?://|www\.|<\s*/?\s*[a-zA-Z][^>]*>|\]\(|javascript:|data:|mailto:|[^\s@]+@[^\s@]+\.[a-z]{2,})", re.IGNORECASE)
# a placeholder glued to a path/query/host character would let substituted text complete a link ("evil.com/{{fact:x}}")
PLACEHOLDER_IN_URL_RE = re.compile(r"[/\\@?=&#%]\s?\{\{|\}\}\s?[/\\@?=&#]|[A-Za-z0-9]\.\{\{|\}\}\.[A-Za-z]|[A-Za-z0-9]\{\{|\}\}[A-Za-z0-9]")
WORD_SPLIT_RE = re.compile(r"[\s,.;:!?()\[\]\"'“”‘’।|/\-–—*_#>]+")

ALLOWED_SLOTS = ("contact", "farmer_name")


@dataclass
class GroundingConfig:
    """Everything configurable about validation. Defaults come from :mod:`reports.lang`."""

    accusation_terms: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(L.ACCUSATION_TERMS))
    farmer_extra_terms: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(L.FARMER_EXTRA_TERMS))
    caveats: dict[str, tuple[tuple[str, ...], ...]] = field(default_factory=lambda: dict(L.CAVEATS))
    number_words: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(L.NUMBER_WORDS))
    block_all_languages_for_farmer: bool = True  # also check the other two languages' lists in farmer text
    max_retries: int = 1
    # Farmer notices written by a model are only checked negatively (blocklist, digits, number words, caveat). Set True
    # to make farmer-facing reports use the reviewed template sentences only (the positive "approved wording" control).
    farmer_template_only: bool = False

    def blocklist(self, lang: str, farmer_facing: bool) -> list[str]:
        langs = list(L.LANGUAGES) if (farmer_facing and self.block_all_languages_for_farmer) else [lang, "en"]
        terms: list[str] = []
        for lg in dict.fromkeys(langs):
            terms += list(self.accusation_terms.get(lg, ()))
            if farmer_facing:
                terms += list(self.farmer_extra_terms.get(lg, ()))
        return terms


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    fact_ids: list[str] = field(default_factory=list)
    slots: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def placeholders(text: str) -> list[tuple[str, str]]:
    return [(m.group(1), m.group(2)) for m in PLACEHOLDER_RE.finditer(text)]


def _is_numeric_char(ch: str) -> bool:
    cat = unicodedata.category(ch)
    return cat in ("Nd", "No", "Nl")


def _term_hits(text: str, terms: Iterable[str]) -> list[str]:
    hay = L.norm(text)
    hits = []
    for term in terms:
        t = L.norm(term)
        if not t:
            continue
        if t.isascii():
            if re.search(r"(?<![a-z])" + re.escape(t), hay):
                hits.append(term)
        elif t in hay:
            hits.append(term)
    return hits


def validate_text(
    text: str,
    table: FactTable,
    *,
    lang: str = "en",
    farmer_facing: bool = False,
    allowed: Iterable[str] | None = None,
    require_caveat: bool = True,
    required_refs: Iterable[str] = (),
    cfg: GroundingConfig | None = None,
    label: str = "text",
) -> ValidationResult:
    """Validate model-written ``text``. ``allowed`` restricts fact IDs to those offered to the model."""
    cfg = cfg or GroundingConfig()
    res = ValidationResult()
    err = res.errors
    allowed_set = set(allowed) if allowed is not None else None
    stripped = text
    for kind, name in placeholders(text):
        if kind == "slot":
            if name not in ALLOWED_SLOTS:
                err.append(f"[{label}] unknown slot '{name}' (allowed: {', '.join(ALLOWED_SLOTS)})")
            elif name not in res.slots:
                res.slots.append(name)
        else:
            if name not in table:
                err.append(f"[{label}] unknown fact ID '{name}'")
            elif allowed_set is not None and name not in allowed_set:
                err.append(f"[{label}] fact ID '{name}' exists but was not offered for this report")
            elif name not in res.fact_ids:
                res.fact_ids.append(name)
    if PLACEHOLDER_IN_URL_RE.search(text):
        err.append(f"[{label}] a placeholder is attached to a path, host or word; keep placeholders separate from other text")
    text = L.strip_invisible(text)  # zero-width / bidi characters cannot hide digits, words or links
    stripped = PLACEHOLDER_RE.sub(" ", text)
    if "{{" in stripped or "}}" in stripped or re.search(r"\{[^{}]*\}", stripped):
        err.append(f"[{label}] malformed placeholder: use exactly {{{{fact:ID}}}} with an ID from the list")
    digits = sorted({ch for ch in stripped if _is_numeric_char(ch)})
    if digits:
        found = re.findall(r"\S*[" + "".join(re.escape(d) for d in digits) + r"]\S*", stripped)
        err.append(f"[{label}] contains digits you typed yourself ({', '.join(dict.fromkeys(found))[:120]}); "
                   "every number, date, count and ID must be a {{fact:ID}} placeholder")
    tokens = {L.norm(t) for t in WORD_SPLIT_RE.split(stripped) if t}
    words = {L.norm(w) for lg in dict.fromkeys((lang, "en", *L.LANGUAGES)) for w in cfg.number_words.get(lg, ())}
    spelled = sorted(t for t in tokens if L.is_number_word(t, words))
    if spelled:
        err.append(f"[{label}] spells out numbers ({', '.join(spelled)}); use a {{{{fact:ID}}}} placeholder instead")
    if URL_RE.search(stripped) or L.BARE_DOMAIN_RE.search(L.norm(stripped)):
        err.append(f"[{label}] contains a URL, link or HTML; plain prose only")
    bad = _term_hits(stripped, cfg.blocklist(lang, farmer_facing))
    if bad:
        err.append(f"[{label}] contains language that can read as an accusation or penalty ({', '.join(bad)}); "
                   "describe only a screening signal and the follow-up check")
    if require_caveat:
        options = cfg.caveats.get(lang, ())
        norm_text = L.norm(stripped)
        if options and not any(all(L.norm(p) in norm_text for p in opt) for opt in options):
            shown = " + ".join(f"'{p}'" for p in options[0])
            err.append(f"[{label}] missing the required caveat: the text must say (in the report language) {shown}")
    for ref in required_refs:
        kind, _, name = ref.partition(":")
        used = res.slots if kind == "slot" else res.fact_ids
        if name not in used:
            err.append(f"[{label}] missing required reference {{{{{ref}}}}}")
    return res


def render_text(text: str, table: FactTable, slots: Mapping[str, str] | None = None) -> tuple[str, list[str], list[str]]:
    """Substitute placeholders. Returns ``(rendered, fact_ids_used, slot_names_used)``. Unknown IDs raise KeyError."""
    used_f: list[str] = []
    used_s: list[str] = []

    def sub(m: re.Match) -> str:
        kind, name = m.group(1), m.group(2)
        if kind == "slot":
            if slots is None or name not in slots:
                raise KeyError(f"slot {name} has no value")
            if name not in used_s:
                used_s.append(name)
            return str(slots[name])
        fact = table.facts[name]
        if name not in used_f:
            used_f.append(name)
        return fact.display

    return PLACEHOLDER_RE.sub(sub, text), used_f, used_s


def untraced_digits(rendered: str, table: FactTable, fact_ids: Iterable[str], slots: Mapping[str, str] | None = None,
                    allow_literals: Iterable[str] = ()) -> list[str]:
    """Digit runs in ``rendered`` that are not part of a substituted fact/slot display (empty list = fully traced)."""
    scrub = rendered
    values = [table.facts[f].display for f in fact_ids] + [str(v) for v in (slots or {}).values()] + list(allow_literals)
    for v in sorted({v for v in values if v}, key=len, reverse=True):
        scrub = scrub.replace(v, " ")
    return sorted({m.group(0) for m in re.finditer(r"\S*[\d०-९૦-૯]+\S*", scrub)
                   if any(_is_numeric_char(c) for c in m.group(0))})
