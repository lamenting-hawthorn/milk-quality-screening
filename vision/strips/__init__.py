from __future__ import annotations

from .kit import Kit, load_kit

__all__ = ["Kit", "load_kit", "read_strip", "StripReading"]


def __getattr__(name):  # keep OpenCV out of `import vision.strips`
    if name in ("read_strip", "StripReading"):
        from . import reader

        return getattr(reader, name)
    raise AttributeError(name)
