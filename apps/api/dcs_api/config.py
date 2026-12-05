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
    # Decision layer (see dcs_api/decision.py): rule (default) | laya | pplx | jev | off
    decision_backend: str = field(default_factory=lambda: os.getenv("DCS_DECISION_BACKEND", "rule"))
    decision_audit_path: str | None = field(default_factory=lambda: os.getenv("DCS_DECISION_AUDIT") or None)
    decision_salt: str | None = field(default_factory=lambda: os.getenv("DCS_DECISION_SALT") or None)
    cors_origins: list[str] = field(
        default_factory=lambda: os.getenv("DCS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    )
    max_photo_bytes: int = 5 * 1024 * 1024
    max_batch_records: int = 500
