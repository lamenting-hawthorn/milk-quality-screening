"""Milk quality screening analysis library.

Parses one monthly workbook, computes compact monthly society stats, derives
historical baselines from prior monthly stats, detects anomalies for societies
with enough history, and builds one canonical analysis bundle used by both the
human PDF report and Supabase persistence.
"""
import argparse
import dataclasses
import datetime as _dt
import hashlib
import json
import math
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "data" / "input"
DB = ROOT / "data" / "screening.db"
SUMMER = {4, 5, 6, 7, 8, 9}
MIN_TOTAL_PRIOR_MONTHS = 3
MIN_SAME_SEASON_PRIOR_MONTHS = 2

MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

COLMAP_A = {
    "S.NO.": "serial_no",
    "VCH.": "vehicle",
    "DATE": "date",
    "SHIFT.": "shift",
    "DCS": "dcs",
    "SOCIETY NAME": "society_name",
    "QTY": "qty",
    "Fat %": "fat_pct",
    "Snf %": "snf_pct",
    "CLR": "clr",
    "Kg, Fat": "kg_fat",
    "Kg. Snf": "kg_snf",
    "Rate": "rate",
    "Amount": "amount",
    "Milk Class": "milk_class",
    "Solids Provenance": "solids_provenance",
}

COLMAP_B = {
    "Sl No": "serial_no",
    "Veh No.": "vehicle",
    "Date": "date",
    "Shift": "shift",
    "DCS No.": "dcs",
    "Society Name": "society_name",
    "Qty": "qty",
    "Fat %": "fat_pct",
    "Snf %": "snf_pct",
    "Clr": "clr",
    "Kg. Fat": "kg_fat",
    "Kg. Snf": "kg_snf",
    "Rate": "rate",
    "Amount": "amount",
    "Milk Class": "milk_class",
    "Solids Provenance": "solids_provenance",
}

KEEP = [
    "serial_no",
    "vehicle",
    "date",
    "shift",
    "dcs",
    "society_name",
    "qty",
    "fat_pct",
    "snf_pct",
    "clr",
    "kg_fat",
    "kg_snf",
    "rate",
    "amount",
    "milk_class",
    "solids_provenance",
]

METRICS = ["fat_pct", "snf_pct", "clr", "qty"]
METHODOLOGY_VERSION = "screening-v3-composite"
SCREENING_DISCLAIMER = (
    "This system prioritizes records for review and confirmatory testing. "
    "It does not identify an adulterant, establish intent, or prove fraud."
)


# ---------------------------------------------------------------------------
# Screening configuration (single place for every tunable threshold)
# ---------------------------------------------------------------------------
MILK_CLASSES = ("cow", "mixed", "buffalo")


@dataclass(frozen=True)
class Guardrails:
    """Minimum absolute change from the society's own baseline mean.

    Units are percentage points for fat and SNF and CLR units for CLR. A rule
    needs both its z-score condition and the matching guardrail, so a
    low-variance society cannot be flagged for a practically trivial change.
    """

    snf_drop: float
    snf_rise: float
    fat_drop: float
    clr_drop: float
    clr_rise: float


@dataclass(frozen=True)
class ScreeningConfig:
    """Explainable, configurable thresholds. Override with dataclasses.replace()."""

    # Per-class default guardrails (relative to each society's baseline mean).
    guardrails: dict = field(default_factory=lambda: {
        "cow": Guardrails(snf_drop=0.5, snf_rise=0.7, fat_drop=0.5, clr_drop=2.0, clr_rise=1.5),
        "mixed": Guardrails(snf_drop=0.6, snf_rise=0.8, fat_drop=0.7, clr_drop=2.2, clr_rise=1.7),
        "buffalo": Guardrails(snf_drop=0.7, snf_rise=0.9, fat_drop=0.9, clr_drop=2.4, clr_rise=1.9),
    })
    # Milk-class inference from baseline means, used only when no class is supplied.
    # Each metric votes; disagreement resolves to "mixed".
    fat_class_bounds: tuple = (4.8, 6.0)  # < first: cow, < second: mixed, else buffalo
    clr_class_bounds: tuple = (28.2, 29.4)
    # False-alarm control: a rule fires only with sustained or large evidence.
    single_record_z: float = 3.5  # one record this extreme is enough on its own
    use_cusum: bool = True
    cusum_k: float = 0.5  # reference value (slack) in z units
    cusum_h: float = 5.0  # decision interval in z units
    cusum_z_cap: float = 6.0  # one outlier cannot dominate the statistic
    # Recurring indicator: signals must exceed what chance predicts.
    expected_false_alarm_rate: float = 0.002  # per-record null rate; measured clean rate is ~0.00013 (see docs); the margin is a safety margin, not a multiple-comparison correction
    recurring_alpha: float = 0.01
    recurring_min_signals: int = 2
    # Measurement provenance. SNF, fat and CLR are two independent measurements, not three: SNF is
    # usually computed from CLR and fat (or CLR is back-calculated from an analyser's SNF). The
    # workbook may say which via a `solids_provenance` column; otherwise this default is assumed.
    # snf_derived | clr_derived | independent
    solids_provenance_default: str = "snf_derived"
    # Test the derived measurement as a second *representation* of the same evidence (it can trigger
    # the composite rule when it crosses its own guardrail) without counting it as corroboration.
    consult_derived_measure: bool = True
    # Independent corroboration for RESAMPLE: fat (the other independent measurement) moving with density.
    corroboration_fat_z: float = -1.5
    corroboration_fat_guardrail_fraction: float = 0.5  # of the class fat_drop guardrail
    # R6 (volume up, composition down): relative volume rise and fat-kg conservation.
    r6_qty_rise_fraction: float = 0.10  # litres must be at least this much above the baseline mean
    r6_fat_kg_tolerance: float = 0.15  # fat-kg may rise at most this fraction (litres rose, fat did not follow)
    r6_guardrail_fraction: float = 1.0  # share of the class guardrail the composition decline must reach
    # Common-mode shift: median relative residual of ALL active societies on a facility shift,
    # removed before the rules run (weather, feed, analyser or rate-chart shifts move everyone).
    common_mode: bool = True
    common_mode_min_societies: int = 6  # below this the median is too noisy to subtract
    common_mode_report_z: float = 1.5  # median |z| at which a systemic (facility) case is opened
    # Shared patterns (reported, never used to suppress a society record).
    shared_event_fraction: float = 0.30  # share of active societies individually flagged in one direction
    route_share: float = 0.5  # share of a vehicle's active societies that must move together
    route_min_societies: int = 2
    route_member_z: float = 1.5  # a society counts as "moved" on a route at this |z| (after common-mode removal)
    route_stouffer_z: float = 4.0  # combined route statistic (sum z / sqrt(n)) needed to open a route case


SCREENING_CONFIG = ScreeningConfig()


def infer_milk_class(fat_mean, clr_mean, config=SCREENING_CONFIG):
    """Infer cow/mixed/buffalo from baseline fat and CLR means (fat and CLR each vote)."""

    def vote(value, bounds):
        return 0 if value < bounds[0] else 1 if value < bounds[1] else 2

    fat_vote = vote(fat_mean, config.fat_class_bounds)
    clr_vote = vote(clr_mean, config.clr_class_bounds)
    return MILK_CLASSES[fat_vote] if fat_vote == clr_vote else "mixed"


def normalize_milk_class(value):
    """Return cow/mixed/buffalo for a supplied label, or None when blank/unrecognized."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip().lower()
    return text if text in MILK_CLASSES else None


SOLIDS_PROVENANCES = ("snf_derived", "clr_derived", "independent")
_PROVENANCE_ALIASES = {
    "snf_derived": "snf_derived", "snf derived": "snf_derived", "derived_snf": "snf_derived",
    "formula": "snf_derived", "formula_snf": "snf_derived",
    "clr_derived": "clr_derived", "clr derived": "clr_derived", "derived_clr": "clr_derived",
    "independent": "independent", "measured": "independent", "both_measured": "independent",
}


def normalize_solids_provenance(value):
    """Return snf_derived/clr_derived/independent for a supplied label, or None when blank/unrecognized."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return _PROVENANCE_ALIASES.get(str(value).strip().lower())


class InputValidationError(ValueError):
    """Raised when a workbook does not meet the public input contract."""
FLAG_COLUMNS = [
    "facility",
    "serial_no",
    "dcs",
    "society_name",
    "date",
    "shift",
    "vehicle",
    "qty",
    "fat_pct",
    "snf_pct",
    "clr",
    "z_fat",
    "z_snf",
    "z_clr",
    "z_qty",
    "R1_snf_drop",
    "R2_snf_spike",
    "R3_fat_drop",
    "R4_ratio_break",
    "R5_clr_spike",
    "R6_dilution",
    "R7_clr_drop",
    "R8_repeated_spike",
    "RL_low_solids_density",
    "RH_high_solids_density",
    "independent_corroboration",
    "solids_provenance",
    "solids_provenance_source",
    "low_seasonal_data",
    "file_month",
    "file_year",
    "b_fat",
    "b_snf",
    "b_clr",
    "b_qty",
    "season",
    "direction",
    "num_dir",
    "total_active",
    "pct_flagged",
    "seasonal_likely",
    "diagnosis",
    "confidence",
    "case",
    "explanation",
    "confidence_base",
    "confidence_note",
    "milk_class",
    "milk_class_source",
    "evidence_basis",
    "common_mode_slot",
    "cm_fat_pct",
    "cm_snf_pct",
    "cm_clr_pct",
    "cm_qty_pct",
]
REVIEW_CASE_COLUMNS = [
    "case_id",
    "facility",
    "dcs",
    "society_name",
    "file_year",
    "file_month",
    "screening_date",
    "shift",
    "screening_category",
    "priority",
    "status",
    "recommended_next_step",
    "disposition",
    "confirmation_reference",
    "case_scope",
    "vehicle",
    "societies_affected",
    "pct_flagged",
]


def season_for_month(month):
    return "summer" if int(month) in SUMMER else "winter"


def parse_filename(fn):
    base = Path(fn).name
    facility = base.split()[0]
    match = re.search(r"month of\s+([A-Za-z]+)\s+(\d{4})", base, re.I)
    if not match:
        return None
    month = MONTH_MAP.get(match.group(1).lower())
    return None if month is None else (facility, month, int(match.group(2)))


def _schema_fingerprint(columns):
    """Return a stable, non-sensitive identifier for a workbook header layout."""
    normalized = [str(column).strip() for column in columns]
    return hashlib.sha256("\n".join(normalized).encode("utf-8")).hexdigest()[:16]


def _select_column_mapping(columns):
    available = {str(column).strip() for column in columns}
    for name, mapping in (("layout_a", COLMAP_A), ("layout_b", COLMAP_B)):
        required_source_columns = {source for source, target in mapping.items() if target in {"serial_no", "date", "shift", "dcs", "society_name", "qty", "fat_pct", "snf_pct", "clr"}}
        if required_source_columns.issubset(available):
            return name, mapping
    return None, None


