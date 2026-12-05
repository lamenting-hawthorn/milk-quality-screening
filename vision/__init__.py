"""Phone photos taken at a village dairy society -> structured, human-confirmable data.

Everything here PROPOSES values. Nothing is a confirmed record until a person confirms it, and every
reading is a screening aid that an accredited lab confirms. See docs/vision.md.

Heavy dependencies (OpenCV, RapidOCR, zxing-cpp, Cactus) are imported lazily, so ``import vision`` and the
parsing/validation layers work with numpy alone.
"""
from __future__ import annotations

__version__ = "0.1.0"
SCHEMA_VERSION = "vision-extract-v1"

from .config import VisionConfig  # noqa: E402
from .extract import classify_document, extract_document  # noqa: E402
from .fields import ExtractionResult, Field  # noqa: E402
from .types import OCRLine, OCRResult  # noqa: E402

__all__ = ["ExtractionResult", "Field", "OCRLine", "OCRResult", "VisionConfig", "classify_document",
           "extract_document", "__version__", "SCHEMA_VERSION"]
