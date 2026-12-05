import pandas as pd
import pytest

from farmer_screening.loader import SchemaError, fill_missing_clr, load_records, validate_frame

GOOD = {
    "society_id": ["S1", "S1", "S1"],
    "farmer_id": ["A", "A", "B"],
    "date": ["01-11-2025", "01/11/2025", "2025-11-01"],
    "shift": ["M", "Evening", "morning"],
    "quantity_l": ["5.5", "4", "7"],
    "fat_pct": ["4.2", "4.4", "6.9"],
    "snf_pct": ["8.5", "8.4", "9.2"],
}


def frame(**overrides):
    data = {k: list(v) for k, v in GOOD.items()}
    for k, v in overrides.items():
        data[k] = v
    return pd.DataFrame(data)


def test_valid_rows_are_canonicalised():
    res = validate_frame(frame())
    assert res.report["rows_accepted"] == 3 and res.report["rows_rejected"] == 0
    assert list(res.records["shift"]) == ["M", "E", "M"] or set(res.records["shift"]) == {"M", "E"}
    assert res.records["date"].nunique() == 1  # dd-mm-yyyy, dd/mm/yyyy and ISO agree
    assert {"clr", "milk_type", "analyser_id"} <= set(res.records.columns)


def test_row_level_rejection_reasons():
    df = frame(
        shift=["X", "M", "M"],
        fat_pct=["4.2", "45", "abc"],
        date=["01-11-2025", "not a date", "01-11-2025"],
    )
    res = validate_frame(df)
    assert res.report["rows_accepted"] == 0
    reasons = dict(zip(res.rejected["source_row"], res.rejected["rejection_reasons"]))
    assert "shift must be M/E" in reasons[1]
    assert "fat_pct outside plausible range" in reasons[2] and "date missing or unparseable" in reasons[2]
    assert "fat_pct not numeric" in reasons[3]


def test_duplicate_key_keeps_first():
    df = pd.concat([frame().iloc[[0]], frame().iloc[[0]]], ignore_index=True)
    res = validate_frame(df)
    assert len(res.records) == 1
    assert "duplicate" in res.rejected["rejection_reasons"].iloc[0]


def test_missing_required_column_is_a_schema_error():
    with pytest.raises(SchemaError, match="snf_pct"):
        validate_frame(frame().drop(columns=["snf_pct"]))


def test_aliases_optional_columns_and_milk_type():
    df = frame().rename(
        columns={"society_id": "DCS", "farmer_id": "Member ID", "quantity_l": "Qty", "fat_pct": "Fat %"}
    )
    df["CLR"] = ["28.0", "", "29.5"]
    df["Milk Type"] = ["COW", "cow", "BUF"]
    res = validate_frame(df)
    assert res.report["rows_accepted"] == 3
    assert res.records["clr"].isna().sum() == 1
    assert set(res.records["milk_type"]) == {"cow", "buffalo"}
    filled = fill_missing_clr(res.records)
    assert filled["clr"].notna().all() and filled["clr_estimated"].sum() == 1


def test_csv_and_excel_files(tmp_path):
    csv = tmp_path / "x.csv"
    frame().to_csv(csv, index=False)
    assert load_records(csv).report["rows_accepted"] == 3
    xlsx = tmp_path / "x.xlsx"
    frame().to_excel(xlsx, index=False)
    assert load_records(xlsx).report["rows_accepted"] == 3
    with pytest.raises(SchemaError):
        load_records(tmp_path / "x.json")
