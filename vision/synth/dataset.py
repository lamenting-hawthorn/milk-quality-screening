"""Seeded dataset generation: (doc type, condition) -> degraded photo + ground truth."""
from __future__ import annotations

from collections.abc import Iterator

import numpy as np

from ..strips.kit import Kit, load_kit
from .common import CONDITIONS, degrade, place_on_desk
from .documents import Sample, make_lab_result, make_label, make_receipt, make_register
from .strips import STRIP_CONDITIONS, make_strip

ALL_CONDITIONS: dict[str, dict] = {**CONDITIONS, **STRIP_CONDITIONS}
DOC_TYPES = ("receipt", "register", "lab_result", "label")
STRIP_KINDS = ("strip",)
DOC_CONDITIONS = tuple(CONDITIONS)
STRIP_COND_NAMES = ("clean", "rotate", "perspective", "blur", "blur_heavy", "noise", "dim", "lowlight", "glare", "jpeg", "field", "harsh",
                    "overexposed", "no_card", "colorcast", "colorcast_no_card", "white_bg")
_MAKERS = {"receipt": make_receipt, "register": make_register, "lab_result": make_lab_result, "label": make_label}


def generate(kind: str, condition: str, n: int, seed: int = 0, kit: Kit | str = "demo_panel6",
             borderline_share: float = 0.0) -> Iterator[Sample]:
    """Yield ``n`` degraded samples. ``kind`` is a document type or "strip". Deterministic for (kind, condition, seed)."""
    cond = ALL_CONDITIONS[condition]
    kit_obj = load_kit(kit) if isinstance(kit, str) else kit
    for i in range(n):
        rng = np.random.default_rng([seed, i, sum(map(ord, kind + condition))])  # stable across runs (no hash())
        if kind == "strip":
            labels = None
            if borderline_share and rng.random() < borderline_share:
                labels = {z.test: "borderline" for z in kit_obj.test_zones() if z.test}
            analyte = None
            if any(z.test is None for z in kit_obj.test_zones()):
                analyte = str(rng.choice(sorted(kit_obj.tests)))
                labels = labels and {analyte: "borderline"}
            s = make_strip(rng, kit_obj, analyte=analyte, labels=labels, with_card=not cond.get("no_card"),
                           bg=cond.get("bg", "grey"))
            s.image = degrade(s.image, cond, rng) if any(k not in ("no_card", "bg") for k in cond) else s.image
        else:
            s = _MAKERS[kind](rng)
            s.image = degrade(place_on_desk(s.image, rng), cond, rng) if cond else s.image
        s.meta["condition"] = condition
        yield s