def inspect_collection_frame(df, facility, month, year, preview_rows=20):
    """Validate a supported workbook and return accepted rows plus diagnostics.

    No data row is silently discarded: callers receive row-level rejection reasons
    and can save the result before deciding whether to correct the source workbook.
    """
    layout, cmap = _select_column_mapping(df.columns)
    fingerprint = _schema_fingerprint(df.columns)
    if cmap is None:
        raise InputValidationError(
            f"Unsupported workbook schema (fingerprint {fingerprint}). "
            "Use one of the documented layouts or add a versioned adapter."
        )
    normalized = df.copy()
    normalized.columns = [str(column).strip() for column in normalized.columns]
    normalized = normalized.rename(columns=cmap)
    columns = [column for column in KEEP if column in normalized.columns]
    normalized = normalized[columns].copy()
    required = {"serial_no", "date", "shift", "dcs", "society_name", "qty", "fat_pct", "snf_pct", "clr"}
    missing = required - set(normalized.columns)
    if missing:
        raise InputValidationError(f"Missing required columns after normalization: {sorted(missing)}")

    source_row = pd.Series(range(2, len(normalized) + 2), index=normalized.index, dtype="int64")
    record_evidence_columns = [column for column in KEEP if column != "serial_no" and column in normalized.columns]
    has_record_evidence = normalized[record_evidence_columns].apply(
        lambda column: column.notna() & column.astype(str).str.strip().ne("")
    ).any(axis=1)
    society_label = normalized["society_name"].fillna("").astype(str).str.strip().str.upper()
    is_summary_row = normalized["serial_no"].isna() & society_label.isin({"TOTAL", "GRAND TOTAL", "SUBTOTAL"})
    data_rows = normalized[(normalized["serial_no"].notna() | has_record_evidence) & ~is_summary_row].copy()
    source_row = source_row.loc[data_rows.index]
    numeric_columns = ["qty", "fat_pct", "snf_pct", "clr", "kg_fat", "kg_snf", "rate", "amount", "dcs"]
    for column in numeric_columns:
        if column in data_rows.columns:
            data_rows[column] = pd.to_numeric(data_rows[column], errors="coerce")

    reasons = pd.Series("", index=data_rows.index, dtype="object")
    missing_serial = data_rows["serial_no"].isna() | data_rows["serial_no"].astype(str).str.strip().eq("")
    reasons.loc[missing_serial] = "missing_serial_no"
    date_text = data_rows["date"].astype(str).str.strip()
    iso_dates = date_text.str.match(r"^\d{4}-\d{1,2}-\d{1,2}(?:\s|$)")
    parsed_dates = pd.Series(pd.NaT, index=data_rows.index, dtype="datetime64[ns]")
    parsed_dates.loc[iso_dates] = pd.to_datetime(data_rows.loc[iso_dates, "date"], errors="coerce")
    parsed_dates.loc[~iso_dates] = pd.to_datetime(
        data_rows.loc[~iso_dates, "date"], format="mixed", dayfirst=True, errors="coerce"
    )
    invalid_date = parsed_dates.isna()
    reasons.loc[invalid_date] = reasons.loc[invalid_date].map(
        lambda current: f"{current}; missing_or_invalid_date".strip("; ")
    )
    for column in ["dcs", "fat_pct", "snf_pct", "clr", "qty"]:
        invalid = data_rows[column].isna() | ~np.isfinite(data_rows[column])
        reasons.loc[invalid] = reasons.loc[invalid].map(
            lambda current, column=column: f"{current}; missing_or_invalid_{column}".strip("; ")
        )
    shift_labels = data_rows["shift"].fillna("").astype(str).str.strip().str.upper()
    canonical_shifts = shift_labels.map({"M": "M", "MORNING": "M", "E": "E", "EVENING": "E"})
    invalid_shift = canonical_shifts.isna()
    reasons.loc[invalid_shift] = reasons.loc[invalid_shift].map(
        lambda current: f"{current}; missing_or_invalid_shift".strip("; ")
    )
    invalid_society = data_rows["society_name"].isna() | data_rows["society_name"].astype(str).str.strip().eq("")
    reasons.loc[invalid_society] = reasons.loc[invalid_society].map(
        lambda current: f"{current}; missing_society_name".strip("; ")
    )

    if "milk_class" in data_rows.columns:
        supplied = data_rows["milk_class"].notna() & data_rows["milk_class"].astype(str).str.strip().ne("")
        invalid_class = supplied & data_rows["milk_class"].map(normalize_milk_class).isna()
        reasons.loc[invalid_class] = reasons.loc[invalid_class].map(
            lambda current: f"{current}; invalid_milk_class".strip("; ")
        )

    if "solids_provenance" in data_rows.columns:
        supplied = data_rows["solids_provenance"].notna() & data_rows["solids_provenance"].astype(str).str.strip().ne("")
        invalid_prov = supplied & data_rows["solids_provenance"].map(normalize_solids_provenance).isna()
        reasons.loc[invalid_prov] = reasons.loc[invalid_prov].map(
            lambda current: f"{current}; invalid_solids_provenance".strip("; ")
        )

    rejected = data_rows[reasons.ne("")].copy()
    rejected.insert(0, "source_row", source_row.loc[rejected.index])
    rejected["rejection_reason"] = reasons.loc[rejected.index]
    accepted = data_rows[reasons.eq("")].copy()
    accepted["date"] = parsed_dates.loc[accepted.index].dt.strftime("%d-%m-%Y")
    accepted["society_name"] = accepted["society_name"].astype(str).str.strip()
    accepted["shift"] = canonical_shifts.loc[accepted.index]
    accepted["vehicle"] = accepted["vehicle"].astype(str).str.strip()
    if "milk_class" in accepted.columns:
        accepted["milk_class"] = accepted["milk_class"].map(normalize_milk_class)
    if "solids_provenance" in accepted.columns:
        accepted["solids_provenance"] = accepted["solids_provenance"].map(normalize_solids_provenance)
    accepted["facility"] = facility
    accepted["file_month"] = int(month)
    accepted["file_year"] = int(year)
    accepted["season"] = season_for_month(month)
    diagnostics = {
        "contract_version": "collection-workbook-v1",
        "schema_layout": layout,
        "schema_fingerprint": fingerprint,
        "rows_seen": int(len(df)),
        "data_rows_seen": int(len(data_rows)),
        "accepted_rows": int(len(accepted)),
        "rejected_rows": int(len(rejected)),
        "rejection_counts": rejected["rejection_reason"].value_counts().to_dict() if len(rejected) else {},
        "accepted_preview": accepted.head(preview_rows).to_dict("records"),
        "rejected_preview": rejected.head(preview_rows).to_dict("records"),
    }
    return accepted, rejected, diagnostics


def normalize_collection_frame(df, facility, month, year):
    accepted, rejected, diagnostics = inspect_collection_frame(df, facility, month, year)
    if len(rejected):
        raise InputValidationError(
            f"Workbook contains {len(rejected)} rejected data row(s); correct the source and run "
            f"milk-quality-validate for details (schema {diagnostics['schema_fingerprint']})."
        )
    if not len(accepted):
        raise InputValidationError("Workbook has no usable data rows after validation.")
    return accepted


def inspect_workbook(path, preview_rows=20):
    """Read one workbook and return a JSON-safe validation report without persistence."""
    parsed = parse_filename(path)
    if parsed is None:
        raise InputValidationError("Filename must include 'month of <Month> <Year>'.")
    facility, month, year = parsed
    engine = "openpyxl" if Path(path).suffix.lower() == ".xlsx" else "xlrd"
    frame = pd.read_excel(path, engine=engine)
    _, _, diagnostics = inspect_collection_frame(frame, facility, month, year, preview_rows=preview_rows)
    return _jsonable({
        "source_file": Path(path).name,
        "facility": facility,
        "file_year": year,
        "file_month": month,
        **diagnostics,
    })


def load_file(path):
    parsed = parse_filename(path)
    if parsed is None:
        return None
    facility, month, year = parsed
    engine = "openpyxl" if Path(path).suffix.lower() == ".xlsx" else "xlrd"
    frame = pd.read_excel(path, engine=engine)
    return normalize_collection_frame(frame, facility, month, year)


def load_all(source_dir=SRC):
    frames = []
    paths = [*Path(source_dir).rglob("*.xls"), *Path(source_dir).rglob("*.xlsx")]
    for path in sorted(paths):
        frame = load_file(path)
        if frame is not None and len(frame):
            frames.append(frame)
    if not frames:
        raise FileNotFoundError(f"No readable .xls or .xlsx files found in {source_dir}")
    return pd.concat(frames, ignore_index=True)


def _safe_std(values):
    if len(values) <= 1:
        return 0.0
    std = values.std()
    return 0.0 if pd.isna(std) else float(std)


def _metric_summary(values):
    values = values.dropna()
    if not len(values):
        return {name: None for name in ["mean", "std", "median", "q1", "q3", "p90", "p10", "min", "max"]}
    return {
        "mean": float(values.mean()),
        "std": _safe_std(values),
        "median": float(values.median()),
        "q1": float(values.quantile(0.25)),
        "q3": float(values.quantile(0.75)),
        "p90": float(values.quantile(0.90)),
        "p10": float(values.quantile(0.10)),
        "min": float(values.min()),
        "max": float(values.max()),
    }


def compute_society_month_stats(df, source_name="", parser_warning_count=0):
    rows = []
    processed_at = pd.Timestamp.now(tz="UTC").isoformat()
    for (facility, dcs, file_year, file_month), group in df.groupby(["facility", "dcs", "file_year", "file_month"]):
        row = {
            "facility": facility,
            "dcs": dcs,
            "society_name": group["society_name"].mode().iloc[0],
            "file_year": int(file_year),
            "file_month": int(file_month),
            "season": group["season"].iloc[0],
            "record_count": int(len(group)),
            "morning_count": int((group["shift"] == "M").sum()),
            "evening_count": int((group["shift"] == "E").sum()),
            "low_qty_count": int((group["qty"] < 10).sum()),
            "filename": Path(source_name).name if source_name else "",
            "processed_at": processed_at,
            "parser_warning_count": int(parser_warning_count),
        }
        snf_p90 = group["snf_pct"].quantile(0.90) if len(group) else None
        row["high_snf_spike_count"] = int((group["snf_pct"] > snf_p90).sum()) if snf_p90 is not None else 0
        for metric in METRICS:
            summary = _metric_summary(group[metric])
            for suffix, value in summary.items():
                row[f"{metric}_{suffix}"] = value
        rows.append(row)
    return pd.DataFrame(rows)


def _pooled_std(means, stds, counts):
    total = int(counts.sum())
    if total <= 1:
        return 0.0
    weighted_mean = float(np.average(means, weights=counts))
    numerator = 0.0
    for mean, std, count in zip(means, stds, counts):
        variance = 0.0 if pd.isna(std) else float(std) ** 2
        numerator += max(int(count) - 1, 0) * variance
        numerator += int(count) * (float(mean) - weighted_mean) ** 2
    return float(np.sqrt(numerator / max(total - 1, 1)))


def _baseline_from_month_groups(facility, dcs, season, group, total_prior_months, same_season_prior_months):
    total_records = int(group["record_count"].sum())
    row = {
        "facility": facility,
        "dcs": dcs,
        "society_name": group["society_name"].mode().iloc[0],
        "season": season,
        "record_count": total_records,
        "prior_month_count": int(total_prior_months),
        "same_season_prior_month_count": int(same_season_prior_months),
        "eligible": int(total_prior_months >= MIN_TOTAL_PRIOR_MONTHS and (season == "all" or same_season_prior_months >= MIN_SAME_SEASON_PRIOR_MONTHS)),
    }
    counts = group["record_count"].astype(float)
    for metric in METRICS:
        means = group[f"{metric}_mean"].astype(float)
        stds = group[f"{metric}_std"].fillna(0).astype(float)
        row[f"{metric}_mean"] = float(np.average(means, weights=counts)) if len(group) else None
        row[f"{metric}_std"] = _pooled_std(means, stds, counts)
        row[f"{metric}_median"] = float(group[f"{metric}_median"].median())
        row[f"{metric}_q1"] = float(group[f"{metric}_q1"].median())
        row[f"{metric}_q3"] = float(group[f"{metric}_q3"].median())
        row[f"{metric}_p90"] = float(group[f"{metric}_p90"].mean())
        row[f"{metric}_p10"] = float(group[f"{metric}_p10"].mean())
        if metric == "snf_pct" and row["snf_pct_std"] and row["snf_pct_std"] > 0.5:
            trimmed = group[
                (group["snf_pct_mean"] >= group["snf_pct_q1"]) &
                (group["snf_pct_mean"] <= group["snf_pct_q3"])
            ]
            if len(trimmed) >= 2:
                trim_counts = trimmed["record_count"].astype(float)
                row["snf_pct_mean"] = float(np.average(trimmed["snf_pct_mean"].astype(float), weights=trim_counts))
                row["snf_pct_std"] = _pooled_std(
                    trimmed["snf_pct_mean"].astype(float),
                    trimmed["snf_pct_std"].fillna(0).astype(float),
                    trim_counts,
                )
    return row


