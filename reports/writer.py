"""Report generation: plan -> (model text -> validate -> retry once -> template fallback) -> substitute -> trace check."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from reports import lang as L
from reports import prompts, sanitize
from reports.facts import Fact, FactTable
from reports.grounding import GroundingConfig, render_text, untraced_digits, validate_text
from reports.plan import Plan, plan_report
from reports.providers import LLMProvider, ProviderError, TemplateProvider
from reports.templates import template_sections

DEFAULT_SLOTS = {
    "en": {"farmer_name": "Farmer", "contact": "[contact details to be added by the union]"},
    "hi": {"farmer_name": "किसान", "contact": "[संपर्क विवरण संघ द्वारा जोड़ा जाएगा]"},
    "gu": {"farmer_name": "ખેડૂત", "contact": "[સંપર્ક વિગતો સંઘ દ્વારા ઉમેરવામાં આવશે]"},
}
HEADER_RE = re.compile(r"^\s*#{2,4}\s*([A-Za-z_]+)\b.*$")
FENCE_RE = re.compile(r"^\s*```.*$")


class ReportError(RuntimeError):
    """A report could not be produced safely (only possible if the deterministic template itself fails validation)."""


@dataclass
class RenderedSection:
    key: str
    title: str
    text: str
    origin: str  # llm | template | fixed | code
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class Report:
    report_type: str
    lang: str
    title: str
    sections: list[RenderedSection]
    facts_used: list[Fact]
    slots_used: dict[str, str]
    provenance: dict[str, Any]
    review_status: str
    disclaimer: str
    review_note: str
    generated_on: str | None = None

    @property
    def message(self) -> str:
        """Send-ready text for single-message reports (farmer notice, manager update); empty otherwise."""
        return self.sections[0].text if len(self.sections) == 1 else ""

    @property
    def body_text(self) -> str:
        parts = [self.title]
        for s in self.sections:
            parts.append(s.text)
            parts += [" ".join(r) for r in s.rows]
        return "\n".join(parts)

    def to_markdown(self) -> str:
        from reports.render import to_markdown

        return to_markdown(self)

    def to_pdf(self, path, *, font_path: str | None = None):
        from reports.render import to_pdf

        return to_pdf(self, path, font_path=font_path)

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.report_type, "lang": self.lang, "title": self.title, "review_status": self.review_status,
                "markdown": self.to_markdown(), "message": self.message, "facts_used": [f.to_dict() for f in self.facts_used],
                "provenance": self.provenance}


def parse_sections(raw: str, keys: list[str]) -> tuple[dict[str, str], list[str]]:
    lines = [ln for ln in raw.strip().splitlines() if not FENCE_RE.match(ln)]
    if len(keys) == 1:
        if lines and (m := HEADER_RE.match(lines[0])) and m.group(1).lower() == keys[0].lower():
            lines = lines[1:]
        text = "\n".join(lines).strip()
        return ({keys[0]: text} if text else {}), ([] if text else ["the answer is empty"])
    out: dict[str, list[str]] = {}
    errors: list[str] = []
    current = None
    for ln in lines:
        m = HEADER_RE.match(ln)
        if m:
            current = m.group(1).lower()
            if current not in keys:
                errors.append(f"unexpected section '{current}' (expected: {', '.join(keys)})")
                current = None
            elif current in out:
                errors.append(f"section '{current}' appears twice")
            else:
                out[current] = []
        elif current:
            out[current].append(ln)
    texts = {k: "\n".join(v).strip() for k, v in out.items()}
    for k in keys:
        if not texts.get(k):
            errors.append(f"missing or empty section '{k}'")
    return texts, errors


def _validate(plan: Plan, texts: Mapping[str, str], table: FactTable, slots: Mapping[str, str],
              cfg: GroundingConfig) -> list[str]:
    errors: list[str] = []
    allowed = set(plan.view.facts)
    for sec in plan.llm_sections:
        text = texts.get(sec.key, "")
        res = validate_text(text, table, lang=plan.lang, farmer_facing=plan.farmer_facing, allowed=allowed,
                            require_caveat=sec.require_caveat, required_refs=sec.required_refs, cfg=cfg, label=sec.key)
        errors += res.errors
        if plan.max_chars and not res.errors:
            try:
                rendered, _, _ = render_text(text, table, slots)
            except KeyError as exc:
                errors.append(f"[{sec.key}] {exc}")
                continue
            if len(rendered) > plan.max_chars:
                errors.append(f"[{sec.key}] too long: {len(rendered)} characters after substitution, limit {plan.max_chars}")
    return errors


def _assemble(plan: Plan, texts: Mapping[str, str], origin: str, table: FactTable, slots: Mapping[str, str]):
    used: list[str] = []
    used_slots: list[str] = []

    def sub(s: str) -> str:
        out, f, sl = render_text(s, table, slots)
        used.extend(x for x in f if x not in used)
        used_slots.extend(x for x in sl if x not in used_slots)
        return out

    title = sub(plan.title)
    sections: list[RenderedSection] = []
    for sec in plan.sections:
        if sec.kind == "llm":
            rs = RenderedSection(sec.key, sec.title, sub(texts[sec.key]), origin)
        elif sec.kind == "fixed":
            rs = RenderedSection(sec.key, sec.title, sub(sec.fixed_text), "fixed")
        else:
            rs = RenderedSection(sec.key, sec.title, "", "code")
        if sec.table is not None:
            rs.headers = list(sec.table.headers)
            rs.rows = [[sub(c) if c else "" for c in row] for row in sec.table.rows]
        sections.append(rs)
    return title, sections, used, used_slots


def generate_report(
    report_type: str,
    table: FactTable,
    *,
    provider: LLMProvider | None = None,
    lang: str = "en",
    subject: str | None = None,
    slots: Mapping[str, str] | None = None,
    config: GroundingConfig | None = None,
    include_values: bool = True,
    generated_on: str | None = None,
) -> Report:
    """Produce a report. Always returns a validated, fully traced report or raises ``ReportInputError``/``ReportError``.

    A model provider gets one attempt plus one retry with the validator's feedback; any further failure (or a provider
    error) falls back to the deterministic template, recorded in ``provenance``.
    """
    cfg = config or GroundingConfig()
    provider = provider or TemplateProvider()
    plan = plan_report(report_type, table, lang, subject)
    all_slots = {**DEFAULT_SLOTS[lang], **(slots or {})}
    if plan.farmer_facing and cfg.farmer_template_only and provider.is_model:
        # strict mode: no free-form model prose ever reaches a farmer; only the reviewed template sentences do
        provider = TemplateProvider()
    prov: dict[str, Any] = {
        "provider": provider.name, "model": provider.model, "mode": "template", "attempts": 0, "fallback_reason": None,
        "validation_history": [], "data_leaves_host": bool(provider.data_leaves_host) if provider.is_model else False,
        "include_values": include_values if provider.is_model else None, "report_type": report_type, "lang": lang,
        "facts_offered": len(plan.view),
    }
    texts: dict[str, str] | None = None
    if provider.is_model:
        keys = [s.key for s in plan.llm_sections]
        system = prompts.system_prompt(plan)
        user0 = prompts.user_prompt(plan, include_values)
        user = user0
        for attempt in range(1, cfg.max_retries + 2):
            prov["attempts"] = attempt
            try:
                raw = provider.complete(system, user)
            except ProviderError as exc:
                prov["fallback_reason"] = f"provider_error: {exc}"
                break
            except Exception as exc:  # a custom provider must never take the report down
                prov["fallback_reason"] = f"provider_error: {type(exc).__name__}"
                break
            parsed, errs = parse_sections(raw or "", keys)
            if not errs:
                errs = _validate(plan, parsed, table, all_slots, cfg)
            if not errs:
                try:
                    _assemble(plan, parsed, "llm", table, all_slots)  # dry run: substitution + trace check below
                except KeyError as exc:
                    errs = [str(exc)]
            prov["validation_history"].append(errs)
            if not errs:
                texts = parsed
                prov["mode"] = "model"
                break
            user = prompts.retry_prompt(user0, raw or "", errs)
        if texts is None and prov["fallback_reason"] is None:
            prov["fallback_reason"] = "validation_failed_after_retry"
        if texts is None:
            prov["mode"] = "template_fallback"
    origin = "llm" if texts is not None else "template"
    if texts is None:
        texts = template_sections(plan)
        terrs = _validate(plan, texts, table, all_slots, cfg)
        if terrs:  # a bug in the shipped template: never emit an ungrounded report
            raise ReportError("deterministic template failed validation: " + "; ".join(terrs))
    title, sections, used, used_slots = _assemble(plan, texts, origin, table, all_slots)
    facts_used = [table.facts[f] for f in used]
    slot_vals = {k: all_slots[k] for k in used_slots}
    leaks = untraced_digits("\n".join([title] + [s.text + " " + " ".join(" ".join(r) for r in s.rows) for s in sections]),
                            table, used, slot_vals)
    if leaks:
        raise ReportError(f"untraced digits in rendered report: {leaks}")
    body = "\n".join([title] + [x.text + " " + " ".join(" ".join(r) for r in x.rows) for x in sections])
    problems = sanitize.final_document_problems(body, slot_vals.values())
    if problems:
        raise ReportError(f"rendered report failed the final content check: {problems}")
    review = L.REVIEW_STATUS[lang]
    prov["review_status"] = review
    disclaimer = (L.FARMER_DISCLAIMERS if plan.farmer_facing else L.DISCLAIMERS)[lang]
    return Report(report_type, lang, title, sections, facts_used, slot_vals, prov, review, disclaimer,
                  L.REVIEW_NOTES[lang], generated_on)
