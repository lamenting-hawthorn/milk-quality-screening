"""M2 - retrospective check of screening flags against plant lab records.

The pipeline is run *blind* (month by month, each month seeing only earlier months, exactly
like :func:`pipeline.run_pipeline`) and the resulting flags are then matched to a plant lab log.

Lab log CSV schema (header names are case-insensitive)
------------------------------------------------------
============  ========  ==========================================================================
column        required  meaning
============  ========  ==========================================================================
date          yes       Sample/consignment date: ``YYYY-MM-DD`` or ``DD-MM-YYYY``
shift         yes       ``M``/``Morning`` or ``E``/``Evening``; blank matches either shift
dcs           yes       Society (DCS) number
vehicle       no        Vehicle number; when given it must equal the workbook ``vehicle``
test          yes       Test name (free text, e.g. ``MBRT``, ``adulteration_screen``)
result        yes       ``pass``/``fail`` (also ``negative``/``positive``, ``not_detected``/``detected``)
rejected      yes       ``yes``/``no`` - was the consignment rejected
adulterant    no        Adulterant found, if any (free text; blank when none)
============  ========  ==========================================================================

A lab row is a **confirmed problem** when ``result`` is ``fail``/``positive``/``detected`` or
``rejected`` is ``yes``. All other rows are lab-clean.

Important: the lab only tests a subset of consignments, usually those already suspected for
other reasons. Recall and precision are therefore computed over lab-tested consignments only
and are subject to selection bias; they are not performance on all milk collected.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

import pipeline
from experiments.common import fmt_rate, load_month_frames, reportable_keys, wilson_interval

POSITIVE_RESULTS = {"fail", "failed", "positive", "detected", "adulterated"}
NEGATIVE_RESULTS = {"pass", "passed", "negative", "not_detected", "not detected", "clean", "ok"}
YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0", ""}

SELECTION_BIAS_NOTE = (
    "Recall and precision are computed only over consignments the plant lab chose to test. Labs tend to "
    "test consignments that already look suspicious, so these figures are subject to selection bias and "
    "do not describe performance on all milk collected."
)


def parse_shift(value: object) -> str | None:
    """Normalise a shift label to ``M``/``E``; return ``None`` for blank (matches either)."""
    text = str(value).strip().upper() if value is not None and not pd.isna(value) else ""
    if text in {"", "NAN", "ANY", "*"}:
        return None
    mapped = {"M": "M", "MORNING": "M", "E": "E", "EVENING": "E"}.get(text)
    if mapped is None:
        raise ValueError(f"Unrecognised shift {value!r} in lab log")
    return mapped


def _parse_date(value: object) -> pd.Timestamp:
    text = str(value).strip()
    iso = len(text) >= 8 and text[:4].isdigit() and text[4] == "-"
    parsed = pd.to_datetime(text, errors="coerce") if iso else pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(parsed):
        raise ValueError(f"Unparseable date {value!r} in lab log")
    return pd.Timestamp(parsed).normalize()


def read_lab_log(path: str | Path) -> pd.DataFrame:
    """Read and validate a lab log CSV; add normalised ``confirmed`` and ``lab_date`` columns."""
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw.columns = [c.strip().lower() for c in raw.columns]
    missing = {"date", "shift", "dcs", "test", "result", "rejected"} - set(raw.columns)
    if missing:
        raise ValueError(f"Lab log is missing required column(s): {sorted(missing)}")
    for optional in ("vehicle", "adulterant"):
        if optional not in raw.columns:
            raw[optional] = ""
    out = raw.copy()
    out["lab_date"] = [_parse_date(v) for v in raw["date"]]
    out["shift_norm"] = pd.Series([parse_shift(v) for v in raw["shift"]], index=raw.index, dtype=object)
    out["dcs"] = pd.to_numeric(raw["dcs"], errors="raise").astype(int)
    results = raw["result"].str.strip().str.lower()
    bad = results[~results.isin(POSITIVE_RESULTS | NEGATIVE_RESULTS)]
    if len(bad):
        raise ValueError(f"Unrecognised lab result value(s): {sorted(set(bad))}")
    rejected = raw["rejected"].str.strip().str.lower()
    bad_rej = rejected[~rejected.isin(YES | NO)]
    if len(bad_rej):
        raise ValueError(f"Unrecognised rejected value(s): {sorted(set(bad_rej))}")
    out["confirmed"] = results.isin(POSITIVE_RESULTS) | rejected.isin(YES)
    return out.reset_index(drop=True)


def run_blind(frames: dict[tuple[int, int], pd.DataFrame], analyze=None) -> pd.DataFrame:
    """Run the engine month by month with prior months only; return one row per record.

    Columns: facility, serial_no, dcs, date (Timestamp), shift, vehicle, flagged (bool),
    screened (bool; the month had a baseline so a flag was possible), year, month.
    """
    analyze = analyze or (lambda df, hist: pipeline.analyze_month(df, historical_month_stats=hist))
    history = pd.DataFrame()
    parts = []
    for (year, month), month_frame in sorted(frames.items()):
        for facility, fdf in month_frame.groupby("facility", sort=True):
            fdf = fdf.reset_index(drop=True)
            result = analyze(fdf, history)
            hits = reportable_keys(result)
            baselines = result.get("baselines")
            screened_dcs = set(baselines["dcs"].astype(int)) if baselines is not None and len(baselines) else set()
            keys = list(zip(fdf["facility"].astype(str), fdf["serial_no"].astype(int), strict=True))
            parts.append(
                pd.DataFrame(
                    {
                        "facility": fdf["facility"].astype(str),
                        "serial_no": fdf["serial_no"].astype(int),
                        "dcs": fdf["dcs"].astype(int),
                        "date": pd.to_datetime(fdf["date"], format="%d-%m-%Y"),
                        "shift": fdf["shift"],
                        "vehicle": fdf["vehicle"].astype(str).str.strip() if "vehicle" in fdf else "",
                        "flagged": [k in hits for k in keys],
                        "screened": fdf["dcs"].astype(int).isin(screened_dcs).to_numpy(),
                        "year": year,
                        "month": month,
                    }
                )
            )
            history = pd.concat([history, result["month_stats"]], ignore_index=True)
    return pd.concat(parts, ignore_index=True)


def match_lab_to_flags(
    records: pd.DataFrame, lab: pd.DataFrame, tolerance_days: int = 0, lead_window_days: int = 14
) -> pd.DataFrame:
    """Match each lab row to workbook records and derive flag status and lead time.

    A lab row matches records with the same DCS, the same shift (if the lab row gives one),
    the same vehicle (if given) and a date within ``tolerance_days``. It is *flagged* when any
    matched record is flagged. ``lead_days`` (confirmed, flagged rows only) is the lab date minus
    the earliest flagged date for that DCS within ``lead_window_days`` before the lab date
    through the tolerance window.
    """
    rows = []
    by_dcs = {int(d): g for d, g in records.groupby("dcs")}
    for lab_row in lab.to_dict("records"):
        group = by_dcs.get(int(lab_row["dcs"]))
        matched = pd.DataFrame()
        if group is not None:
            mask = (group["date"] - lab_row["lab_date"]).abs() <= pd.Timedelta(days=tolerance_days)
            if isinstance(lab_row["shift_norm"], str):
                mask &= group["shift"] == lab_row["shift_norm"]
            vehicle = str(lab_row.get("vehicle", "")).strip()
            if vehicle:
                mask &= group["vehicle"] == vehicle
            matched = group[mask]
        status = "unmatched"
        flagged = False
        lead = np.nan
        if len(matched):
            if not matched["screened"].any():
                status = "not_screened"
            else:
                status = "evaluated"
                flagged = bool(matched["flagged"].any())
        if status == "evaluated" and lab_row["confirmed"] and group is not None:
            window = group[
                group["flagged"]
                & (group["date"] >= lab_row["lab_date"] - pd.Timedelta(days=lead_window_days))
                & (group["date"] <= lab_row["lab_date"] + pd.Timedelta(days=tolerance_days))
            ]
            if len(window):
                lead = float((lab_row["lab_date"] - window["date"].min()).days)
        rows.append({**lab_row, "match_status": status, "matched_records": int(len(matched)), "flagged": flagged, "lead_days": lead})
    return pd.DataFrame(rows)


def summarise(records: pd.DataFrame, matched: pd.DataFrame, tolerance_days: int) -> dict:
    """Compute recall, precision, flag load, lead time and the confusion summary."""
    ev = matched[matched["match_status"] == "evaluated"]
    tp = int((ev["flagged"] & ev["confirmed"]).sum())
    fp = int((ev["flagged"] & ~ev["confirmed"]).sum())
    fn = int((~ev["flagged"] & ev["confirmed"]).sum())
    tn = int((~ev["flagged"] & ~ev["confirmed"]).sum())
    screened = records[records["screened"]]
    n_flags = int(records["flagged"].sum())
    leads = ev.loc[ev["confirmed"] & ev["flagged"], "lead_days"].dropna()

    def rate(num: int, den: int) -> dict:
        lo, hi = wilson_interval(num, den)
        return {"value": num / den if den else None, "numerator": num, "denominator": den, "ci_low": lo if den else None, "ci_high": hi if den else None}

    # Flagged records that no lab row matched: reported so unverified flags stay visible.
    lab_matched_serials = set()
    for lab_row in matched[matched["match_status"] == "evaluated"].to_dict("records"):
        group = records[(records["dcs"] == lab_row["dcs"]) & (records["screened"])]
        mask = (group["date"] - lab_row["lab_date"]).abs() <= pd.Timedelta(days=tolerance_days)
        if isinstance(lab_row["shift_norm"], str):
            mask &= group["shift"] == lab_row["shift_norm"]
        lab_matched_serials |= set(zip(group[mask]["facility"], group[mask]["serial_no"], strict=True))
    flagged_keys = set(zip(records[records["flagged"]]["facility"], records[records["flagged"]]["serial_no"], strict=True))
    return {
        "tolerance_days": tolerance_days,
        "records_total": int(len(records)),
        "records_screened": int(len(screened)),
        "flags_total": n_flags,
        "flags_per_1000_screened_records": 1000 * n_flags / len(screened) if len(screened) else None,
        "lab_rows_total": int(len(matched)),
        "lab_rows_evaluated": int(len(ev)),
        "lab_rows_unmatched": int((matched["match_status"] == "unmatched").sum()),
        "lab_rows_not_screened": int((matched["match_status"] == "not_screened").sum()),
        "recall_lab_tested_only": rate(tp, tp + fn),
        "precision_lab_tested_only": rate(tp, tp + fp),
        "specificity_lab_tested_only": rate(tn, tn + fp),
        "confusion": {"true_positive": tp, "false_positive": fp, "false_negative": fn, "true_negative": tn},
        "flags_without_lab_test": int(len(flagged_keys - lab_matched_serials)),
        "lead_time_days": {
            "n": int(len(leads)),
            "median": float(leads.median()) if len(leads) else None,
            "mean": float(leads.mean()) if len(leads) else None,
            "max": float(leads.max()) if len(leads) else None,
        },
        "selection_bias_note": SELECTION_BIAS_NOTE,
    }


def render_markdown(summary: dict) -> str:
    """Render the markdown report for a :func:`summarise` result."""
    c = summary["confusion"]
    rec, prec = summary["recall_lab_tested_only"], summary["precision_lab_tested_only"]
    lead = summary["lead_time_days"]
    per_k = summary["flags_per_1000_screened_records"]
    lines = [
        "# M2 retrospective check against plant lab records",
        "",
        f"> **Selection bias warning.** {SELECTION_BIAS_NOTE}",
        "",
        f"Date tolerance: +/-{summary['tolerance_days']} day(s).",
        "",
        "## Headline numbers",
        "",
        f"- Recall (lab-confirmed problems that were flagged, lab-tested consignments only): "
        f"{fmt_rate(rec['numerator'], rec['denominator'])}",
        f"- Precision (flagged lab-tested consignments that lab confirmed): {fmt_rate(prec['numerator'], prec['denominator'])}",
        f"- Flags per 1,000 screened records: {per_k:.1f}" if per_k is not None else "- Flags per 1,000 screened records: n/a",
        (
            f"- Lead time (lab date minus earliest flag, days): median {lead['median']:.1f}, mean {lead['mean']:.1f}, "
            f"max {lead['max']:.0f} over {lead['n']} confirmed flagged consignments"
            if lead["n"]
            else "- Lead time: no confirmed, flagged consignments"
        ),
        "",
        "## Confusion summary (lab-tested, screened consignments)",
        "",
        "| | Lab confirmed problem | Lab clean |",
        "|---|---|---|",
        f"| Flagged | {c['true_positive']} | {c['false_positive']} |",
        f"| Not flagged | {c['false_negative']} | {c['true_negative']} |",
        "",
        "## Coverage",
        "",
        f"- Records: {summary['records_total']} total, {summary['records_screened']} in months/societies with a baseline.",
        f"- Flags: {summary['flags_total']} ({summary['flags_without_lab_test']} with no matching lab test, "
        "excluded from precision).",
        f"- Lab rows: {summary['lab_rows_total']} total; {summary['lab_rows_evaluated']} evaluated, "
        f"{summary['lab_rows_unmatched']} matched no workbook record, {summary['lab_rows_not_screened']} fell where the engine "
        "had no baseline (excluded).",
        "",
        "A flag is a prompt for confirmatory testing, not evidence of a specific adulterant.",
    ]
    return "\n".join(lines) + "\n"


def run_retrospective(
    source_dir: str | Path, lab_log: str | Path, tolerance_days: int = 0, lead_window_days: int = 14, analyze=None
) -> dict:
    """Run blind screening on ``source_dir`` and compare it with ``lab_log``."""
    records = run_blind(load_month_frames(source_dir), analyze=analyze)
    lab = read_lab_log(lab_log)
    matched = match_lab_to_flags(records, lab, tolerance_days, lead_window_days)
    return {"records": records, "matched": matched, "summary": summarise(records, matched, tolerance_days)}


def write_outputs(result: dict, output_dir: str | Path) -> dict[str, str]:
    """Write per-lab-row CSV, summary JSON and markdown report."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["lab_date", "shift", "dcs", "vehicle", "test", "result", "rejected", "adulterant", "confirmed", "match_status", "matched_records", "flagged", "lead_days"]
    csv_path = out / "retrospective_matches.csv"
    result["matched"][cols].to_csv(csv_path, index=False)
    json_path = out / "retrospective_summary.json"
    json_path.write_text(json.dumps(result["summary"], indent=2, default=float) + "\n", encoding="utf-8")
    md_path = out / "retrospective_report.md"
    md_path.write_text(render_markdown(result["summary"]), encoding="utf-8")
    return {"csv": str(csv_path), "json": str(json_path), "markdown": str(md_path)}


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``milk-quality-retrospective``."""
    p = argparse.ArgumentParser(description="M2: compare blind screening flags with plant lab records.")
    p.add_argument("--source-dir", help="Folder of monthly workbooks.")
    p.add_argument("--lab-log", help="Lab log CSV (see docs/experiments.md for the schema).")
    p.add_argument("--output-dir", default="retrospective-output")
    p.add_argument("--tolerance-days", type=int, default=0, help="Match lab rows to records within +/- this many days.")
    p.add_argument("--lead-window-days", type=int, default=14, help="Look-back window for lead time.")
    p.add_argument("--write-example", metavar="DIR", help="Write a synthetic workbook folder + lab log into DIR and exit.")
    args = p.parse_args(argv)
    if args.write_example:
        from experiments.synthetic import generate_retrospective_example

        print(json.dumps(generate_retrospective_example(args.write_example), indent=2))
        return 0
    if not args.source_dir or not args.lab_log:
        p.error("--source-dir and --lab-log are required (or use --write-example DIR)")
    result = run_retrospective(args.source_dir, args.lab_log, args.tolerance_days, args.lead_window_days)
    paths = write_outputs(result, args.output_dir)
    print(json.dumps({"summary": result["summary"], "outputs": paths}, indent=2, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
