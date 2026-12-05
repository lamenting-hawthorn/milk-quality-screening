from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DCS_DATABASE_URL", "sqlite:///./dcs_dev.db"))
    media_dir: Path = field(default_factory=lambda: Path(os.getenv("DCS_MEDIA_DIR", "./dcs_media")))
    # "module:factory" returning a Scorer; default is the built-in stub. See SCORER_INTERFACE.md.
    scorer_spec: str = field(default_factory=lambda: os.getenv("DCS_SCORER", "dcs_api.scoring:DeviationScorer"))
    cors_origins: list[str] = field(
        default_factory=lambda: os.getenv("DCS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    )
    max_photo_bytes: int = 5 * 1024 * 1024
    max_batch_records: int = 500
    # Photo extraction / strip reading (optional; needs the repository's `vision` package, see docs/vision.md).
    # "rapidocr" (CPU fallback) or "mirage" (Cactus on-device model). DCS_VISION=0 turns the feature off.
    vision_enabled: bool = field(default_factory=lambda: os.getenv("DCS_VISION", "1") != "0")
    vision_backend: str = field(default_factory=lambda: os.getenv("DCS_VISION_BACKEND", "rapidocr"))
    vision_config_path: str | None = field(default_factory=lambda: os.getenv("DCS_VISION_CONFIG") or None)
    strip_kit: str = field(default_factory=lambda: os.getenv("DCS_STRIP_KIT", "demo_panel6"))
    vision_max_concurrent: int = 2  # extraction is CPU heavy; extra requests get 429 instead of queueing
