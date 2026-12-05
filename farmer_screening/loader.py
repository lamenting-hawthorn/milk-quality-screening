"""CSV/Excel loader with schema validation and row-level rejection reasons.

Invalid rows are never dropped silently: every rejected row is returned with the
original row number and the reasons it failed, mirroring the validation habits of
the monthly workbook pipeline.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from farmer_screening.schema import (
    CANONICAL_COLUMNS,
    KEY_COLUMNS,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    VALUE_RANGES,
    clr_from,
)

COLUMN_ALIASES = {
    "society_id": ["society_id", "society", "dcs", "dcs_id", "dcs_no", "society_code"],
    "farmer_id": ["farmer_id", "farmer", "member_id", "member_code", "pourer_id", "farmer_code", "member"],
    "date": ["date", "collection_date", "dt"],
    "shift": ["shift", "session"],
    "quantity_l": ["quantity_l", "quantity", "qty", "qty_l", "milk_qty", "volume_l", "litres", "liters"],
    "fat_pct": ["fat_pct", "fat", "fat_percent", "fat_"],
    "snf_pct": ["snf_pct", "snf", "snf_percent", "snf_"],
    "clr": ["clr", "lr", "corrected_lactometer_reading"],
    "milk_type": ["milk_type", "type", "milk", "animal", "species"],
    "analyser_id": ["analyser_id", "analyzer_id", "analyser", "analyzer", "amcu_id", "amcu", "machine_id"],
}
SHIFT_MAP = {
    "m": "M", "morning": "M", "am": "M", "mor": "M", "1": "M",
    "e": "E", "evening": "E", "pm": "E", "eve": "E", "2": "E",
}  # fmt: skip
MILK_TYPE_MAP = {
    "cow": "cow", "c": "cow", "cattle": "cow", "buffalo": "buffalo", "b": "buffalo", "buf": "buffalo",
    "mixed": "mixed", "m": "mixed", "mix": "mixed", "cb": "mixed", "c+b": "mixed",
}  # fmt: skip


class SchemaError(ValueError):
    """The file cannot be interpreted at all (missing required columns, unreadable)."""


@dataclass
class LoadResult:
    records: pd.DataFrame
    rejected: pd.DataFrame
    report: dict = field(default_factory=dict)


def _norm(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def read_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        if suffix in {".csv", ".txt"}:
            return pd.read_csv(path, dtype=str, keep_default_na=False)
        if suffix in {".xlsx", ".xlsm", ".xls"}:
            return pd.read_excel(path, dtype=str, keep_default_na=False)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        raise SchemaError(f"cannot read {path.name}: {exc}") from exc
    raise SchemaError(f"unsupported file type {suffix!r}; use .csv, .xlsx or .xls")


def map_columns(columns) -> dict[str, str]:
    """Return {canonical_name: source_column}. Raises SchemaError if required ones are missing."""
    by_norm = {_norm(c): c for c in columns}
    mapping = {}
    for canon, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in by_norm:
                mapping[canon] = by_norm[alias]
                break
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping]
    if missing:
        raise SchemaError(f"missing required columns: {', '.join(missing)}; found: {', '.join(map(str, columns))}")
    return mapping


def _parse_dates(series: pd.Series) -> pd.Series:
    text = series.astype(str).str.strip()
    iso = text.str.match(r"^\d{4}-\d{2}-\d{2}")
    out = pd.to_datetime(text.where(iso), format="ISO8601", errors="coerce")
    # Indian reports are day-first (dd-mm-yyyy, dd/mm/yyyy); never guess month-first.
    out = out.fillna(pd.to_datetime(text.where(~iso), dayfirst=True, errors="coerce", format="mixed"))
    return out.dt.normalize()


def validate_frame(raw: pd.DataFrame) -> LoadResult:
    """Validate an already-read table. Row numbers are 1-based data rows (header excluded)."""
    mapping = map_columns(raw.columns)
    df = pd.DataFrame({canon: raw[src] for canon, src in mapping.items()})
    df.insert(0, "source_row", np.arange(1, len(df) + 1))
    reasons: list[list[str]] = [[] for _ in range(len(df))]

    def flag(mask: pd.Series, message: str) -> None:
        for i in np.flatnonzero(mask.to_numpy()):
            reasons[i].append(message)

    for col in ("society_id", "farmer_id"):
        df[col] = df[col].astype(str).str.strip()
        flag(df[col].eq("") | df[col].str.lower().isin(["nan", "none", "null"]), f"{col} missing")

    df["date"] = _parse_dates(df["date"])
    flag(df["date"].isna(), "date missing or unparseable")

    shift_key = df["shift"].astype(str).str.strip().str.lower()
    df["shift"] = shift_key.map(SHIFT_MAP)
    flag(df["shift"].isna(), "shift must be M/E (morning/evening)")

    for col in ("quantity_l", "fat_pct", "snf_pct", "clr"):
        if col not in df:
            continue
        text = df[col].astype(str).str.strip()
        blank = text.eq("") | text.str.lower().isin(["nan", "none", "null", "-"])
        values = pd.to_numeric(text.where(~blank), errors="coerce")
        optional = col in OPTIONAL_COLUMNS
        if not optional:
            flag(blank, f"{col} missing")
        flag(~blank & values.isna(), f"{col} not numeric")
        lo, hi = VALUE_RANGES[col]
        bad = values.notna() & ((values <= lo) if col == "quantity_l" else (values < lo)) | (values > hi)
        flag(bad.fillna(False), f"{col} outside plausible range {lo}-{hi}")
        df[col] = values

    if "milk_type" in df:
        key = df["milk_type"].astype(str).str.strip().str.lower()
        blank = key.eq("") | key.isin(["nan", "none", "null"])
        mapped = key.map(MILK_TYPE_MAP)
        flag(~blank & mapped.isna(), "milk_type must be cow/buffalo/mixed")
        df["milk_type"] = mapped
    if "analyser_id" in df:
        analyser = df["analyser_id"].astype(str).str.strip()
        df["analyser_id"] = analyser.where(~analyser.str.lower().isin(["", "nan", "none", "null"]))

    # Duplicate keys: keep the first occurrence among otherwise valid rows.
    ok_so_far = pd.Series([not r for r in reasons], index=df.index)
    dup = df[ok_so_far].duplicated(subset=KEY_COLUMNS, keep="first")
    flag(dup.reindex(df.index, fill_value=False), "duplicate society/farmer/date/shift (first kept)")

    reason_text = pd.Series(["; ".join(r) for r in reasons], index=df.index)
    bad_rows = reason_text.ne("")
    for col in OPTIONAL_COLUMNS:
        if col not in df:
            df[col] = np.nan if col == "clr" else None
    good = df.loc[~bad_rows, ["source_row"] + CANONICAL_COLUMNS].reset_index(drop=True)
    rejected = raw.loc[bad_rows].copy()
    rejected.insert(0, "source_row", df.loc[bad_rows, "source_row"].to_numpy())
    rejected["rejection_reasons"] = reason_text[bad_rows].to_numpy()
    rejected = rejected.reset_index(drop=True)

    good = good.sort_values(["society_id", "date", "farmer_id", "shift"]).reset_index(drop=True)
    report = {
        "rows_read": int(len(raw)),
        "rows_accepted": int(len(good)),
        "rows_rejected": int(len(rejected)),
        "rejection_reason_counts": _count_reasons(reason_text[bad_rows]),
        "optional_columns_present": [c for c in OPTIONAL_COLUMNS if c in mapping],
        "clr_missing_share": float(good["clr"].isna().mean()) if len(good) else None,
        "societies": int(good["society_id"].nunique()),
        "farmers": int(good.groupby("society_id")["farmer_id"].nunique().sum()) if len(good) else 0,
        "date_min": str(good["date"].min().date()) if len(good) else None,
        "date_max": str(good["date"].max().date()) if len(good) else None,
    }
    return LoadResult(good, rejected, report)


def _count_reasons(reason_text: pd.Series) -> dict[str, int]:
    counts: dict[str, int] = {}
    for text in reason_text:
        for reason in text.split("; "):
            counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


def load_records(path: str | Path) -> LoadResult:
    """Read a CSV/Excel file and validate it. Raises SchemaError for unusable files."""
    return validate_frame(read_table(path))


def fill_missing_clr(records: pd.DataFrame) -> pd.DataFrame:
    """Estimate CLR from SNF and fat where the analyser did not report it.

    The estimate is derived, not measured; the engine never treats it as
    independent evidence.
    """
    out = records.copy()
    missing = out["clr"].isna()
    out["clr_estimated"] = missing
    out.loc[missing, "clr"] = clr_from(out.loc[missing, "snf_pct"], out.loc[missing, "fat_pct"])
    return out
