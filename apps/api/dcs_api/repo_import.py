"""Import the repository's top-level packages (`pipeline`, `experiments`, `reports`, `vision`).

They are installed with `pip install -e .`, or found next to `apps/` in a checkout. The Docker image holds only
`apps/`, so there the import fails and the endpoints that need them answer 503."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType


class RepoModuleUnavailable(RuntimeError):
    pass


def import_repo_module(name: str) -> ModuleType:
    try:
        return importlib.import_module(name)
    except ImportError:
        root = Path(__file__).resolve().parents[3]
        if (root / f"{name.split('.')[0]}").exists() or (root / f"{name}.py").exists():
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
            try:
                return importlib.import_module(name)
            except ImportError as exc:
                raise RepoModuleUnavailable(f"{name} is not installed on this server") from exc
        raise RepoModuleUnavailable(f"{name} is not installed on this server") from None
