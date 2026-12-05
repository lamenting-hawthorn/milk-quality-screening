"""Deterministic stand-in for heavy backends (tests, API tests, offline demos)."""
from __future__ import annotations

from typing import Any

from ..types import OCRLine, OCRResult


class FakeBackend:
    name = "fake"

    def __init__(self, texts: list[str] | list[tuple[str, float]] | None = None, *, lines: list[OCRLine] | None = None,
                 width: int = 800, height: int = 1000, line_height: int = 40, confidence: float = 0.95):
        if lines is None:
            lines = []
            for i, t in enumerate(texts or []):
                text, conf = (t, confidence) if isinstance(t, str) else t
                y = 20 + i * (line_height + 10)
                lines.append(OCRLine(text, (20.0, float(y), 20.0 + 14.0 * len(text), float(y + line_height)), conf))
        self._lines = lines
        self.width, self.height = width, height
        self.calls = 0

    def read(self, image: Any) -> OCRResult:
        self.calls += 1
        return OCRResult(list(self._lines), self.width, self.height, self.name, 0.0)
