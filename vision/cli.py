"""vision-extract: run extraction or strip reading on one photo and print the PROPOSED values as JSON."""
from __future__ import annotations

import argparse
import json
import sys

from ._cli import friendly
from .config import VisionConfig
from .extract import DOC_TYPES, extract_document


@friendly("vision-extract")
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vision-extract", description=__doc__)
    ap.add_argument("image")
    ap.add_argument("--type", default="auto", choices=[*DOC_TYPES, "auto", "strip"])
    ap.add_argument("--backend", default="rapidocr", help="rapidocr | mirage")
    ap.add_argument("--weights", help="local mirage.cact")
    ap.add_argument("--config", help="JSON file overriding plausibility ranges / thresholds")
    ap.add_argument("--kit", default="demo_panel6", help="strip kit profile (name or path)")
    ap.add_argument("--analyte", help="test name for single-pad kits")
    a = ap.parse_args(argv)
    if a.type == "strip":
        from .strips import read_strip

        out = read_strip(a.image, a.kit, a.analyte).to_dict()
    else:
        from .backends import get_backend

        backend = get_backend(a.backend, **({"weights": a.weights} if a.weights and a.backend == "mirage" else {}))
        cfg = VisionConfig.from_json(a.config) if a.config else None
        out = extract_document(a.image, a.type, backend, cfg).to_dict()
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
