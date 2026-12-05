"""Try a primary backend (e.g. on-device Mirage) and fall back to a second (e.g. RapidOCR) when it fails or finds too little."""
from __future__ import annotations

import logging
from typing import Any

from ..types import OCRResult

log = logging.getLogger("vision.backends")


class FallbackBackend:
    def __init__(self, primary, secondary, min_lines: int = 1):
        self.primary, self.secondary, self.min_lines = primary, secondary, min_lines
        self.name = primary.name

    def read(self, image: Any) -> OCRResult:
        try:
            out = self.primary.read(image)
            if len(out.lines) >= self.min_lines:
                return out
            reason = f"only {len(out.lines)} line(s)"
        except Exception as exc:  # noqa: BLE001 - any engine failure must degrade, not break the caller
            reason = f"{type(exc).__name__}: {exc}"
        log.warning("%s fell back to %s (%s)", self.primary.name, self.secondary.name, reason)
        out = self.secondary.read(image)
        out.meta = {**out.meta, "fallback_from": self.primary.name, "fallback_reason": reason}
        return out
