"""``farmer-screening-run``: validate a CSV/Excel export and produce ranked alert lists."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from farmer_screening.engine import EngineConfig, ScreeningEngine
from farmer_screening.loader import SchemaError, load_records
from farmer_screening.schema import DISCLAIMER


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="farmer-screening-run", description="Farmer-level screening. " + DISCLAIMER)
    p.add_argument("input", help="CSV or Excel file with one row per farmer per shift")
    p.add_argument("--out-dir", default="farmer-screening-output")
    p.add_argument(
        "--date", help="only write alerts for this date (YYYY-MM-DD); all earlier days are still used as history"
    )
    p.add_argument("--cap", type=int, default=5, help="maximum alerts per society per day")
    p.add_argument("--mv", choices=["none", "mahalanobis", "iforest"], default="none")
    args = p.parse_args(argv)

    try:
        loaded = load_records(args.input)
    except SchemaError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    loaded.rejected.to_csv(out / "rejected_rows.csv", index=False)
    (out / "validation_report.json").write_text(json.dumps(loaded.report, indent=2))
    if loaded.records.empty:
        print("error: no valid rows after validation; see rejected_rows.csv", file=sys.stderr)
        return 2
    engine = ScreeningEngine(EngineConfig(cap_per_day=args.cap, mv_backend=args.mv))
    result = engine.run(loaded.records)
    alerts = result.alerts
    notices = result.society_days[result.society_days["society_shift"]]
    if args.date:
        day = pd.Timestamp(args.date)
        alerts = alerts[alerts["date"] == day] if len(alerts) else alerts
        notices = notices[notices["date"] == day]
    alerts.to_csv(out / "alerts.csv", index=False)
    notices.to_csv(out / "society_notices.csv", index=False)
    print(json.dumps({**loaded.report, "alerts": int(len(alerts)), "society_notices": int(len(notices))}, indent=2))
    print(DISCLAIMER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