def build_baselines_from_month_stats(month_stats_df, target_year, target_month):
    if month_stats_df is None or not len(month_stats_df):
        return pd.DataFrame()
    stats = month_stats_df.copy()
    stats["ym"] = stats["file_year"].astype(int) * 100 + stats["file_month"].astype(int)
    target_ym = int(target_year) * 100 + int(target_month)
    prior = stats[stats["ym"] < target_ym].copy()
    if not len(prior):
        return pd.DataFrame()
    rows = []
    for (facility, dcs), all_group in prior.groupby(["facility", "dcs"]):
        total_prior_months = len(all_group)
        all_year = _baseline_from_month_groups(
            facility, dcs, "all", all_group, total_prior_months,
            len(all_group[all_group["season"] == season_for_month(target_month)]),
        )
        all_year.update({"file_year": int(target_year), "file_month": int(target_month)})
        rows.append(all_year)
        for season, season_group in all_group.groupby("season"):
            baseline = _baseline_from_month_groups(
                facility, dcs, season, season_group, total_prior_months, len(season_group)
            )
            baseline.update({"file_year": int(target_year), "file_month": int(target_month)})
            rows.append(baseline)
    return pd.DataFrame(rows)


def build_baselines(df):
    rows = []
    for (facility, dcs, season), group in df.groupby(["facility", "dcs", "season"]):
        if len(group) < 10:
            continue
        rows.append(_legacy_baseline_row(facility, dcs, season, group))
    for (facility, dcs), group in df.groupby(["facility", "dcs"]):
        if len(group) < 10:
            continue
        rows.append(_legacy_baseline_row(facility, dcs, "all", group))
    return pd.DataFrame(rows)


def _legacy_baseline_row(facility, dcs, season, group):
    row = {"facility": facility, "dcs": dcs, "society_name": group["society_name"].mode().iloc[0], "season": season, "record_count": len(group), "eligible": 1}
    for metric in METRICS:
        summary = _metric_summary(group[metric])
        for suffix, value in summary.items():
            row[f"{metric}_{suffix}"] = value
        if metric == "snf_pct" and row["snf_pct_std"] and row["snf_pct_std"] > 0.5:
            trimmed = group[(group["snf_pct"] >= row["snf_pct_q1"]) & (group["snf_pct"] <= row["snf_pct_q3"])]["snf_pct"]
            if len(trimmed) >= 5:
                row["snf_pct_mean"] = float(trimmed.mean())
                row["snf_pct_std"] = _safe_std(trimmed)
    return row


SHARED_EVENT_COLUMNS = [
    "case_id", "facility", "file_year", "file_month", "screening_date", "shift", "case_scope", "vehicle",
    "event_direction", "societies_affected", "total_active", "route_active", "pct_flagged", "serial_nos",
    "event_screening_category", "screening_category", "priority", "recommended_next_step",
    "pattern_type", "channel", "statistic", "common_mode_shift_pct",
]


def _empty_flagged_frame():
    return pd.DataFrame(columns=FLAG_COLUMNS)


def zscore(value, mean, std):
    return 0.0 if std in (None, 0) or pd.isna(std) else (value - mean) / std


def _baseline_lookup(baselines):
    return {(row["facility"], row["dcs"], row["season"]): row for _, row in baselines.iterrows()}


def _resolve_baseline(lookup, facility, dcs, season):
    """Pick the seasonal baseline, else the all-year fallback; return (baseline, low_seasonal)."""
    baseline = lookup.get((facility, dcs, season))
    if baseline is not None and int(baseline.get("eligible", 1)) == 1 and baseline["record_count"] >= 15:
        return baseline, 0
    fallback = lookup.get((facility, dcs, "all"))
    if fallback is None or int(fallback.get("eligible", 1)) == 0 or fallback["record_count"] < 30:
        return None, 0
    return fallback, 1


def has_screenable_baseline(df, baselines):
    """True when at least one society in df has an eligible baseline the rules can use."""
    if baselines is None or not len(baselines):
        return False
    lookup = _baseline_lookup(baselines)
    keys = df[["facility", "dcs", "season"]].drop_duplicates()
    return any(
        _resolve_baseline(lookup, row.facility, row.dcs, row.season)[0] is not None
        for row in keys.itertuples(index=False)
    )


def resolve_milk_classes(df, baselines, milk_classes=None, config=SCREENING_CONFIG):
    """Return {(facility, dcs): (milk_class, source)} for every society with a usable baseline.

    Priority: a `milk_class` column on the records, then the `milk_classes` mapping
    (keyed by dcs or (facility, dcs)), then inference from the baseline fat and CLR means.
    """
    milk_classes = milk_classes or {}
    lookup = _baseline_lookup(baselines) if baselines is not None and len(baselines) else {}
    supplied_column = {}
    if "milk_class" in df.columns:
        for key, group in df.groupby(["facility", "dcs"]):
            values = group["milk_class"].map(normalize_milk_class).dropna()
            if len(values):
                supplied_column[key] = values.mode().iloc[0]
    resolved = {}
    for (facility, dcs), group in df.groupby(["facility", "dcs"]):
        key = (facility, dcs)
        explicit = supplied_column.get(key) or normalize_milk_class(
            milk_classes.get(key, milk_classes.get(dcs))
        )
        if explicit:
            resolved[key] = (explicit, "supplied")
            continue
        baseline, _ = _resolve_baseline(lookup, facility, dcs, group["season"].iloc[0])
        if baseline is not None:
            resolved[key] = (infer_milk_class(baseline["fat_pct_mean"], baseline["clr_mean"], config), "inferred")
    return resolved


def _record_order(df):
    dates = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    shifts = df["shift"].map({"M": 0, "E": 1}).fillna(2)
    return pd.DataFrame({"d": dates.fillna(pd.Timestamp("1900-01-01")), "s": shifts, "pos": range(len(df))}, index=df.index)


def _cusum_alarms(z_values, config):
    """One-sided upper/lower CUSUM over a time-ordered z series; True where the statistic exceeds h.

    The statistic resets to zero after each alarm.
    """
    up = down = 0.0
    alarms_up, alarms_down = [], []
    for z in z_values:
        z = max(-config.cusum_z_cap, min(config.cusum_z_cap, z))
        up = max(0.0, up + z - config.cusum_k)
        down = max(0.0, down - z - config.cusum_k)
        fired_up, fired_down = up > config.cusum_h, down > config.cusum_h
        alarms_up.append(fired_up)
        alarms_down.append(fired_down)
        # Standard practice: restart the statistic after an alarm so a past excursion cannot keep
        # the alarm on while later records are back to normal.
        if fired_up:
            up = 0.0
        if fired_down:
            down = 0.0
    return alarms_up, alarms_down


METRIC_FIELDS = {  # metric -> (record field, baseline mean column, baseline std column)
    "fat": ("fat_pct", "fat_pct_mean", "fat_pct_std"),
    "snf": ("snf_pct", "snf_pct_mean", "snf_pct_std"),
    "clr": ("clr", "clr_mean", "clr_std"),
    "qty": ("qty", "qty_mean", "qty_std"),
}
COMMON_MODE_REPORT_METRICS = ("fat", "snf", "clr")  # quantity is adjusted for but not reported as a quality shift


def resolve_solids_provenance(df, solids_provenance=None, config=SCREENING_CONFIG):
    """Return {(facility, dcs): (provenance, source)} for every society in df.

    Fat, SNF and CLR are two independent measurements: one is computed from the other two. Which one
    is derived is taken, in order, from a `solids_provenance` column on the records, the
    `solids_provenance` argument (keyed by dcs or (facility, dcs)), then the configured default, which
    is an assumption (source `assumed`): SNF is computed from CLR and fat.
    """
    mapping = solids_provenance or {}
    column = {}
    if "solids_provenance" in df.columns:
        for key, group in df.groupby(["facility", "dcs"]):
            values = group["solids_provenance"].map(normalize_solids_provenance).dropna()
            if len(values):
                column[key] = values.mode().iloc[0]
    resolved = {}
    for facility, dcs in df[["facility", "dcs"]].drop_duplicates().itertuples(index=False):
        key = (facility, dcs)
        explicit = column.get(key) or normalize_solids_provenance(mapping.get(key, mapping.get(dcs)))
        if explicit:
            resolved[key] = (explicit, "supplied")
        else:
            default = normalize_solids_provenance(config.solids_provenance_default) or "snf_derived"
            resolved[key] = (default, "assumed")
    return resolved


def _solids_reps(provenance, config):
    """Return (primary, tested): the measurement(s) that carry the density evidence, and those tried.

    The derived measurement is a second view of the same evidence. It is only tried (it can trigger
    the composite rule on its own guardrail) when `consult_derived_measure` is on, and it is never
    counted as corroboration unless both were independently measured.
    """
    primary = {"snf_derived": ("clr",), "clr_derived": ("snf",), "independent": ("snf", "clr")}[provenance]
    if provenance == "independent" or config.consult_derived_measure:
        tested = ("snf", "clr")
    else:
        tested = primary
    return primary, tested


def _densest_half_center(values, reference=None, tolerance=0.8):
    """Robust centre: the plain median, unless a large minority has pulled it off the main body.

    A plain median is the most efficient robust choice, but it is biased when a large minority moves
    (43% of societies diluted drags it to about -1.2 sigma of the rest). When the median and the
    median of the densest half (the shortest window holding ceil(n/2) values) disagree by more than
    `tolerance` in the units of `reference` (z-scores of the same societies; the values themselves
    when omitted), the densest half is used: it stays on the main body of societies unless more than
    half moved together, in which case that group is the common mode and is reported as systemic.
    """
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return 0.0

    def densest(array):
        ordered = np.sort(array)
        k = (n + 1) // 2
        start = int(np.argmin(ordered[k - 1:] - ordered[: n - k + 1]))
        return float(np.median(ordered[start:start + k]))

    ref = values if reference is None else np.asarray(reference, dtype=float)
    if abs(densest(ref) - float(np.median(ref))) <= tolerance:
        return float(np.median(values))
    return densest(values)


def prepare_records(df, baselines, milk_classes=None, solids_provenance=None, config=SCREENING_CONFIG):
    """Resolve baselines, remove the per-facility-shift common-mode shift, and compute z-scores.

    Common mode: for each facility shift (facility, date, shift) with at least
    `common_mode_min_societies` active societies, the common relative residual
    (value / baseline mean - 1) over ALL active societies is estimated per metric (median of the
    densest half, a robust centre) and divided out of every society's record. A union-wide weather,
    feed, analyser or rate-chart shift therefore moves the baseline of the day, not every society's
    flag. The estimator is robust to a large minority of adulterated societies, and a shift in more
    than half the societies is reported as a systemic case (see build_shared_event_cases) instead of
    being silently absorbed.
    """
    if baselines is None or not len(baselines):
        return {"items": {}, "slots": {}, "classes": {}, "provenance": {}, "df": df}
    lookup = _baseline_lookup(baselines)
    classes = resolve_milk_classes(df, baselines, milk_classes, config)
    provenance = resolve_solids_provenance(df, solids_provenance, config)
    items = {}
    for position, record in enumerate(df.itertuples(index=False)):
        baseline, low_seasonal = _resolve_baseline(lookup, record.facility, record.dcs, record.season)
        if baseline is None:
            continue
        items[position] = {"record": record, "baseline": baseline, "low_seasonal": low_seasonal}

    by_slot = {}
    for position, item in items.items():
        record = item["record"]
        by_slot.setdefault((record.facility, record.date, record.shift), []).append(position)
    slots = {}
    for slot, positions in by_slot.items():
        n_societies = len({items[p]["record"].dcs for p in positions})
        info = {"n": n_societies, "cm": dict.fromkeys(METRIC_FIELDS, 0.0),
                "median_z": dict.fromkeys(METRIC_FIELDS, 0.0), "applied": False, "positions": positions}
        if n_societies >= config.common_mode_min_societies:
            for metric, (field_name, mean_col, std_col) in METRIC_FIELDS.items():
                rel, zs = [], []
                for p in positions:
                    value, base = getattr(items[p]["record"], field_name), items[p]["baseline"]
                    if base[mean_col] and base[mean_col] > 0:
                        rel.append(value / base[mean_col] - 1.0)
                    zs.append(zscore(value, base[mean_col], base[std_col]))
                if rel:
                    info["median_z"][metric] = _densest_half_center(zs)
                    if config.common_mode and len(rel) == len(zs):
                        info["cm"][metric] = float(max(-0.5, min(0.5, _densest_half_center(rel, reference=zs))))
            info["applied"] = bool(config.common_mode)
        slots[slot] = info

    for slot, info in slots.items():
        for position in info["positions"]:
            item = items[position]
            record, baseline = item["record"], item["baseline"]
            adjusted, z = {}, {}
            for metric, (field_name, mean_col, std_col) in METRIC_FIELDS.items():
                adjusted[metric] = getattr(record, field_name) / (1.0 + info["cm"][metric])
                z[metric] = zscore(adjusted[metric], baseline[mean_col], baseline[std_col])
            item["adj"], item["z"], item["slot"] = adjusted, z, slot
    return {"items": items, "slots": slots, "classes": classes, "provenance": provenance, "df": df}


