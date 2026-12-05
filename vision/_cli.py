"""Shared helpers for the vision command-line tools: friendly messages when optional extras are not installed.

``--help`` must work on a bare install, and a missing Pillow / NumPy / OpenCV / OCR engine must produce one clear line
(and exit status 2), not a traceback.
"""
from __future__ import annotations

import functools
import sys
from typing import Callable

OPTIONAL_MODULES = ("PIL", "numpy", "cv2", "rapidocr_onnxruntime", "onnxruntime", "cactus")
INSTALL_HINT = 'pip install "milk-quality-screening[vision]"'


def is_missing_optional(exc: BaseException) -> bool:
    name = (getattr(exc, "name", None) or "").split(".")[0]
    if name in OPTIONAL_MODULES:
        return True
    text = str(exc)
    return isinstance(exc, ImportError) and ("milk-quality-screening[" in text or any(m in text for m in OPTIONAL_MODULES))


def missing_extra_message(prog: str, exc: BaseException) -> str:
    detail = str(exc).strip() or "an optional dependency is missing"
    return f"{prog}: cannot run, an optional dependency is not installed ({detail}).\nInstall the vision extras: {INSTALL_HINT}"


def friendly(prog: str) -> Callable:
    """Decorator for a CLI ``main(argv)``: a missing optional dependency becomes a one-line message and exit status 2."""
    def deco(main: Callable) -> Callable:
        @functools.wraps(main)
        def wrapper(argv: list[str] | None = None) -> int:
            try:
                return main(argv)
            except ImportError as exc:
                if not is_missing_optional(exc):
                    raise
                print(missing_extra_message(prog, exc), file=sys.stderr)
                return 2
        return wrapper
    return deco
