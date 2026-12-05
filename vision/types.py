"""Backend-neutral OCR result types. Boxes are in PIXELS of the image that was read."""
from __future__ import annotations

from dataclasses import dataclass, field

Box = tuple[float, float, float, float]  # x0, y0, x1, y1


@dataclass(frozen=True)
class OCRLine:
    text: str
    bbox: Box
    confidence: float  # 0..1; meaning differs per backend (see docs/vision.md)

    @property
    def cx(self) -> float:
        return (self.bbox[0] + self.bbox[2]) / 2

    @property
    def cy(self) -> float:
        return (self.bbox[1] + self.bbox[3]) / 2

    @property
    def height(self) -> float:
        return max(1.0, self.bbox[3] - self.bbox[1])

    def to_dict(self) -> dict:
        return {"text": self.text, "bbox": [round(v, 1) for v in self.bbox], "confidence": round(self.confidence, 3)}


@dataclass
class OCRResult:
    lines: list[OCRLine]
    width: int
    height: int
    backend: str
    latency_ms: float = 0.0
    meta: dict = field(default_factory=dict)

    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    def to_dict(self) -> dict:
        return {"backend": self.backend, "latency_ms": round(self.latency_ms, 1), "width": self.width,
                "height": self.height, "lines": [line.to_dict() for line in self.lines], "meta": self.meta}
