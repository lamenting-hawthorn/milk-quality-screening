from __future__ import annotations

__all__ = ["Kit", "load_kit", "read_strip", "StripReading"]


def __getattr__(name):  # keep NumPy/OpenCV out of `import vision.strips` (so CLIs can print --help without extras)
    if name in ("Kit", "load_kit"):
        from . import kit

        return getattr(kit, name)
    if name in ("read_strip", "StripReading"):
        from . import reader

        return getattr(reader, name)
    raise AttributeError(name)
