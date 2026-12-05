"""vision-synth: write synthetic photos + ground-truth JSON to a directory. SYNTHETIC: does not validate real-world accuracy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .dataset import ALL_CONDITIONS, DOC_TYPES, generate


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--kind", choices=[*DOC_TYPES, "strip"], action="append", help="repeat; default all")
    ap.add_argument("--condition", choices=sorted(ALL_CONDITIONS), action="append", help="repeat; default clean+field")
    ap.add_argument("-n", type=int, default=3, help="samples per kind and condition")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--kit", default="demo_panel6")
    a = ap.parse_args(argv)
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