def apply_rules(df, baselines, milk_classes=None, config=SCREENING_CONFIG, solids_provenance=None, prepared=None):
    """Apply the screening rules with relative guardrails and sustained-evidence control.

    Rules (methodology `screening-v3-composite`):

    * composite low-solids/density (columns R1/R7 record which representation crossed; `RL_low_solids_density`
      is the single signal) and composite high-solids/density (R2/R5; `RH_high_solids_density`). SNF and
      CLR are one piece of evidence, so their combination does not escalate to RESAMPLE; independent
      corroboration (fat, or a genuinely separate SNF and CLR measurement) does;
    * R3 low fat; R4 density up with fat down; R6 volume up with composition down and fat-kg conserved.

    A rule fires only when (a) its z-score condition holds on records with the common-mode shift removed,
    (b) the deviation from the society's own baseline mean exceeds the milk-class guardrail, and (c)
    there is evidence beyond a single ordinary tail draw: |z| >= config.single_record_z on a metric the
    rule uses, or that metric's within-month CUSUM is in alarm.
    """
    if baselines is None or not len(baselines):
        return _empty_flagged_frame()
    if prepared is None:
        prepared = prepare_records(df, baselines, milk_classes, solids_provenance, config)
    items, slots = prepared["items"], prepared["slots"]
    classes, provenances = prepared["classes"], prepared["provenance"]
    order = _record_order(df)
    order_date, order_shift = order["d"].tolist(), order["s"].tolist()

    # Within-month CUSUM per society and metric, in collection order, on common-mode-adjusted z.
    alarms = {}
    if config.use_cusum:
        by_society = {}
        for position, item in items.items():
            by_society.setdefault((item["record"].facility, item["record"].dcs), []).append(position)
        for positions in by_society.values():
            ordered = sorted(positions, key=lambda p: (order_date[p], order_shift[p], p))
            for metric in METRIC_FIELDS:
                up, down = _cusum_alarms([items[p]["z"][metric] for p in ordered], config)
                for p, a_up, a_down in zip(ordered, up, down):
                    alarms[(p, metric, "up")] = a_up
                    alarms[(p, metric, "down")] = a_down

    flagged_rows = []
    for position, item in items.items():
        record, baseline, low_seasonal, z = item["record"], item["baseline"], item["low_seasonal"], item["z"]
        adj = item["adj"]
        milk_class, class_source = classes[(record.facility, record.dcs)]
        provenance, provenance_source = provenances[(record.facility, record.dcs)]
        primary, tested = _solids_reps(provenance, config)
        guard = config.guardrails[milk_class]
        z_fat, z_snf, z_clr, z_qty = z["fat"], z["snf"], z["clr"], z["qty"]
        d = {
            "fat": adj["fat"] - baseline["fat_pct_mean"],
            "snf": adj["snf"] - baseline["snf_pct_mean"],
            "clr": adj["clr"] - baseline["clr_mean"],
        }
        guard_drop = {"snf": guard.snf_drop, "clr": guard.clr_drop}
        guard_rise = {"snf": guard.snf_rise, "clr": guard.clr_rise}

        def evidence(metric, direction, position=position, z=z):
            value = z[metric]
            if (value >= config.single_record_z) if direction == "up" else (value <= -config.single_record_z):
                return "single_record"
            if alarms.get((position, metric, direction)):
                return "cusum"
            return None

        # Composite density evidence: one signal, possibly seen through two representations (SNF, CLR).
        low_reps = {m: evidence(m, "down") for m in tested if z[m] < -2.0 and -d[m] >= guard_drop[m]}
        low_reps = {m: e for m, e in low_reps.items() if e}
        high_reps = {m: evidence(m, "up") for m in tested if z[m] > 2.0 and d[m] >= guard_rise[m]}
        high_reps = {m: e for m, e in high_reps.items() if e}

        fired = {}
        if z_fat < -2.5 and -d["fat"] >= guard.fat_drop:
            fired["R3"] = [evidence("fat", "down")]
        r4_reps = [m for m in tested if z[m] > 1.5 and d[m] >= guard_rise[m]]
        if r4_reps and z_fat < -0.5:
            fired["R4"] = [evidence(m, "up") for m in r4_reps] + [evidence("fat", "down")]
        qty_rel = adj["qty"] / baseline["qty_mean"] - 1.0 if baseline["qty_mean"] else 0.0
        fat_kg_rel = (
            adj["qty"] * adj["fat"] / (baseline["qty_mean"] * baseline["fat_pct_mean"]) - 1.0
            if baseline["qty_mean"] and baseline["fat_pct_mean"] else 0.0
        )
        f6 = config.r6_guardrail_fraction
        fat_low = z_fat < -1.5 and -d["fat"] >= f6 * guard.fat_drop
        dens_low = any(z[m] < -1.5 and -d[m] >= f6 * guard_drop[m] for m in tested)
        if (
            z_qty > 2.0 and qty_rel >= config.r6_qty_rise_fraction and fat_kg_rel <= config.r6_fat_kg_tolerance
            and (fat_low or dens_low)
        ):
            fired["R6"] = [evidence("qty", "up"), evidence("fat", "down")] + [evidence(m, "down") for m in tested]
        bases = {rule: [e for e in found if e] for rule, found in fired.items()}
        bases = {rule: found for rule, found in bases.items() if found}
        if low_reps:
            bases["RL"] = list(low_reps.values())
        if high_reps:
            bases["RH"] = list(high_reps.values())

        # Independent corroboration: fat moving with density, R3/R6, or SNF and CLR genuinely both measured.
        fat_support = z_fat <= config.corroboration_fat_z and (
            -d["fat"] >= config.corroboration_fat_guardrail_fraction * guard.fat_drop
        )
        both_measured = provenance == "independent"
        corroborated = int(
            ("RL" in bases and (fat_support or "R3" in bases or "R6" in bases or (both_measured and len(low_reps) == 2)))
            or ("RH" in bases and (fat_support or "R3" in bases or (both_measured and len(high_reps) == 2)))
        )
        rules = {
            "R1": int("snf" in low_reps), "R2": int("snf" in high_reps), "R3": int("R3" in bases),
            "R4": int("R4" in bases), "R5": int("clr" in high_reps), "R6": int("R6" in bases),
            "R7": int("clr" in low_reps), "RL": int("RL" in bases), "RH": int("RH" in bases),
        }

        if baseline["record_count"] < 30:  # thin baseline: keep only extreme deviations
            if not any(abs(value) > config.single_record_z for value in (z_snf, z_fat, z_clr)):
                rules = dict.fromkeys(rules, 0)
                corroborated = 0

        if any(rules.values()):
            used = set()
            for rule in ("R3", "R4", "R6", "RL", "RH"):
                if rules[rule]:
                    used.update(bases[rule])
            cm = slots[item["slot"]]["cm"]
            flagged_rows.append({
                "facility": record.facility,
                "serial_no": getattr(record, "serial_no", None),
                "dcs": record.dcs,
                "society_name": record.society_name,
                "date": record.date,
                "shift": record.shift,
                "vehicle": record.vehicle,
                "qty": record.qty,
                "fat_pct": record.fat_pct,
                "snf_pct": record.snf_pct,
                "clr": record.clr,
                "z_fat": z_fat,
                "z_snf": z_snf,
                "z_clr": z_clr,
                "z_qty": z_qty,
                "R1_snf_drop": rules["R1"],
                "R2_snf_spike": rules["R2"],
                "R3_fat_drop": rules["R3"],
                "R4_ratio_break": rules["R4"],
                "R5_clr_spike": rules["R5"],
                "R6_dilution": rules["R6"],
                "R7_clr_drop": rules["R7"],
                "R8_repeated_spike": 0,
                "RL_low_solids_density": rules["RL"],
                "RH_high_solids_density": rules["RH"],
                "independent_corroboration": corroborated,
                "solids_provenance": provenance,
                "solids_provenance_source": provenance_source,
                "low_seasonal_data": low_seasonal,
                "file_month": record.file_month,
                "file_year": record.file_year,
                "b_fat": baseline["fat_pct_mean"],
                "b_snf": baseline["snf_pct_mean"],
                "b_clr": baseline["clr_mean"],
                "b_qty": baseline["qty_mean"],
                "season": record.season,
                "milk_class": milk_class,
                "milk_class_source": class_source,
                "evidence_basis": "+".join(sorted(used)),
                "common_mode_slot": 0,
                "cm_fat_pct": 100.0 * cm["fat"],
                "cm_snf_pct": 100.0 * cm["snf"],
                "cm_clr_pct": 100.0 * cm["clr"],
                "cm_qty_pct": 100.0 * cm["qty"],
            })
    flagged = pd.DataFrame(flagged_rows) if flagged_rows else _empty_flagged_frame()

    # R8 is intentionally disabled. A fixed count above p90 has a high null
    # probability for societies with many collections and is not exposure-aware.
    # The column remains in the compatibility schema and is always zero.
    return flagged if len(flagged) else _empty_flagged_frame()


def diagnose(row):
    """Map rule columns to (screening category, priority, case code).

    The composite low/high solids-density rule is one signal even when SNF and CLR both crossed their
    guardrails (SNF is usually computed from CLR and fat), so it is REVIEW on its own. It is RESAMPLE
    only with independent corroboration (`independent_corroboration`: fat moving with it, or SNF and
    CLR both genuinely measured). Legacy rows without the composite columns are read from R1/R7 and
    R2/R5.
    """
    low = row.get("RL_low_solids_density", row.get("R1_snf_drop", 0) or row.get("R7_clr_drop", 0))
    high = row.get("RH_high_solids_density", row.get("R2_snf_spike", 0) or row.get("R5_clr_spike", 0))
    corroborated = row.get("independent_corroboration", 0) == 1
    if row.get("R6_dilution", 0) == 1:
        return ("VOLUME_COMPOSITION_SHIFT", "RESAMPLE", "S6")
    if low == 1:
        return ("LOW_DENSITY_COMPOSITION_SCREEN", "RESAMPLE" if corroborated else "REVIEW", "S1_7")
    if high == 1:
        return ("HIGH_DENSITY_COMPOSITION_SCREEN", "RESAMPLE" if corroborated else "REVIEW", "S2_5")
    if row.get("R3_fat_drop", 0) == 1:
        return ("LOW_FAT_SCREEN", "REVIEW", "S3")
    if row.get("R4_ratio_break", 0) == 1:
        return ("COMPOSITION_RELATIONSHIP_SCREEN", "REVIEW", "S4")
    if row.get("R8_repeated_spike", 0) == 1:
        return ("LEGACY_RULE_DISABLED", "MONITOR", "S_LEGACY")
    return ("UNCLASSIFIED_SCREENING_SIGNAL", "MONITOR", "S0")


def explain(row, diagnosis):
    return (
        f"SNF {row['snf_pct']:.2f}% (base {row['b_snf']:.2f}, z={row['z_snf']:+.1f}); "
        f"Fat {row['fat_pct']:.2f}% (base {row['b_fat']:.2f}, z={row['z_fat']:+.1f}); "
        f"CLR {row['clr']:.1f} (base {row['b_clr']:.1f}, z={row['z_clr']:+.1f}); "
        f"QTY {row['qty']:.1f} (base {row['b_qty']:.1f}, z={row['z_qty']:+.1f}). "
        f"Screening category: {diagnosis}. "
        f"Milk class: {row.get('milk_class', 'unknown')} ({row.get('milk_class_source', 'n/a')}); "
        f"evidence: {row.get('evidence_basis', 'n/a')}. "
        f"Solids provenance: {row.get('solids_provenance', 'n/a')} ({row.get('solids_provenance_source', 'n/a')}); "
        "SNF and CLR count as one piece of evidence."
        + _common_mode_note(row)
        + " Confirmatory testing is required."
    )


