"""Narrow, deterministic adapter around the pinned donor screening engine."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

import pipeline

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIXTURE_DIR = ROOT / "demo_data"
DONOR_COMMIT = "481ac10a7c95289385f59a623dfc6ecd9ef25540"
SCENARIO_VERSION = "milkline-v1"
ENGINE_VERSION = "milk-quality-screening@481ac10"
EXPECTED_SCHEMA_FINGERPRINT = "499411e3ec418998"
RULE_COLUMNS = tuple(f"R{number}_{name}" for number, name in (
    (1, "snf_drop"),
    (2, "snf_spike"),
    (3, "fat_drop"),
    (4, "ratio_break"),
    (5, "clr_spike"),
    (6, "dilution"),
    (7, "clr_drop"),
))
RULE_THRESHOLDS = {
    "R1": "z_snf < -2.0 and SNF < 8.0",
    "R2": "z_snf > 2.0 and SNF > 9.2",
    "R3": "z_fat < -2.5 and Fat < baseline - 2.0",
    "R4": "z_snf > 1.5 and z_fat < -0.5 and SNF > 9.0",
    "R5": "z_clr > 2.0 and CLR >= 29",
    "R6": "z_qty > 2.0 and (z_fat < -1.5 or z_snf < -1.5)",
    "R7": "z_clr < -2.0 and CLR < 25",
}
NOTICE = "Screening evidence supports human review; it is not laboratory confirmation or proof of safety."


class FixtureError(RuntimeError):
    """Raised when the committed demonstration fixture is invalid or incompatible."""


@dataclass(frozen=True)
class Fixture:
    manifest: dict[str, Any]
    records: tuple[dict[str, Any], ...]

    def report(self, report_id: str) -> dict[str, Any]:
        for report in self.manifest["reports"]:
            if report["report_id"] == report_id:
                return report
        raise KeyError(report_id)

    def frame(self, report_id: str) -> pd.DataFrame:
        report = self.report(report_id)
        rows = [
            record
            for record in self.records
            if record["facility"] == report["facility"]
            and record["file_year"] == report["year"]
            and record["file_month"] == report["month"]
        ]
        if len(rows) != report["row_count"] or digest(rows) != report["report_hash"]:
            raise FixtureError(f"Report partition {report_id} does not match its manifest.")
        return pd.DataFrame(rows)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def load_fixture(fixture_dir: Path = DEFAULT_FIXTURE_DIR) -> Fixture:
    try:
        manifest = json.loads((fixture_dir / "manifest.json").read_text(encoding="utf-8"))
        records = json.loads((fixture_dir / "normalized_records.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(records, list):
            raise FixtureError("The demo fixture files have the wrong JSON shape.")
        if manifest.get("donor_commit") != DONOR_COMMIT:
            raise FixtureError("The demo fixture donor commit does not match the application baseline.")
        if manifest.get("scenario_version") != SCENARIO_VERSION:
            raise FixtureError("The demo fixture scenario version is unsupported.")
        if manifest.get("engine_version") != ENGINE_VERSION:
            raise FixtureError("The demo fixture engine version is unsupported.")
        if manifest.get("methodology_version") != pipeline.METHODOLOGY_VERSION:
            raise FixtureError("The demo fixture methodology version is unsupported.")
        if (
            manifest.get("seed") != 20260719
            or manifest.get("synthetic") is not True
            or manifest.get("facility") != "FacilityAlpha"
        ):
            raise FixtureError("The demo fixture must use the pinned synthetic generator contract.")
        untrusted_text = manifest.get("untrusted_report_text")
        if not isinstance(untrusted_text, str) or not untrusted_text.strip() or len(untrusted_text) > 500:
            raise FixtureError("The demo fixture untrusted text field is invalid.")
        if manifest.get("record_count") != len(records) or len(records) != 1200:
            raise FixtureError("The demo fixture must contain exactly 1,200 normalized synthetic records.")
        if digest(records) != manifest.get("records_digest"):
            raise FixtureError("The demo fixture record digest does not match its manifest.")
        fixture = Fixture(manifest=manifest, records=tuple(records))
        reports = manifest.get("reports")
        if not isinstance(reports, list):
            raise FixtureError("The demo fixture report index is missing.")
        required_report_fields = {
            "report_id",
            "facility",
            "period",
            "label",
            "year",
            "month",
            "row_count",
            "report_hash",
            "schema_fingerprint",
            "source_name",
        }
        if any(not isinstance(report, dict) or not required_report_fields.issubset(report) for report in reports):
            raise FixtureError("A demo fixture report entry is incomplete.")
        periods = [report["period"] for report in reports]
        report_ids = [report["report_id"] for report in reports]
        if periods != sorted(periods) or len(periods) != 4 or len(set(report_ids)) != 4:
            raise FixtureError("The demo fixture must define four unique chronological reporting periods.")
        if [report["month"] for report in reports] != [1, 2, 3, 4]:
            raise FixtureError("The demo fixture report months are invalid.")
        partitions = {(report["facility"], report["year"], report["month"]) for report in reports}
        if (
            len(partitions) != len(reports)
            or sum(report["row_count"] for report in reports) != len(records)
            or any((record["facility"], record["file_year"], record["file_month"]) not in partitions for record in records)
        ):
            raise FixtureError("The demo fixture report partitions do not cover every record exactly once.")
        for report in reports:
            if (
                report["facility"] != manifest.get("facility")
                or report["period"] != f"{report['year']:04d}-{report['month']:02d}"
                or report["report_id"] != f"facility-alpha-{report['period']}"
                or not isinstance(report["schema_fingerprint"], str)
                or report["schema_fingerprint"] != EXPECTED_SCHEMA_FINGERPRINT
            ):
                raise FixtureError("A demo fixture report identity is invalid.")
            fixture.frame(report["report_id"])
        return fixture
    except FixtureError:
        raise
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise FixtureError("The demo fixture is malformed or incomplete.") from error


def list_reports(fixture: Fixture) -> list[dict[str, Any]]:
    return [
        {
            "report_id": report["report_id"],
            "period": report["period"],
            "label": report["label"],
            "row_count": report["row_count"],
            "report_hash": report["report_hash"],
            "synthetic": True,
        }
        for report in fixture.manifest["reports"]
    ]


def analyze_report(fixture: Fixture, report_id: str) -> dict[str, Any]:
    target = fixture.report(report_id)
    historical_stats: list[pd.DataFrame] = []
    result: dict[str, Any] | None = None
    for report in fixture.manifest["reports"]:
        frame = fixture.frame(report["report_id"])
        history = pd.concat(historical_stats, ignore_index=True) if historical_stats else pd.DataFrame()
        current = pipeline.analyze_month(frame, historical_month_stats=history, source_name=report["source_name"])
        historical_stats.append(current["month_stats"])
        if report["report_id"] == report_id:
            result = current
            break
        if report["month"] >= target["month"]:
            break
    if result is None:
        raise KeyError(report_id)
    cases = [_case_from_row(target, row) for _, row in result["report"].iterrows()]
    cases.sort(key=lambda item: (_priority_rank(item["priority"]), item["case_id"]))
    run_identity = {
        "report_hash": target["report_hash"],
        "engine_version": ENGINE_VERSION,
        "methodology_version": pipeline.METHODOLOGY_VERSION,
    }
    return {
        "report": target,
        "run_id": f"run_{digest(run_identity)[:20]}",
        "run_hash": digest({**run_identity, "cases": cases}),
        "engine_version": ENGINE_VERSION,
        "methodology_version": pipeline.METHODOLOGY_VERSION,
        "rows_reviewed": int(len(result["month_df"])),
        "comparison_periods": [report["period"] for report in fixture.manifest["reports"] if report["month"] < target["month"]],
        "cases": cases,
        "notice": NOTICE,
    }


def _priority_rank(priority: str) -> int:
    return {"RESAMPLE": 0, "REVIEW": 1, "MONITOR": 2}.get(priority, 3)


def _number(value: Any) -> float | int | None:
    if pd.isna(value):
        return None
    number = float(value)
    return int(number) if number.is_integer() else round(number, 6)


def _case_from_row(report: dict[str, Any], row: pd.Series) -> dict[str, Any]:
    rule_ids = [name.split("_", 1)[0] for name in RULE_COLUMNS if int(row.get(name, 0) or 0) == 1]
    identity = {
        "report_hash": report["report_hash"],
        "serial_no": _number(row.get("serial_no")),
        "dcs": _number(row["dcs"]),
        "date": row["date"],
        "shift": row["shift"],
        "category": row["diagnosis"],
    }
    evidence = {
        "measurements": {
            "qty_l": _number(row["qty"]),
            "fat_pct": _number(row["fat_pct"]),
            "snf_pct": _number(row["snf_pct"]),
            "clr": _number(row["clr"]),
        },
        "baseline": {
            "qty_l": _number(row["b_qty"]),
            "fat_pct": _number(row["b_fat"]),
            "snf_pct": _number(row["b_snf"]),
            "clr": _number(row["b_clr"]),
        },
        "z_scores": {
            "qty": _number(row["z_qty"]),
            "fat": _number(row["z_fat"]),
            "snf": _number(row["z_snf"]),
            "clr": _number(row["z_clr"]),
        },
        "rule_ids": rule_ids,
        "low_volume": bool(float(row["qty"]) < 10),
        "screening_date": row["date"],
        "shift": row["shift"],
        "source": report["source_name"],
        "missing_evidence": [
            "independent controlled resample",
            "instrument calibration check",
            "confirmatory laboratory result",
        ],
        "limitation": NOTICE,
    }
    case_id = f"case_{digest(identity)[:20]}"
    evidence_digest = digest(evidence)
    return {
        "case_id": case_id,
        "case_version": 1,
        "evidence_version": f"ev_{evidence_digest[:20]}",
        "evidence_digest": evidence_digest,
        "society_id": f"DCS-{int(float(row['dcs']))}",
        "society_name": str(row["society_name"]),
        "period": report["period"],
        "category": str(row["diagnosis"]),
        "priority": str(row["confidence"]),
        "reason": str(row["explanation"]),
        "evidence": evidence,
    }
