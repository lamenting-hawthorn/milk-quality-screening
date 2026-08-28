"""Validated MilkLine runtime configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    environment: str
    db_path: Path
    public_origin: str
    signing_key: str
    demo_reset_enabled: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        environment = os.getenv("MILKLINE_ENV", "development").lower()
        default_db = Path("local-data/milkline.sqlite3").resolve()
        settings = cls(
            environment=environment,
            db_path=Path(os.getenv("MILKLINE_DB_PATH", str(default_db))).resolve(),
            public_origin=os.getenv("MILKLINE_PUBLIC_ORIGIN", "http://localhost:8000").rstrip("/"),
            signing_key=os.getenv(
                "MILKLINE_SIGNING_KEY",
                "development-only-signing-key-not-for-hosted-use",
            ),
            demo_reset_enabled=os.getenv(
                "MILKLINE_DEMO_RESET_ENABLED",
                "false" if environment == "production" else "true",
            ).lower()
            == "true",
        )
        settings.validate()
        return settings

    @property
    def production(self) -> bool:
        return self.environment == "production"

    @property
    def cookie_name(self) -> str:
        return "__Host-milkline_session" if self.production else "milkline_session"

    @property
    def allowed_hosts(self) -> list[str]:
        hostname = urlparse(self.public_origin).hostname
        return [hostname] if hostname else []

    def validate(self) -> None:
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("MILKLINE_ENV must be development, test, or production in lowercase.")
        parsed = urlparse(self.public_origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.path not in {"", "/"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("MILKLINE_PUBLIC_ORIGIN must be an origin without a path.")
        if len(self.signing_key.encode("utf-8")) < 32:
            raise ValueError("MILKLINE_SIGNING_KEY must contain at least 32 bytes.")
        if self.production:
            if parsed.scheme != "https":
                raise ValueError("Production requires an HTTPS public origin.")
            if self.signing_key.startswith("development-only"):
                raise ValueError("Production requires a generated MILKLINE_SIGNING_KEY.")
            persistent_root = Path("/var/data").resolve()
            resolved_db_path = self.db_path.resolve()
            if resolved_db_path == persistent_root or persistent_root not in resolved_db_path.parents:
                raise ValueError("Production MILKLINE_DB_PATH must be under /var/data.")