def _common_mode_note(row):
    shifts = {name: row.get(f"cm_{name}_pct", 0.0) for name in ("fat", "snf", "clr", "qty")}
    material = {k: v for k, v in shifts.items() if v is not None and not pd.isna(v) and abs(v) >= 1.0}
    if not material:
        return ""
    text = ", ".join(f"{k.upper()} {v:+.1f}%" for k, v in material.items())
    return f" Z-scores are after removing the facility-shift common-mode movement ({text})."


def downgrade_confidence(confidence):
    order = ["MONITOR", "REVIEW", "RESAMPLE"]
    if confidence not in order:
        return confidence
    return order[max(0, order.index(confidence) - 1)]


def apply_confidence_adjustments(flagged):
    if not len(flagged):
        return flagged
    adjusted = flagged.copy()
    adjusted["confidence_base"] = adjusted["confidence"]
    notes = []
    for idx, row in adjusted.iterrows():
        confidence = row["confidence"]
        row_notes = []
        if pd.notna(row.get("qty")) and row.get("qty") < 10:
            confidence = downgrade_confidence(confidence)
            row_notes.append("screening priority reduced for QTY < 10L")
        if row.get("low_seasonal_data", 0) == 1 and confidence == "RESAMPLE":
            confidence = "REVIEW"
            row_notes.append("screening priority capped because same-season history is thin")
        adjusted.at[idx, "confidence"] = confidence
        notes.append("; ".join(row_notes))
    adjusted["confidence_note"] = notes
    needs_note = adjusted["confidence_note"].astype(str).str.len() > 0
    adjusted.loc[needs_note, "explanation"] = adjusted.loc[needs_note, "explanation"] + " Note: " + adjusted.loc[needs_note, "confidence_note"] + "."
    return adjusted


def annotate_flag_context(flagged, all_records, config=SCREENING_CONFIG, prepared=None):
    """Add direction and the share of active societies flagged the same way on the facility shift.

    This used to be `seasonal_filter`, which dropped records when more than 30% of the societies were
    already flagged. Nothing is dropped any more: moderate union-wide shifts are removed up front by
    the common-mode subtraction in `prepare_records`, and clusters are reported by
    `build_shared_event_cases`. `seasonal_likely` is retained for compatibility and is always 0;
    `common_mode_slot` marks records on a facility shift whose common-mode shift was large enough to
    open a systemic case.
    """
    if not len(flagged):
        flagged["seasonal_likely"] = 0
        flagged["pct_flagged"] = 0.0
        return flagged
    active = all_records.groupby(["facility", "date", "shift"])["dcs"].nunique().rename("total_active").reset_index()
    flagged["direction"] = np.where(
        (flagged["z_snf"] < -1) | (flagged["z_fat"] < -1) | (flagged["z_clr"] < -1),
        "down",
        np.where((flagged["z_snf"] > 1) | (flagged["z_clr"] > 1), "up", "mixed"),
    )
    counts = flagged.groupby(["facility", "date", "shift", "direction"])["dcs"].nunique().rename("num_dir").reset_index()
    flagged = flagged.merge(counts, on=["facility", "date", "shift", "direction"], how="left")
    flagged = flagged.merge(active, on=["facility", "date", "shift"], how="left")
    flagged["pct_flagged"] = flagged["num_dir"] / flagged["total_active"] * 100
    flagged["seasonal_likely"] = 0
    if prepared is not None:
        systemic = {slot for slot, info in prepared["slots"].items() if _common_mode_event(info, config)}
        flagged["common_mode_slot"] = [
            int((f, d, sh) in systemic) for f, d, sh in zip(flagged["facility"], flagged["date"], flagged["shift"])
        ]
    return flagged


seasonal_filter = annotate_flag_context  # deprecated name; no longer suppresses anything


SHARED_EVENT_CATEGORIES = {
    "FACILITY": "SHARED_EVENT_FACILITY_REVIEW",
    "ROUTE": "SHARED_EVENT_ROUTE_REVIEW",
    "COMMON_MODE": "COMMON_MODE_SHIFT_REVIEW",
}


def _common_mode_event(info, config):
    """Dominant reportable common-mode metric (metric, median z) for a slot, or None."""
    if not info["applied"]:
        return None
    metric = max(COMMON_MODE_REPORT_METRICS, key=lambda m: abs(info["median_z"][m]))
    value = info["median_z"][metric]
    return (metric, value) if abs(value) >= config.common_mode_report_z else None


def _route_clusters(prepared, config):
    """Yield route (vehicle) clusters per facility shift, after common-mode removal.

    Per vehicle and direction, a Stouffer statistic sum(z) / sqrt(n) over the vehicle's societies is
    computed on the density evidence (the primary solids measurement per provenance, never both SNF
    and CLR as separate evidence) and, for low direction, on fat. A cluster needs the statistic to
    reach `route_stouffer_z`, at least `route_min_societies` societies (and `route_share` of the
    vehicle) individually moved by `route_member_z`, and a material move (median of at least half the
    class guardrail). Societies need not be individually flagged: moderate dilution of 2-3 societies on
    one tanker is the pattern this exists to surface.
    """
    by_vehicle = {}
    for position, item in prepared["items"].items():
        record = item["record"]
        by_vehicle.setdefault((item["slot"], record.vehicle), []).append(position)
    for (slot, vehicle), positions in sorted(by_vehicle.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        societies = {}
        for p in positions:
            item = prepared["items"][p]
            societies.setdefault(item["record"].dcs, p)
        if len(societies) < config.route_min_societies:
            continue
        stats = {"down": {}, "up": {}}
        channel_data = {}
        for dcs, p in societies.items():
            item = prepared["items"][p]
            record, baseline, z, adj = item["record"], item["baseline"], item["z"], item["adj"]
            provenance, _ = prepared["provenance"][(record.facility, dcs)]
            primary, _ = _solids_reps(provenance, config)
            milk_class, _ = prepared["classes"][(record.facility, dcs)]
            guard = config.guardrails[milk_class]
            d = {"snf": adj["snf"] - baseline["snf_pct_mean"], "clr": adj["clr"] - baseline["clr_mean"],
                 "fat": adj["fat"] - baseline["fat_pct_mean"]}
            gd = {"snf": guard.snf_drop, "clr": guard.clr_drop}
            gr = {"snf": guard.snf_rise, "clr": guard.clr_rise}
            z_dens = float(np.mean([z[m] for m in primary]))
            channel_data[dcs] = {
                ("down", "density"): (-z_dens, float(np.mean([-d[m] / gd[m] for m in primary])), record.serial_no),
                ("up", "density"): (z_dens, float(np.mean([d[m] / gr[m] for m in primary])), record.serial_no),
                ("down", "fat"): (-z["fat"], -d["fat"] / guard.fat_drop, record.serial_no),
            }
        n = len(societies)
        for (direction, channel) in (("down", "density"), ("up", "density"), ("down", "fat")):
            zs = [channel_data[dcs][(direction, channel)][0] for dcs in societies]
            members = [dcs for dcs, zi in zip(societies, zs) if zi >= config.route_member_z]
            stouffer = sum(zs) / np.sqrt(n)
            if (
                stouffer >= config.route_stouffer_z
                and len(members) >= config.route_min_societies
                and len(members) / n >= config.route_share
                and float(np.median([channel_data[dcs][(direction, channel)][1] for dcs in members])) >= 0.5
            ):
                stats[direction][channel] = (float(stouffer), members)
        for direction, channels in stats.items():
            if channels:
                members = sorted({dcs for _, ms in channels.values() for dcs in ms})
                yield {
                    "slot": slot, "vehicle": vehicle, "direction": direction, "n": n, "members": members,
                    "channels": sorted(channels), "statistic": max(v[0] for v in channels.values()),
                    "serials": [channel_data[dcs][(direction, sorted(channels)[0])][2] for dcs in members],
                }


def build_shared_event_cases(flagged, month_df, config=SCREENING_CONFIG, prepared=None):
    """Report shared patterns as facility- and route-level review cases. Nothing is ever suppressed.

    Three patterns, each a case with a `pattern_type`:

    * `COMMON_MODE_SHIFT` (scope FACILITY, category COMMON_MODE_SHIFT_REVIEW): the median of all active
      societies moved by at least `common_mode_report_z` sigma on a facility shift. The shift has
      already been subtracted before the rules ran so it does not flag every society; this case sends it
      to a systemic queue (calibration, reception, feed, weather, rate-chart or tampering at a shared
      point). A shift in more than half the societies cannot be told apart from a facility-wide cause
      without a reference test, so it is always reported.
    * `FACILITY_CLUSTER` (scope FACILITY): more than `shared_event_fraction` of active societies were
      individually flagged in the same direction after common-mode removal. The society records stay in
      the report; the case adds the facility context.
    * `ROUTE_CLUSTER` (scope ROUTE): societies on one vehicle moved together (see `_route_clusters`).
    """
    columns = SHARED_EVENT_COLUMNS
    rows = []

    def base_row(facility, date, shift, direction, year, month):
        return {
            "facility": facility, "file_year": int(year), "file_month": int(month), "screening_date": date,
            "shift": shift, "event_direction": direction, "priority": "REVIEW", "serial_nos": "",
            "route_active": None, "common_mode_shift_pct": None, "channel": "", "statistic": None,
        }

    year = int(month_df["file_year"].iloc[0]) if len(month_df) else 0
    month = int(month_df["file_month"].iloc[0]) if len(month_df) else 0
    route_clusters = list(_route_clusters(prepared, config)) if prepared is not None else []

    if prepared is not None:
        events = {}  # (facility, date, direction) -> per-shift events, consolidated to one case per facility day
        for slot, info in sorted(prepared["slots"].items(), key=lambda kv: str(kv[0])):
            event = _common_mode_event(info, config)
            if event is None:
                continue
            metric, value = event
            direction = "down" if value < 0 else "up"
            moved = 0
            for p in info["positions"]:
                item = prepared["items"][p]
                field_name, mean_col, std_col = METRIC_FIELDS[metric]
                z_raw = zscore(getattr(item["record"], field_name), item["baseline"][mean_col], item["baseline"][std_col])
                moved += int(z_raw <= -1.0) if direction == "down" else int(z_raw >= 1.0)
            facility, date, shift = slot
            events.setdefault((facility, date, direction), []).append(
                {"shift": shift, "metric": metric, "z": float(value), "cm": info["cm"][metric], "n": info["n"], "moved": moved}
            )
        for (facility, date, direction), shifts in events.items():
            strongest = max(shifts, key=lambda e: abs(e["z"]))
            label = "+".join(sorted({e["shift"] for e in shifts}, key={"M": 0, "E": 1}.get))
            rows.append({
                **base_row(facility, date, label, direction, year, month),
                "case_scope": "FACILITY", "vehicle": None, "pattern_type": "COMMON_MODE_SHIFT",
                "societies_affected": strongest["moved"], "total_active": strongest["n"],
                "pct_flagged": 100.0 * strongest["moved"] / strongest["n"],
                "event_screening_category": "COMMON_MODE_SHIFT",
                "screening_category": SHARED_EVENT_CATEGORIES["COMMON_MODE"],
                "common_mode_shift_pct": 100.0 * strongest["cm"], "channel": strongest["metric"],
                "statistic": strongest["z"],
                "recommended_next_step": (
                    f"Median {strongest['metric'].upper()} across {strongest['n']} active societies moved {direction} "
                    f"({100.0 * strongest['cm']:+.1f}%, median z {strongest['z']:+.1f}) on shift(s) {label}. The shift "
                    "was removed before individual screening so it does not flag every society. Investigate shared "
                    "causes (analyser calibration or formula change, reception, feed, weather, rate chart, transport "
                    "or tampering at a shared point) with a reference test on a sample of societies."
                ),
            })

    if len(flagged) and "pct_flagged" in flagged.columns:
        for (facility, date, shift, direction), event in flagged.groupby(["facility", "date", "shift", "direction"]):
            total_active = int(event["total_active"].iloc[0])
            affected = int(event["dcs"].nunique())
            if not total_active or affected / total_active <= config.shared_event_fraction:
                continue
            on_routes = sorted(
                {str(c["vehicle"]) for c in route_clusters if c["slot"] == (facility, date, shift) and c["direction"] == direction}
            )
            route_note = (
                " Concentrated on vehicle(s) " + ", ".join(on_routes) + "." if on_routes
                else " No single vehicle accounts for the pattern."
            )
            rows.append({
                **base_row(facility, date, shift, direction, event["file_year"].iloc[0], event["file_month"].iloc[0]),
                "case_scope": "FACILITY", "vehicle": None, "pattern_type": "FACILITY_CLUSTER",
                "societies_affected": affected, "total_active": total_active,
                "pct_flagged": 100.0 * affected / total_active,
                "serial_nos": ",".join(str(int(v)) for v in sorted(event["serial_no"].dropna().unique())),
                "event_screening_category": event["diagnosis"].mode().iloc[0],
                "screening_category": SHARED_EVENT_CATEGORIES["FACILITY"],
                "recommended_next_step": (
                    f"{affected} of {total_active} active societies were flagged {direction} together on this shift "
                    "after the common-mode shift was removed. Their records remain in the individual report. "
                    "Investigate facility-level causes (instrument calibration, reception/processing, transport, a "
                    "shared supplier) and collect controlled resamples across societies." + route_note
                ),
            })

    if prepared is not None:
        for cluster in route_clusters:
            facility, date, shift = cluster["slot"]
            members = len(cluster["members"])
            rows.append({
                **base_row(facility, date, shift, cluster["direction"], year, month),
                "case_scope": "ROUTE", "vehicle": cluster["vehicle"], "pattern_type": "ROUTE_CLUSTER",
                "societies_affected": members, "route_active": cluster["n"], "total_active": int(
                    prepared["slots"][cluster["slot"]]["n"]),
                "pct_flagged": 100.0 * members / max(prepared["slots"][cluster["slot"]]["n"], 1),
                "serial_nos": ",".join(str(int(v)) for v in sorted(v for v in cluster["serials"] if pd.notna(v))),
                "event_screening_category": "ROUTE_CLUSTER", "screening_category": SHARED_EVENT_CATEGORIES["ROUTE"],
                "channel": "+".join(cluster["channels"]), "statistic": cluster["statistic"],
                "recommended_next_step": (
                    f"Societies on vehicle {cluster['vehicle']} moved {cluster['direction']} together "
                    f"({members} of {cluster['n']} active, combined z {cluster['statistic']:.1f}): check transport, "
                    "in-transit handling, route sampling and compartment/instrument records before controlled "
                    "resampling. This pattern is reported even when individual societies are below their own "
                    "alarm thresholds and it does not establish tampering."
                ),
            })

    if not rows:
        return pd.DataFrame(columns=columns)
    cases = pd.DataFrame(rows)
    cases["case_id"] = cases.apply(
        lambda r: hashlib.sha256(
            "|".join(str(r[k]) for k in ("facility", "file_year", "file_month", "screening_date", "shift",
                                         "event_direction", "case_scope", "vehicle", "pattern_type")).encode("utf-8")
        ).hexdigest()[:20],
        axis=1,
    )
    return cases[columns].drop_duplicates(subset=["case_id"]).reset_index(drop=True)


def build_daily_summary(flagged, all_records):
    active = all_records.groupby(["facility", "date", "shift"])["dcs"].nunique().rename("total_active").reset_index()
    if len(flagged):
        counts = flagged.groupby(["facility", "date", "shift"])["dcs"].nunique().rename("num_flagged").reset_index()
        daily = active.merge(counts, on=["facility", "date", "shift"], how="left")
    else:
        daily = active.copy()
        daily["num_flagged"] = 0
    daily["num_flagged"] = daily["num_flagged"].fillna(0).astype(int)
    daily["pct_flagged"] = daily["num_flagged"] / daily["total_active"] * 100
    daily["seasonal_event"] = (daily["pct_flagged"] > 30).astype(int)
    return daily


def build_severity(report):
    if not len(report):
        return pd.DataFrame(
            columns=["facility", "dcs", "society_name", "file_year", "file_month", "flags", "severity", "primary_diagnosis"]
        )
    ym = report["file_year"] * 100 + report["file_month"]
    cutoff = sorted(ym.unique())[-6] if len(ym.unique()) >= 6 else ym.min()
    recent = report[ym >= cutoff]
    group_keys = ["facility", "dcs", "society_name", "file_year", "file_month"]
    severity = recent.groupby(group_keys).size().rename("flags").reset_index()
    def level(count):
        if count >= 30:
            return "VERY_FREQUENT"
        if count >= 15:
            return "FREQUENT"
        if count >= 8:
            return "RECURRING"
        return "ISOLATED"
    severity["severity"] = severity["flags"].apply(level)
    primary = (
        recent.groupby(group_keys)["diagnosis"]
        .agg(lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0])
        .rename("primary_diagnosis")
        .reset_index()
    )
    return severity.merge(primary, on=group_keys, how="left")


