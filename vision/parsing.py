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


def estimate_skew(lines: list[OCRLine], max_deg: float = 12.0, step: float = 0.5) -> float:
    """Page tilt in degrees from the projection profile of box centres: at the right angle text rows pile up in few bins.
    Ties and weak evidence return 0 (no correction), so a clean upright page is never rotated."""
    import math

    if len(lines) < 6:
        return 0.0
    bin_h = 0.5 * sorted(line.height for line in lines)[len(lines) // 2]

    def score(deg: float) -> float:
        th = math.radians(deg)
        bins: dict[int, int] = {}
        for line in lines:
            y = line.cx * math.sin(th) + line.cy * math.cos(th)
            bins[round(y / bin_h)] = bins.get(round(y / bin_h), 0) + 1
        return float(sum(c * c for c in bins.values()))

    base = score(0.0)
    best, best_deg = base, 0.0
    k = 1
    while k * step <= max_deg:
        for deg in (k * step, -k * step):
            sc = score(deg)
            if sc > best:
                best, best_deg = sc, deg
        k += 1
    return best_deg if best >= 1.2 * base else 0.0


def _rotate(line: OCRLine, deg: float) -> OCRLine:
    import math

    th = math.radians(deg)
    w, h = line.bbox[2] - line.bbox[0], line.bbox[3] - line.bbox[1]
    cx = line.cx * math.cos(th) - line.cy * math.sin(th)
    cy = line.cx * math.sin(th) + line.cy * math.cos(th)
    return OCRLine(line.text, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), line.confidence)


def group_rows(lines: list[OCRLine], deskew: bool = True, info: dict | None = None) -> list[Row]:
    """Merge OCR boxes that sit on the same visual row (a label and its value are often separate boxes).
    A tilted page is first de-skewed: boxes (and so field bboxes) are then in the de-skewed frame; the angle is
    written to ``info["skew_deg"]``."""
    if info is not None:
        info["skew_deg"] = 0.0
    if not lines:
        return []
    deg = estimate_skew(lines) if deskew else 0.0
    if info is not None:
        info["skew_deg"] = deg
    if deg:
        lines = [_rotate(line, deg) for line in lines]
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
