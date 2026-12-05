"""vision-calibrate: derive per-test reference colours from lab-labelled strip measurements (experiment M3).

Input CSV columns: ``test,truth,L,a,b`` and optionally ``lot`` (base-milk lot). ``truth`` is the ACCREDITED LAB's call
(positive / negative), not the design intent and not the human kit reader. L,a,b are the zone colours the reader measured
on white-balanced photos (``vision-extract --type strip`` prints them per test).

Method: negative / positive reference = per-channel median of the lab-negative / lab-positive measurements; ``max_delta_e``
= 1.25 x the 95th percentile of dE2000 of the measurements to their own class reference; ``margin`` = the smallest value
(on a 0.05 grid) at which the calibration set has no confident wrong calls, so the price of safety, the share of "unclear",
is reported rather than hidden. Fit on a CALIBRATION set of lots and report accuracy on DIFFERENT lots; never both on the
same samples. See docs/vision.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict

from .._cli import friendly, missing_extra_message

try:  # NumPy is needed for the fit; `--help` must work without it
    import numpy as np

    from .color import delta_e2000
except ImportError as _exc:  # pragma: no cover - exercised by tests with the import mocked absent
    np = None  # type: ignore[assignment]
    _IMPORT_ERROR: ImportError | None = _exc
else:
    _IMPORT_ERROR = None


def fit_test(rows: list[dict]) -> dict:
    neg = np.array([[r["L"], r["a"], r["b"]] for r in rows if r["truth"] == "negative"], float)
    pos = np.array([[r["L"], r["a"], r["b"]] for r in rows if r["truth"] == "positive"], float)
    if len(neg) == 0 or len(pos) == 0:
        raise ValueError("need at least one lab-negative and one lab-positive measurement")
    rn, rp = np.median(neg, axis=0), np.median(pos, axis=0)
    own = np.concatenate([delta_e2000(neg, rn), delta_e2000(pos, rp)])
    max_de = float(1.25 * np.percentile(own, 95))
    all_lab = np.vstack([neg, pos])
    truth = np.array(["negative"] * len(neg) + ["positive"] * len(pos))
    dn, dp = delta_e2000(all_lab, rn), delta_e2000(all_lab, rp)
    marg = np.abs(dp - dn) / np.maximum(dp + dn, 1e-9)
    guess = np.where(dn < dp, "negative", "positive")
    chosen, unclear = 0.95, None
    for m in np.arange(0.0, 1.0, 0.05):
        called = (marg >= m) & (np.minimum(dn, dp) <= max_de)
        if not np.any(called & (guess != truth)):
            chosen = round(float(m), 2)
            unclear = float(np.mean(~called))
            break
    called = (marg >= chosen) & (np.minimum(dn, dp) <= max_de)
    return {"negative": [round(float(v), 2) for v in rn], "positive": [round(float(v), 2) for v in rp],
            "max_delta_e": round(max_de, 1), "margin": chosen,
            "_fit": {"n_negative": len(neg), "n_positive": len(pos), "separation_dE2000": round(float(delta_e2000(rn, rp)), 1),
                     "calibration_unclear_rate": round(unclear if unclear is not None else 1.0, 3),
                     "calibration_wrong_calls": int(np.sum(called & (guess != truth)))}}


@friendly("vision-calibrate")
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="vision-calibrate", description=__doc__.split("\n\n")[0])
    ap.add_argument("measurements", help="CSV: test,truth,L,a,b[,lot]")
    ap.add_argument("--min-per-class", type=int, default=20)
    a = ap.parse_args(argv)
    if _IMPORT_ERROR is not None:
        print(missing_extra_message("vision-calibrate", _IMPORT_ERROR), file=sys.stderr)
        return 2
    by_test: dict[str, list[dict]] = defaultdict(list)
    with open(a.measurements, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["truth"] not in ("positive", "negative"):
                continue
            by_test[r["test"]].append({"truth": r["truth"], "L": float(r["L"]), "a": float(r["a"]), "b": float(r["b"])})
    out: dict = {"tests": {}, "warnings": []}
    for test, rows in sorted(by_test.items()):
        fit = fit_test(rows)
        out["tests"][test] = fit
        for cls in ("n_negative", "n_positive"):
            if fit["_fit"][cls] < a.min_per_class:
                out["warnings"].append(f"{test}: only {fit['_fit'][cls]} {cls[2:]} samples (< {a.min_per_class}); "
                                       "references are not reliable. Expect wide uncertainty.")
    out["next_steps"] = ["Paste `tests` into a COPY of the kit profile and set calibrated=true only after the validation step.",
                         "Validate on lots NOT used here; report sensitivity/specificity with Wilson CIs per M3 section 10.",
                         "Recalibrate on every new kit lot."]
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