def build_month_summaries(df, flagged, report, mode="detection"):
    rows = []
    for (facility, year, month), group in df.groupby(["facility", "file_year", "file_month"]):
        if len(flagged) and "facility" in flagged.columns:
            all_month = flagged[(flagged["facility"] == facility) & (flagged["file_year"] == year) & (flagged["file_month"] == month)]
        else:
            all_month = pd.DataFrame()
        if len(report) and "facility" in report.columns:
            final_month = report[(report["facility"] == facility) & (report["file_year"] == year) & (report["file_month"] == month)]
        else:
            final_month = pd.DataFrame()
        rows.append({
            "facility": facility,
            "file_month": int(month),
            "file_year": int(year),
            "records_processed": int(len(group)),
            "societies_active": int(group["dcs"].nunique()),
            "initial_flags": int(len(all_month)),
            "seasonal_suppressed": int(all_month["seasonal_likely"].sum()) if len(all_month) else 0,
            "final_flags": int(len(final_month)),
            "high_confidence_flags": int((final_month["confidence"] == "RESAMPLE").sum()) if len(final_month) else 0,
            "priority_resample_flags": int((final_month["confidence"] == "RESAMPLE").sum()) if len(final_month) else 0,
            "top_diagnosis": final_month["diagnosis"].mode().iloc[0] if len(final_month) else "",
            "top_screening_category": final_month["diagnosis"].mode().iloc[0] if len(final_month) else "",
            "top_flagged_societies": (
                final_month.groupby(["dcs", "society_name"])
                .agg(flags=("diagnosis", "size"), primary_diagnosis=("diagnosis", lambda s: s.mode().iloc[0]))
                .sort_values("flags", ascending=False)
                .head(5)
                .reset_index()
                .to_dict("records")
                if len(final_month)
                else []
            ),
            "notes": "Calibration / insufficient history" if mode != "detection" else "",
            "mode": mode,
        })
    return pd.DataFrame(rows)


def build_audit_trail(df, flagged, report, mode="detection", shared_cases=None):
    shared_count = int(len(shared_cases)) if shared_cases is not None else 0
    return pd.DataFrame(
        [
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "records_processed", "value": int(len(df)), "mode": mode},
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "societies_active", "value": int(df.groupby(["facility", "dcs"]).ngroups), "mode": mode},
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "initial_flags", "value": int(len(flagged)), "mode": mode},
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "seasonal_suppressed", "value": int(flagged["seasonal_likely"].sum()) if len(flagged) else 0, "mode": mode},
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "final_flags", "value": int(len(report)), "mode": mode},
            {"facility": "ALL", "file_month": None, "file_year": None, "metric": "shared_event_cases", "value": shared_count, "mode": mode},
        ]
    )


def build_calibration_watchlist(month_stats):
    if not len(month_stats):
        return []
    rows = []
    facility_summary = month_stats.groupby("facility").agg(
        fat_mean=("fat_pct_mean", "mean"),
        fat_std=("fat_pct_mean", lambda s: 0.0 if len(s) <= 1 else float(s.std())),
        snf_mean=("snf_pct_mean", "mean"),
        snf_std=("snf_pct_mean", lambda s: 0.0 if len(s) <= 1 else float(s.std())),
        clr_mean=("clr_mean", "mean"),
        clr_std=("clr_mean", lambda s: 0.0 if len(s) <= 1 else float(s.std())),
    ).reset_index()
    for _, row in month_stats.iterrows():
        fac = facility_summary[facility_summary["facility"] == row["facility"]].iloc[0]
        z_fat = zscore(row["fat_pct_mean"], fac["fat_mean"], fac["fat_std"])
        z_snf = zscore(row["snf_pct_mean"], fac["snf_mean"], fac["snf_std"])
        z_clr = zscore(row["clr_mean"], fac["clr_mean"], fac["clr_std"])
        score = abs(z_fat) + abs(z_snf) + abs(z_clr)
        rows.append({
            "facility": row["facility"],
            "dcs": row["dcs"],
            "society_name": row["society_name"],
            "record_count": int(row["record_count"]),
            "fat_mean": row["fat_pct_mean"],
            "snf_mean": row["snf_pct_mean"],
            "clr_mean": row["clr_mean"],
            "deviation_score": round(float(score), 2),
        })
    rows.sort(key=lambda item: item["deviation_score"], reverse=True)
    return rows[:15]


