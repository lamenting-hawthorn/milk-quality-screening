"""``milk-quality-report --bundle B.json --type monthly|case|farmer|manager --lang en|hi|gu --provider ...``"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

from reports import lang as L
from reports.facts import build_fact_table
from reports.plan import REPORT_TYPES, ReportInputError
from reports.providers import PROVIDER_NAMES, make_provider
from reports.render import PdfFontError
from reports.writer import ReportError, generate_report

DEFAULT_FORMATS = {"monthly": "md,pdf", "case": "md,pdf", "farmer": "md,txt", "manager": "md,txt"}


def _read_rows(path: str) -> list[dict]:
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("rows") or data.get("results") or []
    with p.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _read_cases_db(path: str) -> list[dict]:
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute("SELECT * FROM review_cases")]
        except sqlite3.OperationalError:
            return []


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="milk-quality-report",
        description="Write a grounded report (Markdown/PDF) from a screening bundle. Numbers always come from code.")
    ap.add_argument("--bundle", help="report bundle JSON (latest_analysis_bundle.json) from milk-quality-screen/-demo")
    ap.add_argument("--type", choices=REPORT_TYPES, required=True, dest="report_type")
    ap.add_argument("--lang", choices=L.LANGUAGES, default="en")
    ap.add_argument("--provider", choices=PROVIDER_NAMES, default="template")
    ap.add_argument("--model", help="model name (anthropic: default $MQ_REPORT_ANTHROPIC_MODEL; openai-compatible: required)")
    ap.add_argument("--base-url", help="openai-compatible endpoint (default $MQ_REPORT_OPENAI_BASE_URL or local Ollama)")
    ap.add_argument("--no-values", action="store_true", help="send only fact IDs/descriptions to the model, not values")
    ap.add_argument("--cases", help="review cases JSON/CSV (rows of the review_cases table)")
    ap.add_argument("--db", help="screening.db to read review_cases (status, disposition) from")
    ap.add_argument("--alerts", help="farmer_screening alerts.csv/json (needed for --type farmer)")
    ap.add_argument("--lab-results", help="laboratory results JSON/CSV (sample_id,test,value,unit,outcome,reported_at,...)")
    ap.add_argument("--drift", help="experiments.drift drift_results.csv/json")
    ap.add_argument("--subject", help="case ID (or alert key) for --type case/farmer; default the highest-priority one")
    ap.add_argument("--farmer-id", help="select the alert for this farmer (with --type farmer)")
    ap.add_argument("--contact", help="contact text for farmer notices (default: a placeholder)")
    ap.add_argument("--farmer-name", help="salutation name for farmer notices (default: a generic word)")
    ap.add_argument("--output-dir", default="out/reports", help="where to write files (default: out/reports, which Git ignores)")
    ap.add_argument("--output", help="output file stem (default: <type>_<lang>[_<subject>])")
    ap.add_argument("--format", help="comma list of md,pdf,txt (default md,pdf for monthly/case; md,txt for farmer/manager; txt is the send-ready message only)")
    ap.add_argument("--stdout", action="store_true", help="print the Markdown instead of writing files")
    ap.add_argument("--font", help="TrueType font for Hindi/Gujarati PDF output")
    ap.add_argument("--generated-on", help="date string shown in the header (omitted by default for reproducibility)")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8")) if args.bundle else None
        cases = _read_rows(args.cases) if args.cases else (_read_cases_db(args.db) if args.db else None)
        alerts = _read_rows(args.alerts) if args.alerts else None
        if args.farmer_id and alerts is not None:
            alerts = [a for a in alerts if str(a.get("farmer_id")) == args.farmer_id]
            if not alerts:
                raise ReportInputError(f"no alert for farmer {args.farmer_id}")
        labs = _read_rows(args.lab_results) if args.lab_results else None
        drift = _read_rows(args.drift) if args.drift else None
        if drift is not None:
            for r in drift:
                r["flagged"] = str(r.get("flagged")).strip().lower() in ("true", "1", "yes")
        if bundle is None and cases is None and alerts is None:
            raise ReportInputError("give --bundle (or --cases/--db, or --alerts for farmer notices)")
        table = build_fact_table(bundle, review_cases=cases, farmer_alerts=alerts, lab_results=labs, drift=drift)
        slots = {k: v for k, v in (("contact", args.contact), ("farmer_name", args.farmer_name)) if v}
        provider = make_provider(args.provider, model=args.model, base_url=args.base_url)
        report = generate_report(args.report_type, table, provider=provider, lang=args.lang, subject=args.subject,
                                 slots=slots, include_values=not args.no_values, generated_on=args.generated_on)
    except (ReportInputError, ReportError, FileNotFoundError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    prov = report.provenance
    if prov["mode"] == "template_fallback":
        print(f"note: model output was not accepted ({prov['fallback_reason']}); wrote the deterministic template",
              file=sys.stderr)
    if report.review_status != "source":
        print(f"note: {args.lang} text is machine-generated and needs native-speaker review before use", file=sys.stderr)
    if args.stdout:
        sys.stdout.write(report.to_markdown())
        return 0
    formats = [f.strip() for f in (args.format or DEFAULT_FORMATS[args.report_type]).split(",") if f.strip()]
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = args.output or "_".join(x for x in (args.report_type, args.lang, report_subject(table, args)) if x)
    written, status = {}, 0
    if "md" in formats:
        written["markdown"] = str(_write(out_dir / f"{stem}.md", report.to_markdown()))
    if "txt" in formats and report.message:
        written["message"] = str(_write(out_dir / f"{stem}.txt", report.message + "\n"))
    if "pdf" in formats:
        try:
            written["pdf"] = str(report.to_pdf(out_dir / f"{stem}.pdf", font_path=args.font))
        except (PdfFontError, RuntimeError) as exc:
            print(f"error: PDF not written: {exc}", file=sys.stderr)
            status = 3
    print(json.dumps({"files": written, "provider": prov["provider"], "mode": prov["mode"], "attempts": prov["attempts"],
                      "facts_used": len(report.facts_used), "review_status": report.review_status}, indent=2))
    return status


def report_subject(table, args) -> str:
    if args.report_type in ("case", "farmer") and args.subject:
        return "".join(c if c.isalnum() else "-" for c in args.subject)[:24]
    return ""


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    sys.exit(main())
