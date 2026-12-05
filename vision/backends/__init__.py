from __future__ import annotations

from .base import OCRBackend
from .fake import FakeBackend
from .fallback import FallbackBackend

__all__ = ["OCRBackend", "FakeBackend", "FallbackBackend", "get_backend", "BACKENDS"]

BACKENDS = ("rapidocr", "mirage", "fake")


def get_backend(name: str, **kwargs) -> OCRBackend:
    """Backends are imported lazily so a missing optional dependency only fails when that backend is chosen."""
    name = name.lower()
    if name == "rapidocr":
        from .rapidocr import RapidOCRBackend

        return RapidOCRBackend(**kwargs)
    if name == "mirage":
        from .mirage import MirageBackend

        return MirageBackend(**kwargs)
    if name == "fake":
        return FakeBackend(**kwargs)
    raise ValueError(f"unknown OCR backend {name!r}; choose one of {BACKENDS}")
