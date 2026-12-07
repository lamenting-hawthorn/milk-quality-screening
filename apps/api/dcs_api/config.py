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
    decision_salt: str | None = field(
        default_factory=lambda: os.getenv("DCS_DECISION_SALT") or os.getenv("DECISION_LAYER_SALT") or None)
    # Wall-clock budget (seconds) for the configured decision model inside one ingest request. After it, the remaining
    # alerts get the deterministic rule mapping and are marked for re-scoring. 0 = never run a model inline.
    decision_budget_s: float = field(default_factory=lambda: float(os.getenv("DCS_DECISION_BUDGET_S", "2.0")))
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv(
            "DCS_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174").split(",") if o.strip()]
    )
    max_photo_bytes: int = 5 * 1024 * 1024
    max_batch_records: int = 500
    # LLM providers a union_qa key may request for generated reports. "template" never calls a model. Enabling
    # "anthropic" (or a non-local openai-compatible endpoint) sends the selected facts to that third party: a
    # deployment decision, so it is configured here and never chosen by the caller alone. See docs/reports.md.
    report_providers: tuple[str, ...] = field(
        default_factory=lambda: tuple(x.strip() for x in os.getenv("DCS_REPORT_PROVIDERS", "template").split(",") if x.strip())
    )
    # Photo extraction / strip reading (optional; needs the repository's `vision` package, see docs/vision.md).
    # "rapidocr" (CPU fallback) or "mirage" (Cactus on-device model). DCS_VISION=0 turns the feature off.
    vision_enabled: bool = field(default_factory=lambda: os.getenv("DCS_VISION", "1") != "0")
    vision_backend: str = field(default_factory=lambda: os.getenv("DCS_VISION_BACKEND", "rapidocr"))
    vision_config_path: str | None = field(default_factory=lambda: os.getenv("DCS_VISION_CONFIG") or None)
    strip_kit: str = field(default_factory=lambda: os.getenv("DCS_STRIP_KIT", "demo_panel6"))
    vision_max_concurrent: int = 2  # extraction is CPU heavy; extra requests get 429 instead of queueing
    # Society-level engine uploads (POST /v1/screening-runs): monthly collection workbooks, .xlsx only.
    max_workbook_bytes: int = field(default_factory=lambda: int(os.getenv("DCS_MAX_WORKBOOK_BYTES", str(10 * 1024 * 1024))))
    max_workbook_unpacked_bytes: int = 120 * 1024 * 1024  # zip-bomb guard for the unpacked size
    max_workbook_rows: int = field(default_factory=lambda: int(os.getenv("DCS_MAX_WORKBOOK_ROWS", "200000")))
    max_workbook_zip_entries: int = 2000  # zip-bomb guard: a real .xlsx has tens of entries
    # A run that is still queued or running after this time is stale. It does not block new uploads (a worker that
    # died or hung without a final write would otherwise block its union for ever).
    run_stale_after_s: float = field(default_factory=lambda: float(os.getenv("DCS_RUN_STALE_AFTER_S", str(30 * 60))))
