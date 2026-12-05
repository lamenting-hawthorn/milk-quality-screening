"""Text normalisation and tolerant number/date parsing. Corrections are reported, never applied silently."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .types import OCRLine

# Letters that OCR commonly returns for digits. A value that needed one of these is flagged for review.
_CONFUSABLE = {"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "i": "1", "S": "5", "s": "5",
               "B": "8", "Z": "2", "z": "2"}


def parse_numeric(raw: str) -> tuple[float | None, int, list[str]]:
    """-> (value or None, number of letter->digit substitutions, notes)."""
    s = raw.strip().replace(" ", "")
    notes: list[str] = []
    if not s or not any(c.isdigit() for c in s):
        return None, 0, notes
    subs = 0
    out = []
    for c in s:
        if c.isdigit() or c in ".":
            out.append(c)
        elif c == ",":
            out.append(".")
            notes.append("decimal_comma")
        elif c in _CONFUSABLE:
            out.append(_CONFUSABLE[c])
            subs += 1
        else:
            return None, 0, notes
    txt = "".join(out)
    if txt.count(".") > 1 or txt in (".", ""):
        return None, 0, notes
    try:
        return float(txt), subs, notes
    except ValueError:
        return None, 0, notes


@dataclass
class Row:
    text: str
    confidence: float
    items: list[OCRLine]

    @property
    def cy(self) -> float:
        return sum(i.cy for i in self.items) / len(self.items)

    @property
    def bbox(self):
        return (min(i.bbox[0] for i in self.items), min(i.bbox[1] for i in self.items),
                max(i.bbox[2] for i in self.items), max(i.bbox[3] for i in self.items))


def group_rows(lines: list[OCRLine]) -> list[Row]:
    """Merge OCR boxes that sit on the same visual row (a label and its value are often separate boxes)."""
    if not lines:
        return []
    ordered = sorted(lines, key=lambda line: line.cy)
    heights = sorted(line.height for line in ordered)
    tol = 0.6 * heights[len(heights) // 2]
    clusters: list[list[OCRLine]] = []
    for line in ordered:
        if clusters:
            cy = sum(i.cy for i in clusters[-1]) / len(clusters[-1])
            if abs(line.cy - cy) <= tol:
                clusters[-1].append(line)
                continue
        clusters.append([line])
    rows = []
    for cl in clusters:
        cl.sort(key=lambda line: line.cx)
        rows.append(Row(" ".join(i.text.strip() for i in cl), min(i.confidence for i in cl), cl))
    return rows


def number_tokens(row: Row) -> list[tuple[str, float, float]]:
    """Numeric-looking tokens in a row as (text, x_centre_px, confidence), x interpolated inside each OCR box."""
    out = []
    for item in row.items:
        text = item.text
        n = max(1, len(text))
        x0, _, x1, _ = item.bbox
        for m in re.finditer(r"[0-9OolI|][0-9OolI|.,]*[0-9OolI|]|[0-9]", text):
            cx = x0 + (m.start() + m.end()) / 2 / n * (x1 - x0)
            out.append((m.group(0), cx, item.confidence))
    return out


_MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def parse_date(raw: str, order: str = "dmy", today: date | None = None,
               max_future_days: int = 1) -> tuple[date | None, list[str]]:
    """Parse 12/11/2026, 12-11-26, 2026-11-12, 12 Nov 2026. Returns (date, issues). Ambiguity is flagged, not resolved."""
    issues: list[str] = []
    s = raw.strip()
    m = re.search(r"(\d{1,2})[\s/.\-]+([A-Za-z]{3})[a-z]*[\s/.\-,]+(\d{2,4})", s)
    if m and m.group(2).lower() in _MONTHS:
        d, mo, y = int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3))
    else:
        m = re.search(r"(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,4})", s)
        if not m:
            return None, issues
        a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if len(m.group(1)) == 4:
            y, mo, d = a, b, c
        else:
            y = c
            d, mo = (a, b) if order in ("dmy", "ymd") else (b, a)
    if y < 100:
        y += 2000
    try:
        dt = date(y, mo, d)
    except ValueError:
        return None, ["invalid_calendar_date"]
    today = today or date.today()
    if dt > today + timedelta(days=max_future_days):
        issues.append("date_in_future")
    if dt.year < 2015:
        issues.append("date_implausibly_old")
    return dt, issues


def norm_label(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())
