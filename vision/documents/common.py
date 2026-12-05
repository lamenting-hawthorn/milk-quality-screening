from __future__ import annotations

import re

from ..parsing import Row

NUM = r"([0-9OolI|][0-9OolI|.,]*)"
_OPT_UNIT = r"(?:\s*\([^)]{0,8}\))?"
_SEP = r"[\s:=\-.#]*"


def prep(text: str) -> str:
    """Normalise label spellings that OCR/printers vary (S.N.F, C.L.R, Fat %)."""
    t = re.sub(r"(?<=[A-Za-z])0(?=[A-Za-z])", "O", text)  # AM0UNT -> AMOUNT
    t = re.sub(r"(?<=[A-Za-z])1(?=[A-Za-z])", "I", t)
    t = re.sub(r"(?<=[A-Za-z])5(?=[A-Za-z])", "S", t)
    t = re.sub(r"\bS\.?\s?N\.?\s?F\b\.?", "SNF", t, flags=re.I)
    t = re.sub(r"\bC\.?\s?L\.?\s?R\b\.?", "CLR", t, flags=re.I)
    return t


def kv_pattern(labels: str, value: str = NUM) -> re.Pattern:
    return re.compile(rf"\b(?:{labels})\b{_OPT_UNIT}\s*(?:%|pct|rs\.?|inr)?{_SEP}{value}", re.I)


def find_first(rows: list[Row], pattern: re.Pattern) -> tuple[str, Row] | None:
    for row in rows:
        m = pattern.search(prep(row.text))
        if m:
            return m.group(1), row
    return None


def has_digit(s: str) -> bool:
    return any(c.isdigit() for c in s)
