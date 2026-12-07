"""Write the OpenAPI schema of the API without a running server.

    python apps/api/scripts/dump_openapi.py [output.json]     (stdout when no path is given)

The console builds its TypeScript types from this file (`npm run gen:api`). The output is stable: sorted keys, no
timestamps, no data from a database."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dcs_api.config import Settings  # noqa: E402
from dcs_api.main import create_app  # noqa: E402


def schema() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(Settings(database_url="sqlite://", media_dir=Path(tmp) / "media", decision_backend="off"))
        return app.openapi()


def main(argv: list[str]) -> int:
    text = json.dumps(schema(), indent=2, sort_keys=True) + "\n"
    if argv:
        Path(argv[0]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
