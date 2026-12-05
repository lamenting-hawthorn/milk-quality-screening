"""Bridge to the repository's optional `vision` package (photo -> PROPOSED values, never a confirmed record).

The package is imported lazily so the API runs without it (``DCS_VISION=0`` or simply not installed): the extraction
endpoint then answers 503 and the rapid-test upload ignores ``read_strip``. Heavy backends (RapidOCR, Mirage) load on
first use. Tests inject a fake backend / strip reader via the constructor.
"""
from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger("dcs_api.vision")


class VisionUnavailable(RuntimeError):
    pass


def _import_vision():
    try:
        import vision  # noqa: F401
    except ImportError:
        root = Path(__file__).resolve().parents[3]
        if (root / "vision").is_dir() and str(root) not in sys.path:
            sys.path.insert(0, str(root))
        try:
            import vision  # noqa: F401, F811
        except ImportError as exc:
            raise VisionUnavailable("the vision package is not installed") from exc
    import vision as v

    return v


class VisionService:
    def __init__(self, settings, backend: Any | None = None, strip_reader: Callable[..., Any] | None = None):
        self.settings = settings
        self._backend = backend
        self._strip_reader = strip_reader
        self._slots = threading.BoundedSemaphore(max(1, settings.vision_max_concurrent))
        self._lock = threading.Lock()
        self._config = None

    # -- availability ---------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(self.settings.vision_enabled)

    def acquire(self) -> bool:
        return self._slots.acquire(blocking=False)

    def release(self) -> None:
        self._slots.release()

    def _cfg(self):
        v = _import_vision()
        if self._config is None:
            path = self.settings.vision_config_path
            self._config = v.VisionConfig.from_json(path) if path else v.VisionConfig()
        return self._config

    def backend(self):
        if self._backend is None:
            with self._lock:
                if self._backend is None:
                    _import_vision()
                    from vision.backends import get_backend

                    try:
                        self._backend = get_backend(self.settings.vision_backend)
                    except (ImportError, ValueError) as exc:
                        raise VisionUnavailable(str(exc)) from exc
        return self._backend

    # -- work -------------------------------------------------------------
    def extract(self, data: bytes, doc_type: str) -> Any:
        v = _import_vision()
        return v.extract_document(data, doc_type, self.backend(), self._cfg())

    def read_strip(self, data: bytes, analyte: str) -> dict | None:
        """Strip-reader proposal for one analyte as a plain dict, or None if the reader is unavailable."""
        try:
            if self._strip_reader is not None:
                reading = self._strip_reader(data, analyte)
            else:
                _import_vision()
                from vision.strips import read_strip

                reading = read_strip(data, self.settings.strip_kit, analyte=analyte)
        except (VisionUnavailable, ImportError) as exc:
            log.warning("strip reader unavailable: %s", exc)
            return None
        except Exception:  # noqa: BLE001 - a bad photo must never break saving the human result
            log.exception("strip reader failed")
            return {"status": "error", "requires_confirmation": True}
        d = reading.to_dict() if hasattr(reading, "to_dict") else dict(reading)
        zone = next((t for t in d.get("tests", []) if t["test"] == analyte), None)
        return {"status": d["status"], "kit_id": d["kit_id"], "calibrated": d["calibrated"],
                "analyte": analyte, "result": zone["result"] if zone else "unclear",
                "confidence": zone["confidence"] if zone else 0.0, "reasons": zone["reasons"] if zone else d.get("notes", []),
                "control": d.get("control"), "quality": d.get("quality"), "requires_confirmation": True,
                "disclaimer": d.get("disclaimer")}
