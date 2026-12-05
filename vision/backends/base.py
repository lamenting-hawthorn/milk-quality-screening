from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ..types import OCRResult


@runtime_checkable
class OCRBackend(Protocol):
    """Anything that turns an image (path, bytes, PIL image or RGB ndarray) into text lines with pixel boxes."""

    name: str

    def read(self, image: Any) -> OCRResult: ...