def _jsonable(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if pd.isna(value) else float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(val) for key, val in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return value


def build_analysis_bundle(
    month_df,
    month_stats,
    historical_month_stats,
    baselines,
    flagged,
    report,
    daily,
    severity,
    source_name="",
    mode="detection",
    shared_cases=None,
    milk_classes=None,
    config=SCREENING_CONFIG,
    screened_societies=0,
    solids_provenance=None,
):
    shared_cases = shared_cases if shared_cases is not None else pd.DataFrame(columns=SHARED_EVENT_COLUMNS)
    shared_rows = shared_cases.to_dict("records") if len(shared_cases) else []
    facilities = sorted(month_df["facility"].dropna().unique().tolist())
    facility = facilities[0] if len(facilities) == 1 else "ALL"
    file_year = int(month_df["file_year"].iloc[0])
    file_month = int(month_df["file_month"].iloc[0])
    sections = {}
    diagnosis_counts = report["diagnosis"].value_counts().to_dict() if len(report) else {}
    severity_rows = severity.to_dict("records") if len(severity) else []
    recurring_patterns = build_recurring_signal_indicators(report, records=month_df, config=config)
    watchlist = build_calibration_watchlist(month_stats)
    baseline_snapshot = baselines[["facility", "dcs", "society_name", "season", "record_count", "prior_month_count", "same_season_prior_month_count", "eligible"]].to_dict("records") if len(baselines) else []
    if mode != "detection":
        summary_text = (
            f"Calibration report for {facility} {file_year}-{file_month:02d}; "
            "history is not yet sufficient for record-level screening."
        )
    elif len(report):
        summary_text = f"Prioritized {len(report)} records for review for {facility} {file_year}-{file_month:02d}."
    else:
        summary_text = (
            f"No screening records this period for {facility} {file_year}-{file_month:02d}: "
            f"{screened_societies} societies were screened against eligible baselines and none produced a "
            "reportable signal."
        )
    if mode == "detection" and shared_rows:
        by_type = {}
        for r in shared_rows:
            by_type[r["pattern_type"]] = by_type.get(r["pattern_type"], 0) + 1
        parts = ", ".join(f"{count} {name.replace('_', ' ').lower()}(s)" for name, count in sorted(by_type.items()))
        summary_text += (
            f" {len(shared_rows)} shared-pattern review case(s) reported alongside the individual records: {parts}."
        )
    sections["executive_summary"] = {
        "title": "Executive Summary",
        "mode": mode,
        "summary": summary_text,
        "top_findings": severity_rows[:8] if len(severity_rows) else watchlist[:8],
    }
    sections["audit_trail"] = {
        "title": "Audit Trail",
        "initial_flags": int(len(flagged)),
        "seasonal_suppressed": int(flagged["seasonal_likely"].sum()) if len(flagged) else 0,
        "shared_event_cases": int(len(shared_rows)),
        "final_flags": int(len(report)),
        "mode": mode,
    }
    sections["shared_event_review"] = {
        "title": "Shared Patterns: Common-Mode Shifts, Facility Clusters and Route Clusters",
        "interpretation": (
            "No society record is suppressed. A common-mode shift (median of all active societies on a facility "
            "shift) is removed before individual screening and reported here as a systemic case. Facility clusters "
            "and route (vehicle) clusters are patterns reported for follow-up, not noise: clusters of a minority of "
            "societies on one vehicle can indicate tampering at a shared point."
        ),
        "rows": shared_rows,
    }
    sections["facility_overview"] = {
        "title": "Facility Overview",
        "facility_metrics": month_df.groupby("facility").agg(
            records=("qty", "size"),
            societies=("dcs", "nunique"),
            avg_fat=("fat_pct", "mean"),
            avg_snf=("snf_pct", "mean"),
            avg_clr=("clr", "mean"),
        ).round(2).reset_index().to_dict("records"),
    }
    sections["diagnosis_distribution"] = {
        "title": "Screening Category Distribution",
        "counts": diagnosis_counts,
        "confidence_counts": report["confidence"].value_counts().to_dict() if len(report) else {},
    }
    sections["recurring_signal_indicators"] = {
        "title": "Recurring Screening Signal Indicators",
        "interpretation": (
            "Repeated screening signals can prioritize investigation, but do not identify an adulterant, "
            "establish intent, or prove fraud."
        ),
        "rows": recurring_patterns,
    }
    sections["screening_distribution"] = sections["diagnosis_distribution"]
    sections["top_offenders"] = {
        "title": "Top Screening Signals by Society",
        "rows": (
            report.groupby(["facility", "dcs", "society_name", "diagnosis"]).size().rename("count").reset_index().sort_values("count", ascending=False).head(15).to_dict("records")
            if len(report)
            else []
        ),
    }
    details = report.copy()
    if len(details):
        details = details[~((details["diagnosis"] == "UNCLASSIFIED_SCREENING_SIGNAL") & (details["confidence"] == "MONITOR") & (details["z_snf"].abs() <= 1.5) & (details["z_fat"].abs() <= 1.5) & (details["z_clr"].abs() <= 1.5))]
    sections["detail_logs"] = {"title": "Detail Logs", "rows": details.to_dict("records") if len(details) else []}
    sections["action_plan"] = {
        "title": "Action Plan",
        "actions": [
            {"diagnosis": "LOW_DENSITY_COMPOSITION_SCREEN", "action": "Collect a controlled resample; verify temperature-corrected CLR and reference fat/SNF measurements."},
            {"diagnosis": "HIGH_DENSITY_COMPOSITION_SCREEN", "action": "Collect a controlled resample and select a confirmatory laboratory panel based on chain-of-custody evidence."},
            {"diagnosis": "LOW_FAT_SCREEN", "action": "Repeat the fat measurement with a reference method and verify milk class and sampling procedure."},
            {"diagnosis": "VOLUME_COMPOSITION_SHIFT", "action": "Verify collection records, route context, and sampling integrity before controlled resampling."},
            {"diagnosis": "COMPOSITION_RELATIONSHIP_SCREEN", "action": "Review instrument calibration, formula use, and measurement provenance."},
        ],
    }
    sections["methodology"] = {
        "title": "Methodology Summary",
        "rules": [
            {"id": "RL", "legacy_columns": ["R1", "R7"], "trigger": (
                "composite low solids/density: SNF z < -2.0 with SNF at least snf_drop below baseline, or CLR z < -2.0 "
                "with CLR at least clr_drop below baseline; one signal, escalates only with independent corroboration")},
            {"id": "RH", "legacy_columns": ["R2", "R5"], "trigger": (
                "composite high solids/density: SNF z > 2.0 with SNF at least snf_rise above baseline, or CLR z > 2.0 "
                "with CLR at least clr_rise above baseline; one signal, escalates only with independent corroboration")},
            {"id": "R3", "trigger": "z_fat < -2.5 and Fat at least fat_drop below the society baseline mean"},
            {"id": "R4", "trigger": "density z > 1.5 (guardrailed) and z_fat < -0.5"},
            {"id": "R6", "trigger": (
                "z_qty > 2.0, quantity at least r6_qty_rise_fraction above baseline, fat-kg not up by more than "
                "r6_fat_kg_tolerance, and fat or density down by z < -1.5 and the class guardrail")},
        ],
        "provenance_assumption": (
            f"Default `{config.solids_provenance_default}` when the workbook does not say which of SNF/CLR is "
            "derived; SNF and CLR are counted as one piece of evidence."
        ),
        "evidence_control": (
            f"A rule must also have |z| >= {config.single_record_z} on a metric it uses, or that metric's within-month "
            f"CUSUM (k={config.cusum_k}, h={config.cusum_h}) in alarm."
        ),
        "guardrails_by_milk_class": {name: dataclasses.asdict(g) for name, g in config.guardrails.items()},
        "config": {
            "single_record_z": config.single_record_z,
            "use_cusum": config.use_cusum,
            "cusum_k": config.cusum_k,
            "cusum_h": config.cusum_h,
            "expected_false_alarm_rate": config.expected_false_alarm_rate,
            "recurring_alpha": config.recurring_alpha,
            "shared_event_fraction": config.shared_event_fraction,
            "route_share": config.route_share,
            "solids_provenance_default": config.solids_provenance_default,
            "consult_derived_measure": config.consult_derived_measure,
            "common_mode": config.common_mode,
            "common_mode_min_societies": config.common_mode_min_societies,
            "common_mode_report_z": config.common_mode_report_z,
            "route_stouffer_z": config.route_stouffer_z,
            "route_member_z": config.route_member_z,
        },
        "disabled_rules": [{"id": "R8", "reason": "Fixed exceedance count is not exposure-aware and has an unacceptably high null probability."}],
        "intended_use": SCREENING_DISCLAIMER,
        "baseline_policy": {
            "minimum_total_prior_months": MIN_TOTAL_PRIOR_MONTHS,
            "minimum_same_season_prior_months": MIN_SAME_SEASON_PRIOR_MONTHS,
            "mode": mode,
        },
    }
    sections["calibration"] = {
        "title": "Calibration / Insufficient History",
        "watchlist": watchlist,
        "eligible_societies": int(sum(item.get("eligible", 0) for item in baseline_snapshot)),
        "baseline_snapshot": baseline_snapshot,
    }

    bundle = {
        "methodology_version": METHODOLOGY_VERSION,
        "disclaimer": SCREENING_DISCLAIMER,
        "legacy_schema": {
            "diagnosis": "Deprecated compatibility field containing screening_category.",
            "confidence": "Deprecated compatibility field containing screening_priority.",
            "severity": "Deprecated compatibility field containing screening frequency.",
        },
        "file_identity": {
            "facility": facility,
            "facilities": facilities,
            "file_year": file_year,
            "file_month": file_month,
            "season": month_df["season"].iloc[0],
            "filename": Path(source_name).name if source_name else "",
        },
        "processing_metrics": {
            "records_processed": int(len(month_df)),
            "societies_active": int(month_df["dcs"].nunique()),
            "facility_count": int(len(facilities)),
            "duplicates_removed": 0,
            "parse_warnings": 0,
            "mode": mode,
        },
        "current_month_stats": month_stats.to_dict("records"),
        "historical_baselines": baseline_snapshot,
        "anomaly_records": flagged.to_dict("records") if len(flagged) else [],
        "report_records": report.to_dict("records") if len(report) else [],
        "daily_summary": daily.to_dict("records") if len(daily) else [],
        "severity": severity_rows,
        "recurring_signal_indicators": recurring_patterns,
        "shared_event_cases": shared_rows,
        "solids_provenance": [
            {"facility": key[0], "dcs": key[1], "provenance": value[0], "source": value[1]}
            for key, value in sorted((solids_provenance or {}).items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))
        ],
        "milk_classes": [
            {"facility": key[0], "dcs": key[1], "milk_class": value[0], "source": value[1]}
            for key, value in sorted((milk_classes or {}).items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))
        ],
        "sections": sections,
        "retrieval": {
            "summary_text": sections["executive_summary"]["summary"],
            "top_diagnoses": diagnosis_counts,
            "top_screening_categories": diagnosis_counts,
            "mode": mode,
        },
        "history_inputs": {
            "historical_month_stats_count": int(len(historical_month_stats)) if historical_month_stats is not None else 0,
        },
    }
    return _jsonable(bundle)


