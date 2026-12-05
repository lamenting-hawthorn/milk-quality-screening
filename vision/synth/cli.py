"""vision-synth: write synthetic photos + ground-truth JSON to a directory. SYNTHETIC: does not validate real-world accuracy."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .._cli import friendly, missing_extra_message

try:  # NumPy and Pillow are optional extras; `--help` must work without them
    from .dataset import ALL_CONDITIONS, DOC_TYPES, generate
except ImportError as _exc:  # pragma: no cover - exercised by tests with the import mocked absent
    ALL_CONDITIONS, DOC_TYPES, generate = {}, (), None  # type: ignore[assignment]
    _IMPORT_ERROR: ImportError | None = _exc
else:
    _IMPORT_ERROR = None


@friendly("vision-synth")
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--kind", choices=[*DOC_TYPES, "strip"] if DOC_TYPES else None, action="append", help="repeat; default all")
    ap.add_argument("--condition", choices=sorted(ALL_CONDITIONS) or None, action="append", help="repeat; default clean+field")
    ap.add_argument("-n", type=int, default=3, help="samples per kind and condition")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--kit", default="demo_panel6")
    a = ap.parse_args(argv)
    if _IMPORT_ERROR is not None:
        print(missing_extra_message("vision-synth", _IMPORT_ERROR), file=sys.stderr)
        return 2
    a.out.mkdir(parents=True, exist_ok=True)
    count = 0
    for kind in a.kind or [*DOC_TYPES, "strip"]:
        for cond in a.condition or ["clean", "field"]:
            for i, s in enumerate(generate(kind, cond, a.n, a.seed, a.kit, borderline_share=0.2 if kind == "strip" else 0)):
                stem = f"{kind}_{cond}_{i:03d}"
                s.image.save(a.out / f"{stem}.jpg", quality=92)
                (a.out / f"{stem}.json").write_text(json.dumps({"truth": s.truth, "meta": {
                    k: v for k, v in s.meta.items() if k != "text_lines"}, "synthetic": True}, indent=1))
                count += 1
    print(f"wrote {count} synthetic samples to {a.out} (synthetic: not evidence of real-world accuracy)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
