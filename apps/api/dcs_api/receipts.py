"""Farmer receipt text (SMS / WhatsApp ready) from apps/shared/receipt_templates.json.

Guarantee: len(text) <= 160 characters for every language, by shortening the
farmer's name if needed. NOTE: Hindi/Gujarati SMS use UCS-2, where one SMS
segment holds 70 chars, so a 160-char text is up to 3 segments; WhatsApp has no
such limit. `segments` reports the estimate."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

_TPL_PATH = Path(__file__).resolve().parents[2] / "shared" / "receipt_templates.json"
_TPL = json.loads(_TPL_PATH.read_text(encoding="utf-8"))
MAX_CHARS: int = _TPL["max_chars"]
LANGUAGES = tuple(_TPL["languages"])


def language_review_status() -> dict[str, str]:
    return {k: v["review_status"] for k, v in _TPL["languages"].items()}


def _is_gsm7(text: str) -> bool:
    return all(ord(c) < 128 for c in text)  # conservative


def segments(text: str) -> int:
    n = len(text)
    if _is_gsm7(text):
        return 1 if n <= 160 else -(-n // 153)
    return 1 if n <= 70 else -(-n // 67)


def format_amount(a: float | None) -> str:
    if a is None:
        return "-"
    t = f"{a:.2f}"
    return t[:-3] if t.endswith(".00") else t


def render_receipt(*, lang: str, name: str, day: date, shift: str, quantity_l: float, fat: float,
                   snf: float, amount: float | None) -> str:
    cfg = _TPL["languages"].get(lang) or _TPL["languages"]["en"]
    fields = dict(
        date=day.strftime("%d/%m"), shift=cfg["shift"][shift], qty=f"{quantity_l:.1f}",
        fat=f"{fat:.1f}", snf=f"{snf:.1f}", amount=format_amount(amount),
    )
    name = " ".join(name.split())
    text = cfg["template"].format(name=name, **fields)
    while len(text) > MAX_CHARS and len(name) > 1:
        name = name[: max(1, len(name) - (len(text) - MAX_CHARS) - 1)].rstrip() + "."
        text = cfg["template"].format(name=name, **fields)
    return text