def binomial_tail(k, n, p):
    """P(X >= k) for X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    # Sum the upper tail directly in log space (no 1 - lower cancellation, no huge integers), so it
    # stays accurate for tiny p and cannot overflow for large n.
    log_p, log_q = math.log(p), math.log1p(-p)
    log_terms = []
    top = -math.inf
    for i in range(k, n + 1):
        term = math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q
        log_terms.append(term)
        top = max(top, term)
        if i > n * p and term < top - 745:  # past the mode and negligible: the rest cannot matter
            break
    return min(1.0, math.exp(top) * sum(math.exp(t - top) for t in log_terms))


def build_recurring_signal_indicators(report, minimum_signals=None, records=None, config=SCREENING_CONFIG):
    """Summarize repeated signals within a processed period without cause attribution.

    When `records` (the period's collection records) is given, a society/category group
    is reported only if its signal count is improbable under chance: a one-sided binomial
    test against the expected per-record false-alarm rate, at config.recurring_alpha.
    Without `records` only the minimum count applies (legacy behaviour).
    """
    minimum_signals = config.recurring_min_signals if minimum_signals is None else minimum_signals
    if report.empty:
        return []
    grouped = (
        report.groupby(["facility", "dcs", "society_name", "diagnosis"], dropna=False)
        .agg(
            screening_signal_count=("date", "size"),
            first_signal_date=("date", "min"),
            last_signal_date=("date", "max"),
            highest_priority=(
                "confidence",
                lambda values: next(
                    (priority for priority in ("RESAMPLE", "REVIEW", "MONITOR") if priority in set(values)),
                    "MONITOR",
                ),
            ),
        )
        .reset_index()
    )
    repeated = grouped[grouped["screening_signal_count"] >= minimum_signals].copy()
    if records is not None and len(repeated):
        counts = records.groupby(["facility", "dcs"]).size().rename("records_in_period").reset_index()
        repeated = repeated.merge(counts, on=["facility", "dcs"], how="left")
        repeated["records_in_period"] = repeated["records_in_period"].fillna(repeated["screening_signal_count"]).astype(int)
        repeated["chance_probability"] = [
            binomial_tail(int(k), int(n), config.expected_false_alarm_rate)
            for k, n in zip(repeated["screening_signal_count"], repeated["records_in_period"])
        ]
        repeated = repeated[repeated["chance_probability"] < config.recurring_alpha].copy()
    if repeated.empty:
        return []
    repeated["indicator"] = "RECURRING_SCREENING_PATTERN"
    repeated["interpretation"] = (
        "Repeat source-integrity checks and controlled resampling; confirmation is required before any causal conclusion."
    )
    return repeated.sort_values(["screening_signal_count", "facility", "dcs"], ascending=[False, True, True]).to_dict("records")


def analyze_month(
    month_df, historical_month_stats=None, source_name="", milk_classes=None, config=SCREENING_CONFIG,
    solids_provenance=None,
):
    """Screen one reporting month.

    `milk_classes` optionally maps dcs (or (facility, dcs)) to cow/mixed/buffalo; a
    `milk_class` column on month_df works too. Unsupplied classes are inferred from
    each society's baseline fat and CLR. `solids_provenance` (or a `solids_provenance` column) says
    which of SNF/CLR is derived (`snf_derived`, `clr_derived`, `independent`); the default is the
    configured assumption.
    """
    historical_month_stats = historical_month_stats if historical_month_stats is not None else pd.DataFrame()
    month_stats = compute_society_month_stats(month_df, source_name=source_name)
    baselines = build_baselines_from_month_stats(historical_month_stats, month_df["file_year"].iloc[0], month_df["file_month"].iloc[0])
    prepared = prepare_records(month_df, baselines, milk_classes, solids_provenance, config)
    flagged = apply_rules(month_df, baselines, milk_classes=milk_classes, config=config, prepared=prepared)
    if len(flagged):
        flagged = annotate_flag_context(flagged, month_df, config=config, prepared=prepared)
        diagnoses = flagged.apply(diagnose, axis=1, result_type="expand")
        diagnoses.columns = ["diagnosis", "confidence", "case"]
        flagged = pd.concat([flagged, diagnoses], axis=1)
        flagged["explanation"] = flagged.apply(lambda row: explain(row, row["diagnosis"]), axis=1)
        flagged = apply_confidence_adjustments(flagged)
    else:
        flagged = _empty_flagged_frame()
    report = flagged.copy()  # nothing is suppressed: shared patterns are reported as cases alongside
    shared_cases = build_shared_event_cases(flagged, month_df, config=config, prepared=prepared)
    daily = build_daily_summary(flagged, month_df)
    severity = build_severity(report)
    # Mode reflects baseline eligibility, not whether anything was flagged.
    screenable = has_screenable_baseline(month_df, baselines)
    mode = "detection" if screenable else "seed_only"
    classes = resolve_milk_classes(month_df, baselines, milk_classes, config) if screenable else {}
    bundle = build_analysis_bundle(
        month_df, month_stats, historical_month_stats, baselines, flagged, report, daily, severity,
        source_name=source_name, mode=mode, shared_cases=shared_cases, milk_classes=classes, config=config,
        screened_societies=len(classes), solids_provenance=prepared["provenance"] if screenable else {},
    )
    month_summaries = build_month_summaries(month_df, flagged, report, mode=mode)
    month_summaries["shared_event_cases"] = int(len(shared_cases))
    audit_trail = build_audit_trail(month_df, flagged, report, mode=mode, shared_cases=shared_cases)
    return {
        "month_df": month_df,
        "month_stats": month_stats,
        "baselines": baselines,
        "flagged": flagged,
        "report": report,
        "shared_event_cases": shared_cases,
        "daily_summary": daily,
        "severity": severity,
        "month_summaries": month_summaries,
        "audit_trail": audit_trail,
        "report_bundle": bundle,
        "mode": mode,
    }


def _concat_run_frames(runs, key):
    frames = [run[key] for run in runs if key in run and len(run[key])]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _sqlite_ready(frame):
    """Encode structured values that SQLite drivers cannot bind directly."""
    ready = frame.copy()
    for column in ready.columns:
        if ready[column].map(lambda value: isinstance(value, (dict, list))).any():
            ready[column] = ready[column].map(
                lambda value: json.dumps(_jsonable(value)) if isinstance(value, (dict, list)) else value
            )
    return ready


def _read_sqlite_table(connection, table_name):
    try:
        return pd.read_sql_query(f"SELECT * FROM {table_name}", connection)
    except (pd.errors.DatabaseError, sqlite3.OperationalError):
        return pd.DataFrame()


def _merge_derived_rows(existing, new, keys, preserve_existing=False):
    """Merge derived state deterministically instead of discarding prior periods."""
    if existing.empty:
        return new.copy()
    if new.empty:
        return existing.copy()
    combined = pd.concat([new, existing] if preserve_existing else [existing, new], ignore_index=True)
    available_keys = [key for key in keys if key in combined.columns]
    return combined.drop_duplicates(subset=available_keys, keep="last").reset_index(drop=True)


def _review_case_rows(report, shared_cases=None):
    """Create neutral, stable review cases; screening results never imply cause.

    Society cases come from the individual report. Shared-event cases (FACILITY and ROUTE
    scope) come from events suppressed out of that report so coordinated patterns still
    reach a reviewer.
    """
    rows = []
    for _, row in report.iterrows():
        identity = "|".join(
            str(row.get(key, ""))
            for key in ("facility", "serial_no", "dcs", "date", "shift", "file_year", "file_month", "diagnosis")
        )
        rows.append(
            {
                "case_id": hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20],
                "facility": row["facility"],
                "dcs": row["dcs"],
                "society_name": row["society_name"],
                "file_year": row["file_year"],
                "file_month": row["file_month"],
                "screening_date": row["date"],
                "shift": row["shift"],
                "screening_category": row["diagnosis"],
                "priority": row["confidence"],
                "status": "OPEN",
                "recommended_next_step": "Review source integrity and collect a controlled resample before confirmation.",
                "disposition": None,
                "confirmation_reference": None,
                "case_scope": "SOCIETY",
                "vehicle": row.get("vehicle"),
                "societies_affected": 1,
                "pct_flagged": None,
            }
        )
    if shared_cases is not None and len(shared_cases):
        for _, row in shared_cases.iterrows():
            scope_label = "facility-wide" if row["case_scope"] == "FACILITY" else f"vehicle {row['vehicle']}"
            rows.append(
                {
                    "case_id": row["case_id"],
                    "facility": row["facility"],
                    "dcs": None,
                    "society_name": f"({scope_label}: {int(row['societies_affected'])} societies)",
                    "file_year": row["file_year"],
                    "file_month": row["file_month"],
                    "screening_date": row["screening_date"],
                    "shift": row["shift"],
                    "screening_category": row["screening_category"],
                    "priority": row["priority"],
                    "status": "OPEN",
                    "recommended_next_step": row["recommended_next_step"],
                    "disposition": None,
                    "confirmation_reference": None,
                    "case_scope": row["case_scope"],
                    "vehicle": row["vehicle"],
                    "societies_affected": int(row["societies_affected"]),
                    "pct_flagged": float(row["pct_flagged"]),
                }
            )
    return pd.DataFrame(rows, columns=REVIEW_CASE_COLUMNS).drop_duplicates(subset=["case_id"]).reset_index(drop=True)


def _completed_period_keys(report_bundles):
    if report_bundles.empty:
        return set()
    required = {"facility", "file_year", "file_month"}
    if not required.issubset(report_bundles.columns):
        return set()
    return {
        (str(row.facility), int(row.file_year), int(row.file_month))
        for row in report_bundles[list(required)].dropna().itertuples(index=False)
    }


def _legacy_all_periods(report_bundles):
    if report_bundles.empty:
        return set()
    required = {"facility", "file_year", "file_month"}
    if not required.issubset(report_bundles.columns):
        return set()
    legacy = report_bundles[report_bundles["facility"].eq("ALL")]
    return {(int(row.file_year), int(row.file_month)) for row in legacy.dropna().itertuples(index=False)}


def run_pipeline(source_dir=SRC, db_path=DB, output_dir=ROOT):
    """Analyze each reporting month in order and persist derived results.

    A target month can use only monthly statistics created by earlier periods.
    Grouping all input files before analysis would leak period identity and leave
    the local CLI permanently without an eligible historical baseline.
    """
    del output_dir  # Reserved for a future local report-output adapter.
    records = load_all(source_dir)
    records = records.sort_values(["file_year", "file_month", "facility", "date"]).reset_index(drop=True)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as connection:
        existing = {
            "month_stats": _read_sqlite_table(connection, "society_month_stats"),
            "baselines": _read_sqlite_table(connection, "society_baselines"),
            "flagged": _read_sqlite_table(connection, "flagged_anomalies"),
            "daily_summary": _read_sqlite_table(connection, "daily_summary"),
            "severity": _read_sqlite_table(connection, "severity"),
            "month_summaries": _read_sqlite_table(connection, "month_summaries"),
            "audit_trail": _read_sqlite_table(connection, "audit_trail"),
            "report_bundles": _read_sqlite_table(connection, "report_bundles"),
            "review_cases": _read_sqlite_table(connection, "review_cases"),
        }
    historical_month_stats = existing["month_stats"].copy()
    completed_periods = _completed_period_keys(existing["report_bundles"])
    legacy_all_periods = _legacy_all_periods(existing["report_bundles"])
    runs = []
    skipped_periods = []

    for (year, month, facility), month_df in records.groupby(["file_year", "file_month", "facility"], sort=True):
        period_key = (str(facility), int(year), int(month))
        if period_key in completed_periods or (int(year), int(month)) in legacy_all_periods:
            skipped_periods.append(period_key)
            continue
        result = analyze_month(
            month_df.reset_index(drop=True),
            historical_month_stats=historical_month_stats,
            source_name=str(source_dir),
        )
        runs.append(result)
        historical_month_stats = pd.concat(
            [historical_month_stats, result["month_stats"]],
            ignore_index=True,
        )

    for result in runs:
        identity = result["report_bundle"]["file_identity"]
        result["audit_trail"] = result["audit_trail"].assign(
            facility=identity["facility"],
            file_year=identity["file_year"],
            file_month=identity["file_month"],
        )

    if not runs:
        raise ValueError("No new reporting periods were available; existing periods were left unchanged.")

    aggregated = {
        key: _concat_run_frames(runs, key)
        for key in [
            "month_stats",
            "baselines",
            "flagged",
            "report",
            "daily_summary",
            "severity",
            "month_summaries",
            "audit_trail",
            "shared_event_cases",
        ]
    }
    bundle_rows = [
        {
            "facility": run["report_bundle"]["file_identity"]["facility"],
            "file_year": run["report_bundle"]["file_identity"]["file_year"],
            "file_month": run["report_bundle"]["file_identity"]["file_month"],
            "bundle_json": json.dumps(run["report_bundle"]),
        }
        for run in runs
    ]

    table_keys = {
        "month_stats": ["facility", "dcs", "file_year", "file_month"],
        "baselines": ["facility", "dcs", "season", "file_year", "file_month"],
        "flagged": ["facility", "serial_no", "dcs", "date", "shift", "file_year", "file_month", "diagnosis"],
        "daily_summary": ["facility", "date", "shift"],
        "severity": ["facility", "dcs", "file_year", "file_month"],
        "month_summaries": ["facility", "file_year", "file_month"],
    }
    persisted = {
        key: _merge_derived_rows(existing[key], aggregated[key], table_keys[key])
        for key in table_keys
    }
    persisted["audit_trail"] = pd.concat([existing["audit_trail"], aggregated["audit_trail"]], ignore_index=True)
    persisted["report_bundles"] = _merge_derived_rows(
        existing["report_bundles"],
        pd.DataFrame(bundle_rows),
        ["facility", "file_year", "file_month"],
    )
    new_cases = _review_case_rows(aggregated["report"], aggregated["shared_event_cases"])
    persisted["review_cases"] = _merge_derived_rows(
        existing["review_cases"], new_cases, ["case_id"], preserve_existing=True
    )
    with closing(sqlite3.connect(db_path)) as connection:
        with connection:
            table_map = {
                "month_stats": "society_month_stats",
                "baselines": "society_baselines",
                "flagged": "flagged_anomalies",
                "daily_summary": "daily_summary",
                "severity": "severity",
                "month_summaries": "month_summaries",
                "audit_trail": "audit_trail",
            }
            for key, table_name in table_map.items():
                if len(persisted[key]):
                    _sqlite_ready(persisted[key]).to_sql(table_name, connection, if_exists="replace", index=False)
            _sqlite_ready(persisted["report_bundles"]).to_sql("report_bundles", connection, if_exists="replace", index=False)
            _sqlite_ready(persisted["review_cases"]).to_sql("review_cases", connection, if_exists="replace", index=False)

    latest = {**runs[-1], **aggregated}
    latest["runs"] = runs
    latest["report_bundles"] = [run["report_bundle"] for run in runs]
    latest["records_processed"] = int(len(records))
    latest["skipped_periods"] = ["%s:%04d-%02d" % key for key in skipped_periods]
    return latest


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run milk quality screening on local files.")
    parser.add_argument("--source-dir", default=str(SRC), help="Directory containing .xls files")
    parser.add_argument("--db", default=str(DB), help="SQLite database path")
    args = parser.parse_args(argv)
    result = run_pipeline(Path(args.source_dir), Path(args.db))
    print(
        json.dumps(
            {
                "periods_processed": len(result["runs"]),
                "records_processed": result["records_processed"],
                "latest_period": {
                    "facility": result["report_bundle"]["file_identity"]["facility"],
                    "file_month": result["report_bundle"]["file_identity"]["file_month"],
                    "file_year": result["report_bundle"]["file_identity"]["file_year"],
                    "mode": result["mode"],
                },
            },
            indent=2,
        )
    )


def validation_main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a milk collection workbook before screening.")
    parser.add_argument("workbook", help="Path to one .xls or .xlsx workbook")
    parser.add_argument("--output", help="Optional path for the JSON validation report")
    parser.add_argument("--preview-rows", type=int, default=20, help="Accepted and rejected rows to preview")
    args = parser.parse_args(argv)
    report = inspect_workbook(Path(args.workbook), preview_rows=args.preview_rows)
    serialized = json.dumps(report, indent=2)
    if args.output:
        Path(args.output).write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    if report["rejected_rows"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
