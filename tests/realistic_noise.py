"""Realistic day-to-day noise generator and measurement harness.

Adapted from the independent stress test: society-level collection records for
three milk classes with *unclipped* Gaussian noise (the synthetic demo clips at
+/-1.4 sigma, which hides false alarms). SNF is formula-derived from CLR and fat
(SNF = 0.25*CLR + 0.22*fat + 0.72), as most analysers report it.

Used by tests/test_realistic_noise.py and runnable as a measurement script:

    python tests/realistic_noise.py --seeds 10            # detection and false alarms
    python tests/realistic_noise.py --seeds 10 --shared   # common-mode and route-cluster behaviour
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pipeline  # noqa: E402

FACILITY = "SimFacility"
CLASSES = {  # mean fat, mean CLR (temperature-corrected)
    "cow": (4.0, 27.5),
    "mixed": (5.5, 28.5),
    "buffalo": (6.6, 30.0),
}
SD = {"fat": 0.22, "clr": 0.45, "qty_rel": 0.08}  # per society-shift record
HISTORY = [(2025, 10), (2025, 11), (2025, 12), (2026, 1), (2026, 2)]
TARGET = (2026, 3)


def snf_from(clr, fat):
    return 0.25 * clr + 0.22 * fat + 0.72


def make_societies(rng, n_per_class=8):
    societies = []
    for cls, (fat0, clr0) in CLASSES.items():
        for i in range(n_per_class):
            societies.append({
                "dcs": 1000 + len(societies), "name": f"{cls}-{i}", "cls": cls,
                "fat0": fat0 + rng.normal(0, 0.15), "clr0": clr0 + rng.normal(0, 0.3),
                "qty0": rng.uniform(150, 900),
            })
    return societies


def month_frame(societies, year, month, rng, supply_class=False):
    days = pd.Period(f"{year}-{month:02d}").days_in_month
    drift = 0.04 * (month % 12)  # mild seasonal drift
    rows, serial = [], 1
    for d in range(1, days + 1):
        for shift in ("M", "E"):
            for s in societies:
                fat = s["fat0"] + drift * 0.5 + rng.normal(0, SD["fat"]) + (0.25 if shift == "E" else 0)
                clr = s["clr0"] - drift * 0.3 + rng.normal(0, SD["clr"])
                snf = snf_from(clr, fat) + rng.normal(0, 0.03)
                qty = s["qty0"] * (1 + rng.normal(0, SD["qty_rel"])) * (0.9 if shift == "E" else 1.0)
                row = {
                    "facility": FACILITY, "serial_no": serial, "dcs": s["dcs"], "society_name": s["name"],
                    "date": f"{d:02d}-{month:02d}-{year}", "shift": shift, "vehicle": f"V{s['dcs'] % 7}",
                    "qty": round(qty, 1), "fat_pct": round(fat, 2), "snf_pct": round(snf, 2), "clr": round(clr, 1),
                    "file_month": month, "file_year": year, "season": pipeline.season_for_month(month),
                    "_cls": s["cls"],
                }
                if supply_class:
                    row["milk_class"] = s["cls"]
                rows.append(row)
                serial += 1
    return pd.DataFrame(rows)


def build_scenario(seed, n_per_class=8, supply_class=False):
    """Return (societies, history month stats, clean target month) for one seed."""
    rng = np.random.default_rng(seed)
    societies = make_societies(rng, n_per_class)
    parts = []
    for year, month in HISTORY:
        frame = month_frame(societies, year, month, rng, supply_class).drop(columns="_cls")
        parts.append(pipeline.compute_society_month_stats(frame))
    history = pd.concat(parts, ignore_index=True)
    clean = month_frame(societies, *TARGET, rng, supply_class)
    return societies, history, clean


def adulterate(row, kind, level):
    r = row.copy()
    if kind == "water":  # dilution: solids scale down, volume rises
        r["fat_pct"] *= 1 - level
        r["clr"] *= 1 - level
        r["snf_pct"] = snf_from(r["clr"], r["fat_pct"])
        r["qty"] /= 1 - level
    elif kind == "water_balanced":  # water + solids restore CLR; only fat/SNF-by-formula move
        r["fat_pct"] *= 1 - level
        r["snf_pct"] = snf_from(r["clr"], r["fat_pct"])
        r["qty"] /= 1 - level
    else:
        raise ValueError(kind)
    return r


def analyze(frame, history, **kwargs):
    return pipeline.analyze_month(frame.drop(columns="_cls"), historical_month_stats=history, **kwargs)


def reportable(result, serials):
    report = result["report"]
    if not len(report):
        return set()
    return set(report["serial_no"].astype(int)) & serials


def clean_month_metrics(frame, history, **kwargs):
    result = analyze(frame, history, **kwargs)
    report = result["report"]
    recurring = result["report_bundle"]["recurring_signal_indicators"]
    return {
        "records": int(len(frame)),
        "flagged": int(len(report)),
        "false_alarm_rate": len(report) / len(frame),
        "societies_with_signal": int(report["dcs"].nunique()) if len(report) else 0,
        "societies_with_recurring": len({row["dcs"] for row in recurring}),
        "mode": result["mode"],
        "summary": result["report_bundle"]["sections"]["executive_summary"]["summary"],
    }


def inject(frame, kind, level, seed, per_society=3):
    df = frame.copy()
    idx = df.groupby("dcs").sample(per_society, random_state=seed).index
    for i in idx:
        df.loc[i] = adulterate(df.loc[i], kind, level)
    return df, idx


def detection_by_class(frame, history, kind, level, seed, per_society=3, **kwargs):
    df, idx = inject(frame, kind, level, seed, per_society)
    result = analyze(df, history, **kwargs)
    hit = reportable(result, set(df.loc[idx, "serial_no"].astype(int)))
    out = {}
    for cls in CLASSES:
        serials = set(df.loc[[i for i in idx if df.loc[i, "_cls"] == cls], "serial_no"].astype(int))
        out[cls] = (len(hit & serials), len(serials))
    return out


def coordinated_event(frame, history, level=0.20, fraction=0.4, seed=1):
    df = frame.copy()
    mask = (df["date"] == "15-03-2026") & (df["shift"] == "M")
    chosen = df[mask].sample(frac=fraction, random_state=seed).index
    for i in chosen:
        df.loc[i] = adulterate(df.loc[i], "water", level)
    result = analyze(df, history)
    serials = set(df.loc[chosen, "serial_no"].astype(int))
    return result, serials


def measure(seeds, levels=(0.05, 0.10, 0.15, 0.20), n_per_class=8, supply_class=False, **kwargs):
    clean_records = clean_flagged = clean_soc = clean_rec = soc_total = 0
    modes = set()
    det = {kind: {lvl: {c: [0, 0] for c in CLASSES} for lvl in levels} for kind in ("water", "water_balanced")}
    for seed in seeds:
        _, history, clean = build_scenario(seed, n_per_class, supply_class)
        m = clean_month_metrics(clean, history, **kwargs)
        clean_records += m["records"]
        clean_flagged += m["flagged"]
        clean_soc += m["societies_with_signal"]
        clean_rec += m["societies_with_recurring"]
        soc_total += n_per_class * len(CLASSES)
        modes.add(m["mode"])
        for kind in det:
            for lvl in levels:
                if kind == "water_balanced" and lvl not in (0.10, 0.15):
                    continue
                for cls, (h, n) in detection_by_class(clean, history, kind, lvl, seed, **kwargs).items():
                    det[kind][lvl][cls][0] += h
                    det[kind][lvl][cls][1] += n
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {
        "seeds": len(list(seeds)),
        "clean": {
            "records": clean_records,
            "flagged": clean_flagged,
            "false_alarm_rate_pct": round(100 * clean_flagged / clean_records, 3),
            "societies_with_signal_pct": pct(clean_soc, soc_total),
            "societies_with_recurring_pct": pct(clean_rec, soc_total),
            "modes": sorted(modes),
        },
        "detection_pct": {
            kind: {f"{int(lvl * 100)}%": {c: pct(*v) for c, v in by.items()} for lvl, by in levels_.items()
                   if any(v[1] for v in by.values())}
            for kind, levels_ in det.items()
        },
    }


def scaled_guardrails(config, scale):
    return {
        name: pipeline.Guardrails(**{k: v * scale for k, v in vars(g).items()})
        for name, g in config.guardrails.items()
    }


def sweep(seeds):
    """Trade-off curve: false-alarm rate vs detection for evidence threshold, CUSUM and guardrail scale."""
    import dataclasses

    base = pipeline.SCREENING_CONFIG
    settings = [("z=%.1f cusum=%s guard=1.00" % (z, c), dataclasses.replace(base, single_record_z=z, use_cusum=c))
                for z in (2.0, 3.0, 3.5, 4.0, 4.5) for c in (False, True)]
    settings += [("z=3.5 cusum=True guard=%.2f" % g, dataclasses.replace(base, guardrails=scaled_guardrails(base, g)))
                 for g in (0.5, 0.75)]
    rows = []
    for label, config in settings:
        r = measure(seeds, levels=(0.05, 0.10), config=config)
        rows.append({
            "setting": label,
            "false_alarm_pct": r["clean"]["false_alarm_rate_pct"],
            "societies_with_signal_pct": r["clean"]["societies_with_signal_pct"],
            "water5_pct": r["detection_pct"]["water"]["5%"],
            "water10_pct": r["detection_pct"]["water"]["10%"],
        })
    return rows


def measure_shared(seeds, levels=(0.05, 0.10), counts=(2, 3)):
    """Shared-pattern behaviour: cases on clean months, uniform union-wide shifts, route (vehicle) clusters.

    * clean: shared-pattern cases opened per clean month (should be about zero);
    * uniform_shift: records flagged when every society moves by the same percentage, with the
      common-mode subtraction on and off, and the systemic cases opened with it on;
    * route_cluster: share of trials in which 2 or 3 societies on one vehicle diluted in the same
      shift open a ROUTE case for that vehicle, and the share of those societies flagged individually.
    """
    import dataclasses

    off = dataclasses.replace(pipeline.SCREENING_CONFIG, common_mode=False)
    seeds = list(seeds)
    clean_cases, months = {}, 0
    uniform = {lvl: {"records": 0, "flagged_on": 0, "flagged_off": 0, "systemic_cases": 0} for lvl in (0.03, 0.08)}
    route = {(lvl, k): [0, 0, 0, 0] for lvl in levels for k in counts}  # trials, route hits, members, individually flagged
    for seed in seeds:
        _, history, clean = build_scenario(seed)
        months += 1
        for kind, n in analyze(clean, history)["shared_event_cases"]["pattern_type"].value_counts().items():
            clean_cases[kind] = clean_cases.get(kind, 0) + int(n)
        for lvl, row in uniform.items():
            shifted = clean.copy()
            shifted["clr"] = (shifted["clr"] * (1 - lvl)).round(1)
            shifted["fat_pct"] = (shifted["fat_pct"] * (1 - lvl)).round(2)
            shifted["snf_pct"] = (0.25 * shifted["clr"] + 0.22 * shifted["fat_pct"] + 0.72).round(2)
            on = analyze(shifted, history)
            row["records"] += len(shifted)
            row["flagged_on"] += len(on["report"])
            row["flagged_off"] += len(analyze(shifted, history, config=off)["report"])
            row["systemic_cases"] += int((on["shared_event_cases"]["pattern_type"] == "COMMON_MODE_SHIFT").sum())
        rng = np.random.default_rng(seed)
        dates = sorted(clean["date"].unique())
        for vehicle in sorted(clean["vehicle"].unique()):
            date, shift = dates[int(rng.integers(len(dates)))], ("M", "E")[int(rng.integers(2))]
            slot = clean[(clean["date"] == date) & (clean["shift"] == shift) & (clean["vehicle"] == vehicle)]
            for lvl in levels:
                for k in counts:
                    if len(slot) < k:
                        continue
                    df = clean.copy()
                    idx = slot.index[:k]
                    for i in idx:
                        df.loc[i] = adulterate(df.loc[i], "water", lvl)
                    result = analyze(df, history)
                    cases = result["shared_event_cases"]
                    hit = bool(((cases["case_scope"] == "ROUTE") & (cases["vehicle"] == vehicle)
                                & (cases["screening_date"] == date) & (cases["shift"] == shift)).any())
                    flagged = len(reportable(result, set(df.loc[idx, "serial_no"].astype(int))))
                    cell = route[(lvl, k)]
                    cell[0] += 1
                    cell[1] += int(hit)
                    cell[2] += k
                    cell[3] += flagged
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {
        "seeds": len(seeds),
        "clean": {"months": months, "cases_per_month": {k: round(v / months, 2) for k, v in clean_cases.items()}},
        "uniform_shift": {
            f"{int(lvl * 100)}%": {
                "flagged_with_common_mode": r["flagged_on"], "flagged_without": r["flagged_off"],
                "records": r["records"], "systemic_cases_with": r["systemic_cases"],
            } for lvl, r in uniform.items()
        },
        "route_cluster": {
            f"{k} societies, {int(lvl * 100)}% water": {
                "trials": v[0], "route_case_reported_pct": pct(v[1], v[0]), "individually_flagged_pct": pct(v[3], v[2]),
            } for (lvl, k), v in route.items()
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--supply-class", action="store_true")
    parser.add_argument("--sweep", action="store_true", help="print the false-alarm/detection trade-off curve")
    parser.add_argument("--shared", action="store_true", help="measure common-mode removal and route-cluster detection")
    args = parser.parse_args(argv)
    if args.shared:
        print(json.dumps(measure_shared(range(args.seeds)), indent=2))
    elif args.sweep:
        print(json.dumps(sweep(range(args.seeds)), indent=1))
    else:
        print(json.dumps(measure(range(args.seeds), supply_class=args.supply_class), indent=2))


if __name__ == "__main__":
    main()
