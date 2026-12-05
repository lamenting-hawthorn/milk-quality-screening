"""Markdown and PDF output, with an appendix listing every fact used and its source."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from reports.writer import Report

APPENDIX_TITLE = "Appendix: facts used (traceability)"
PROVENANCE_LINE = {
    "template": "Prose written by: deterministic template (no language model).",
    "model": "Prose written by: {provider} / {model}; every digit was substituted from the facts below (or a caller-supplied value) after validation.",
    "template_fallback": "Prose written by: deterministic template (model output from {provider} / {model} was rejected: "
                         "{reason}).",
}


def _md(s: str) -> str:
    return s.replace("<", "&lt;").replace(">", "&gt;")


def _cell(s: str) -> str:
    return _md(s).replace("|", "\\|").replace("\n", " ")


def _md_table(headers: list[str], rows: list[list[str]]) -> list[str]:
    out = ["| " + " | ".join(_cell(h) for h in headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return out


def provenance_line(report: "Report") -> str:
    p = report.provenance
    return PROVENANCE_LINE[p["mode"]].format(provider=p["provider"], model=p["model"], reason=p.get("fallback_reason"))


def to_markdown(report: "Report") -> str:
    lines = [f"# {_md(report.title)}", ""]
    if report.generated_on:
        lines += [f"_Generated on {_md(report.generated_on)}_", ""]
    lines += [f"> {report.disclaimer}", ""]
    if report.review_note:
        lines += [f"> **{report.review_note}**", ""]
    lines += [f"_{provenance_line(report)}_", ""]
    single = len(report.sections) == 1
    for s in report.sections:
        if not single:
            lines += [f"## {_md(s.title)}", ""]
        if s.text:
            lines += [_md(s.text), ""]
        if s.rows:
            lines += _md_table(s.headers, s.rows) + [""]
    lines += [f"## {APPENDIX_TITLE}", "",
              "Every figure, date, ID and name above was substituted from this table by code; the model never typed one.", ""]
    rows = [[f.id, f.display, f.unit, f.source, f.label] for f in report.facts_used]
    lines += _md_table(["Fact ID", "Value", "Unit", "Source", "Description"], rows)
    if report.slots_used:
        lines += ["", "Caller-supplied text (not model-written): " + ", ".join(f"`{k}`" for k in report.slots_used) + "."]
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ PDF
class PdfFontError(RuntimeError):
    """No usable font for the report language (Hindi/Gujarati need a TrueType font with that script)."""


FONT_ENV = {"hi": "MQ_REPORT_FONT_HI", "gu": "MQ_REPORT_FONT_GU"}
FONT_CANDIDATES = {
    "hi": ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
           "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
           "/usr/share/fonts/truetype/samyak-fonts/Samyak-Devanagari.ttf",
           "/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttf", "/Library/Fonts/Arial Unicode.ttf",
           "C:\\Windows\\Fonts\\Nirmala.ttf", "C:\\Windows\\Fonts\\mangal.ttf"],
    "gu": ["/usr/share/fonts/truetype/noto/NotoSansGujarati-Regular.ttf",
           "/usr/share/fonts/truetype/lohit-gujarati/Lohit-Gujarati.ttf",
           "/System/Library/Fonts/Supplemental/Gujarati Sangam MN.ttf", "/Library/Fonts/Arial Unicode.ttf",
           "C:\\Windows\\Fonts\\Nirmala.ttf", "C:\\Windows\\Fonts\\shruti.ttf"],
}


def find_font(lang: str, explicit: str | None = None) -> str | None:
    for cand in [explicit, os.environ.get(FONT_ENV.get(lang, ""), "") or None, *FONT_CANDIDATES.get(lang, [])]:
        if cand and Path(cand).is_file():
            return cand
    return None


def to_pdf(report: "Report", path, *, font_path: str | None = None) -> Path:
    """Write the report as PDF using the project's reportlab styles (``build_report``).

    Hindi/Gujarati need a script font (``MQ_REPORT_FONT_HI`` / ``MQ_REPORT_FONT_GU`` or ``font_path``). reportlab does
    not do complex-script shaping, so conjuncts and vowel signs can render imperfectly: the Markdown file is the
    reference output for those languages.
    """
    try:
        from xml.sax.saxutils import escape

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ModuleNotFoundError:
        raise RuntimeError("PDF output needs reportlab: pip install -e '.[reporting]'") from None
    import build_report

    base, bold = "Helvetica", "Helvetica-Bold"
    if report.lang != "en":
        found = find_font(report.lang, font_path)
        if not found:
            raise PdfFontError(
                f"no font found for '{report.lang}'; set {FONT_ENV[report.lang]} to a TrueType font with that script "
                "(for example Noto Sans Devanagari / Noto Sans Gujarati). The Markdown output was still written.")
        name = f"mq_{report.lang}"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, found))
        base = bold = name
    styles = build_report._styles()
    from reportlab.lib.styles import ParagraphStyle

    def derive(key: str, font: str) -> ParagraphStyle:
        return ParagraphStyle(f"{key}_{report.lang}", parent=styles[key], fontName=font)

    h1, h2, body, small = derive("h1", bold), derive("h2", bold), derive("body", base), derive("small", base)
    tiny = derive("tiny", base)
    body.alignment = 0

    def para(text: str, style):
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    def table(headers, rows, widths=None, style=small):
        data = [[para(h, derive("small", bold)) for h in headers]] + [[para(c, style) for c in r] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(build_report.BRAND + "22")),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    out = Path(path)
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                            bottomMargin=1.6 * cm, title=report.title)
    story = [para(report.title, h1)]
    if report.generated_on:
        story.append(para(f"Generated on {report.generated_on}", small))
    story += [para(report.disclaimer, body), Spacer(1, 4)]
    if report.review_note:
        story += [para(report.review_note, body), Spacer(1, 4)]
    story += [para(provenance_line(report), small), Spacer(1, 6)]
    for s in report.sections:
        if len(report.sections) > 1:
            story.append(para(s.title, h2))
        if s.text:
            story.append(para(s.text, body))
        if s.rows:
            story += [Spacer(1, 4), table(s.headers, s.rows)]
    story.append(para(APPENDIX_TITLE, h2))
    story.append(para("Every figure, date, ID and name above was substituted from this table by code.", small))
    story.append(Spacer(1, 4))
    story.append(table(["Fact ID", "Value", "Source", "Description"],
                       [[f.id, f.display, f.source, f.label] for f in report.facts_used],
                       widths=[4.4 * cm, 2.6 * cm, 4.2 * cm, 5.8 * cm], style=tiny))
    doc.build(story, onFirstPage=build_report._footer, onLaterPages=build_report._footer)
    return out
