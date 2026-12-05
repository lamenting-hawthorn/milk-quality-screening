"""vision-eval: field accuracy, character error rate, strip accuracy and "unclear" rate per condition on SYNTHETIC photos.

SYNTHETIC IMAGES DO NOT VALIDATE REAL-WORLD ACCURACY. They are clean renders with simulated blur / noise / rotation /
perspective / lighting / glare. Use this to catch regressions and to compare backends on the same inputs, never as a claim
about performance on real slips, registers, tubes or strips.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
from collections import defaultdict
from typing import Any

from ._cli import friendly, missing_extra_message
from .parsing import group_rows

try:  # the synthetic generators need NumPy and Pillow; `--help` must still work without them
    from .synth.dataset import DOC_CONDITIONS, DOC_TYPES, STRIP_COND_NAMES, generate
except ImportError as _exc:  # pragma: no cover - exercised by tests with the import mocked absent
    DOC_CONDITIONS = DOC_TYPES = STRIP_COND_NAMES = ()
    generate = None  # type: ignore[assignment]
    _SYNTH_IMPORT_ERROR: ImportError | None = _exc
else:
    _SYNTH_IMPORT_ERROR = None

SYNTHETIC_NOTE = ("SYNTHETIC IMAGES: these numbers check the pipeline and compare backends. They do NOT validate "
                  "real-world accuracy on real slips, registers, labels or strips.")


# ---------------------------------------------------------------- metrics
def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s).upper()


def cer(ocr_lines, truth_lines: list[str]) -> tuple[int, int]:
    """(edit distance, reference length) between OCR reading-order text and the rendered text, spaces ignored."""
    hyp = _squash("".join(r.text for r in group_rows(ocr_lines)))
    ref = _squash("".join(truth_lines))
    return levenshtein(hyp, ref), max(1, len(ref))


def _eq(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) < 1e-6
    return re.sub(r"\s+", "", str(a)).lower() == re.sub(r"\s+", "", str(b)).lower()


class Tally:
    """Per-(group) field counters: n, correct, missing, flagged (review or missing), silent_wrong (wrong yet status ok)."""

    def __init__(self):
        self.n = self.correct = self.missing = self.flagged = self.silent_wrong = 0
        self.cer_num = self.cer_den = 0
        self.latency: list[float] = []

    def add(self, truth: Any, f) -> None:
        self.n += 1
        ok = f is not None and _eq(f.value, truth)
        self.correct += ok
        miss = f is None or f.value is None
        self.missing += miss
        self.flagged += f is None or f.status != "ok"
        self.silent_wrong += (not ok) and (f is not None and f.status == "ok")

    def row(self) -> dict:
        n = max(1, self.n)
        wrong = self.n - self.correct
        return {"fields": self.n, "accuracy": round(self.correct / n, 4), "missing_rate": round(self.missing / n, 4),
                "silent_error_rate": round(self.silent_wrong / n, 4),
                "wrong_flagged_share": round(1 - self.silent_wrong / wrong, 4) if wrong else None,
                "flag_rate": round(self.flagged / n, 4),
                "cer": round(self.cer_num / self.cer_den, 4) if self.cer_den else None,
                "mean_ocr_ms": round(sum(self.latency) / len(self.latency), 1) if self.latency else None}


def _align_rows(truth_rows: list[dict], got_rows: list[dict], key: str) -> list[tuple[dict, dict | None]]:
    t_keys = [str(r[key]).lower() for r in truth_rows]
    g_keys = [str(r[key].value).lower() if r[key].value is not None else "\0" for r in got_rows]
    sm = difflib.SequenceMatcher(a=t_keys, b=g_keys, autojunk=False)
    pair: dict[int, int] = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            pair[blk.a + k] = blk.b + k
    return [(t, got_rows[pair[i]] if i in pair else None) for i, t in enumerate(truth_rows)]


def score_doc(sample, res, tally: Tally) -> None:
    t = sample.truth
    if sample.doc_type == "receipt":
        for k, v in t.items():
            tally.add(v, res.fields.get(k))
    elif sample.doc_type == "label":
        tally.add(t["sample_id"], res.fields.get("sample_id"))
    elif sample.doc_type == "register":
        tally.add(t["date"], res.fields.get("date"))
        tally.add(t["shift"], res.fields.get("shift"))
        for tr, gr in _align_rows(t["rows"], res.rows, "farmer_id"):
            for k in ("farmer_id", "quantity_l", "fat_pct", "snf_pct"):
                tally.add(tr[k], gr.get(k) if gr else None)
    elif sample.doc_type == "lab_result":
        tally.add(t["sample_id"], res.fields.get("sample_id"))
        tally.add(t["date"], res.fields.get("date"))
        got = res.rows
        sm = difflib.SequenceMatcher(a=[_squash(r["test"]) for r in t["rows"]],
                                     b=[_squash(g["test"].value or "") for g in got], autojunk=False)
        pair = {blk.a + k: blk.b + k for blk in sm.get_matching_blocks() for k in range(blk.size)}
        for i, tr in enumerate(t["rows"]):
            g = got[pair[i]] if i in pair else None
            for k in ("test", "result", "unit", "method"):
                truth_v = tr[k]
                if k == "unit" and truth_v is None:
                    continue
                tally.add(truth_v, g.get(k) if g else None)


# ---------------------------------------------------------------- runners
class _Tap:
    """Wraps a backend and keeps its last OCRResult so CER needs no second (slow) read."""

    def __init__(self, backend):
        self._b, self.last = backend, None
        self.name = backend.name

    def read(self, image):
        self.last = self._b.read(image)
        return self.last


def eval_docs(backend, kinds, conditions, n, seed, config=None) -> dict:
    from .extract import extract_document

    out: dict = {}
    real = backend
    backend = _Tap(real) if real is not None else None
    for kind in kinds:
        for cond in conditions:
            tally = Tally()
            for s in generate(kind, cond, n, seed):
                t0 = time.perf_counter()
                res = extract_document(s.image, kind, backend, config)
                wall = (time.perf_counter() - t0) * 1000
                tally.latency.append(res.ocr_latency_ms or wall)
                score_doc(s, res, tally)
                if backend is not None and kind != "label" and backend.last is not None:
                    d, r = cer(backend.last.lines, s.meta["text_lines"])
                    tally.cer_num += d
                    tally.cer_den += r
            out[f"{kind}/{cond}"] = tally.row()
    return out


def eval_strips(kit_name, conditions, n, seed, borderline_share=0.2) -> dict:
    from .strips import load_kit, read_strip

    kit = load_kit(kit_name)
    out: dict = {}
    for cond in conditions:
        c = defaultdict(int)
        ms = []
        for s in generate("strip", cond, n, seed, kit, borderline_share):
            r = read_strip(s.image, kit, analyte=s.truth.get("analyte"))
            ms.append(r.latency_ms)
            c["images"] += 1
            c["not_found"] += r.status != "read"
            for test, label in s.truth["tests"].items():
                z = r.result_for(test)
                got = z.result if z else "unclear"
                if label == "borderline":
                    c["borderline"] += 1
                    c["borderline_unclear"] += got == "unclear"
                    c["borderline_confident"] += got != "unclear"
                    continue
                c["clear"] += 1
                c["correct"] += got == label
                c["unclear"] += got == "unclear"
                c["false_call"] += got not in (label, "unclear")  # confident AND wrong: the dangerous case
                if label == "positive":
                    c["pos"] += 1
                    c["pos_called_negative"] += got == "negative"
        def rate(x):
            return round(x / c["clear"], 4) if c["clear"] else None

        out[f"strip/{cond}"] = {
            "images": c["images"], "tests": c["clear"], "accuracy": rate(c["correct"]),
            "unclear_rate": rate(c["unclear"]), "false_call_rate": rate(c["false_call"]),
            "missed_positive_rate": round(c["pos_called_negative"] / c["pos"], 4) if c["pos"] else None,
            "strip_not_found_rate": round(c["not_found"] / max(1, c["images"]), 4),
            "borderline_unclear_rate": round(c["borderline_unclear"] / c["borderline"], 4) if c["borderline"] else None,
            "mean_ms": round(sum(ms) / len(ms), 1) if ms else None}
    return out


# ---------------------------------------------------------------- CLI
def _table(title: str, rows: dict) -> str:
    if not rows:
        return ""
    cols = list(next(iter(rows.values())))
    w = max(len(k) for k in rows)
    lines = [f"\n{title}", " " * w + "  " + "  ".join(f"{c[:14]:>14}" for c in cols)]
    for k, v in rows.items():
        lines.append(f"{k:<{w}}  " + "  ".join(f"{'-' if v[c] is None else v[c]!s:>14}" for c in cols))
    return "\n".join(lines)


@friendly("vision-eval")
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vision-eval", description=__doc__.split("\n\n")[0])
    ap.add_argument("--suite", choices=["docs", "strips", "all"], default="all")
    ap.add_argument("--backend", default="rapidocr", help="rapidocr | mirage | fake (docs suite)")
    ap.add_argument("--weights", help="local mirage.cact")
    ap.add_argument("--doc-type", action="append", choices=DOC_TYPES or None, help="repeat; default all four")
    ap.add_argument("--doc-condition", action="append", choices=DOC_CONDITIONS or None, help="repeat; default clean,rotate,blur,noise,lowlight,glare,field,harsh")
    ap.add_argument("--strip-condition", action="append", choices=STRIP_COND_NAMES or None, help="repeat; default all")
    ap.add_argument("--kit", default="demo_panel6")
    ap.add_argument("-n", type=int, default=6, help="images per condition")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", help="write full results here")
    a = ap.parse_args(argv)
    if _SYNTH_IMPORT_ERROR is not None:
        print(missing_extra_message("vision-eval", _SYNTH_IMPORT_ERROR), file=sys.stderr)
        return 2

    result: dict = {"note": SYNTHETIC_NOTE, "n_per_condition": a.n, "seed": a.seed}
    print(SYNTHETIC_NOTE)
    if a.suite in ("docs", "all"):
        from .backends import get_backend

        kw = {"weights": a.weights} if a.backend == "mirage" and a.weights else {}
        backend = get_backend(a.backend, **kw)
        conds = a.doc_condition or ["clean", "rotate", "blur", "noise", "lowlight", "glare", "field", "harsh"]
        docs = eval_docs(backend, a.doc_type or list(DOC_TYPES), conds, a.n, a.seed)
        result["docs"] = {"backend": a.backend, "results": docs}
        print(_table(f"Documents (backend={a.backend}): field accuracy, silent errors, CER", docs))
    if a.suite in ("strips", "all"):
        strips = eval_strips(a.kit, a.strip_condition or list(STRIP_COND_NAMES), a.n, a.seed)
        result["strips"] = {"kit": a.kit, "calibrated": False, "results": strips}
        print(_table(f"Strips (kit={a.kit}, UNCALIBRATED placeholder colours)", strips))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
