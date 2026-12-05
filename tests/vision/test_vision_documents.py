from datetime import date

import pytest

from vision import VisionConfig, classify_document, extract_document
from vision.backends import FakeBackend
from vision.barcode import CodeHit
from vision.documents.label import extract_label
from vision.types import OCRLine, OCRResult

TODAY = date(2026, 11, 20)
SLIP = ["DEMO SOCIETY", "DATE: 12/11/2026   SHIFT: M", "FARMER ID: 0123", "QTY(L): 12.50", "FAT %: 4.2", "SNF %: 8.60",
        "CLR: 28.4", "RATE: 38.50", "AMOUNT: 481.25"]


def run(doc_type, texts, cfg=None, conf=0.95):
    be = FakeBackend(texts, confidence=conf)
    return extract_document(b"img", doc_type, be, cfg, TODAY)


def vals(res):
    return {k: f.value for k, f in res.fields.items()}


# ---------------------------------------------------------------- receipt
def test_receipt_reads_every_field():
    r = run("receipt", SLIP)
    assert vals(r) == {"farmer_id": "0123", "date": "2026-11-12", "shift": "AM", "quantity_l": 12.5, "fat_pct": 4.2,
                       "snf_pct": 8.6, "clr": 28.4, "rate_inr_per_l": 38.5, "amount_inr": 481.25}
    assert all(f.status == "ok" for f in r.fields.values())
    assert r.requires_confirmation and r.to_dict()["status"] == "proposed"


def test_receipt_screen_layout_with_two_fields_per_line_and_garbled_label():
    r = run("receipt", ["DATE 12/11/2026  SHIFT E", "CODE 0123  QTY 12.50", "FAT 4.2  SNF 8.60", "CLR 28.4  RATE 38.50",
                        "AM0UNT 481.25"])
    assert vals(r)["farmer_id"] == "0123" and vals(r)["amount_inr"] == 481.25 and vals(r)["shift"] == "PM"
    assert vals(r)["fat_pct"] == 4.2 and vals(r)["snf_pct"] == 8.6


def test_receipt_missing_fields_are_none_never_guessed():
    r = run("receipt", ["FARMER ID: 0123", "FAT %: 4.2"])
    assert r.fields["snf_pct"].value is None and r.fields["snf_pct"].status == "missing"
    assert r.fields["quantity_l"].issues == ["not_found"]
    assert {"snf_pct", "quantity_l", "date"} <= set(r.review_fields())


@pytest.mark.parametrize("name,text,rng", [("fat_pct", "FAT %: 11.5", "2"), ("fat_pct", "FAT %: 1.2", "2"),
                                           ("snf_pct", "SNF %: 6.2", "7"), ("snf_pct", "SNF %: 11.0", "7"),
                                           ("clr", "CLR: 40", "20"), ("clr", "CLR: 12", "20")])
def test_implausible_values_are_kept_as_read_but_flagged(name, text, rng):
    base = [t for t in SLIP if not t.startswith(text.split(":")[0])]
    r = run("receipt", base + [text])
    f = r.fields[name]
    assert f.status == "review" and any(i.startswith("implausible") for i in f.issues)
    assert f.value is not None  # what the photo says is preserved, not 'corrected'


def test_missing_decimal_point_is_hinted_not_fixed():
    r = run("receipt", [t if "FAT" not in t else "FAT %: 42" for t in SLIP])
    f = r.fields["fat_pct"]
    assert f.value == 42.0 and "possible_missing_decimal_point" in f.issues and f.status == "review"


def test_low_confidence_field_needs_review_even_if_plausible():
    be = FakeBackend([(t, 0.4 if "FAT" in t else 0.95) for t in SLIP])
    r = extract_document(b"x", "receipt", be, today=TODAY)
    assert r.fields["fat_pct"].value == 4.2 and r.fields["fat_pct"].status == "review"
    assert "low_confidence" in r.fields["fat_pct"].issues
    assert r.fields["snf_pct"].status == "ok"


def test_ranges_and_thresholds_are_configurable():
    cfg = VisionConfig.from_dict({"ranges": {"fat_pct": [3.0, 5.0]}, "min_confidence": 0.99})
    r = run("receipt", SLIP, cfg)
    assert r.fields["fat_pct"].status == "review" and "low_confidence" in r.fields["fat_pct"].issues  # .95 < .99
    cfg2 = VisionConfig.from_dict({"ranges": {"fat_pct": [4.5, 5.0]}})
    r2 = run("receipt", SLIP, cfg2)
    assert any(i.startswith("implausible: outside 4.5..5") for i in r2.fields["fat_pct"].issues)


def test_backend_specific_threshold_applies():
    be = FakeBackend(SLIP, confidence=0.6)
    be.name = "rapidocr"  # default threshold 0.70 for this backend
    assert extract_document(b"x", "receipt", be, today=TODAY).fields["fat_pct"].status == "review"
    be.name = "mirage"  # default threshold 0.50
    assert extract_document(b"x", "receipt", be, today=TODAY).fields["fat_pct"].status == "ok"


def test_amount_cross_check_flags_all_three_values():
    r = run("receipt", [t if "AMOUNT" not in t else "AMOUNT: 600.00" for t in SLIP])
    assert r.warnings and all(any("amount_mismatch" in i for i in r.fields[k].issues)
                              for k in ("quantity_l", "rate_inr_per_l", "amount_inr"))
    assert r.fields["amount_inr"].status == "review"


def test_future_date_is_flagged():
    r = run("receipt", [t.replace("12/11/2026", "12/12/2026") for t in SLIP])
    assert "date_in_future" in r.fields["date"].issues and r.fields["date"].status == "review"


def test_receipt_summary_and_serialisation():
    d = run("receipt", SLIP).to_dict()
    assert d["summary"]["ok"] == 9 and d["summary"]["needs_review"] is False
    assert d["proposed"]["farmer_id"] == "0123" and d["schema_version"] == "vision-extract-v1"
    assert "accredited laboratory" in d["disclaimer"]


# ---------------------------------------------------------------- register
def reg_lines(rows, header=True):
    out = ["SOCIETY COLLECTION REGISTER", "DATE: 17/11/2026 SHIFT: EVENING"]
    if header:
        out.append("SR FARMER ID QTY (L) FAT SNF")
    return out + rows


def cells_backend(rows, header=True):
    """One OCR box per cell at fixed columns, like a table read cell by cell."""
    cols = [60, 190, 400, 560, 700]
    lines = [OCRLine("SOCIETY COLLECTION REGISTER", (30, 20, 500, 50), 0.95),
             OCRLine("DATE: 17/11/2026 SHIFT: EVENING", (30, 60, 500, 90), 0.95)]
    if header:
        for x, h in zip(cols, ["SR", "FARMER ID", "QTY (L)", "FAT", "SNF"]):
            lines.append(OCRLine(h, (x, 120, x + 10 * len(h), 150), 0.9))
    for i, r in enumerate(rows):
        for x, v in zip(cols, r):
            lines.append(OCRLine(v, (x, 180 + 58 * i, x + 14 * len(v), 214 + 58 * i), 0.9))
    return FakeBackend(lines=lines)


def test_register_rows_by_header_columns_and_serial_column_dropped():
    be = cells_backend([("1", "284", "8.2", "5.3", "9.1"), ("2", "085", "28.4", "7.2", "8.9")])
    r = extract_document(b"x", "register", be, today=TODAY)
    assert r.fields["date"].value == "2026-11-17" and r.fields["shift"].value == "PM"
    assert r.proposed()["rows"] == [{"farmer_id": "284", "quantity_l": 8.2, "fat_pct": 5.3, "snf_pct": 9.1},
                                    {"farmer_id": "085", "quantity_l": 28.4, "fat_pct": 7.2, "snf_pct": 8.9}]
    assert r.meta["header_detected"] is True


def test_register_without_header_uses_positional_columns():
    r = extract_document(b"x", "register", FakeBackend(reg_lines(["1 284 8.2 5.3 9.1", "2 085 28.4 7.2 8.9"], header=False)),
                         today=TODAY)
    assert [row["farmer_id"].value for row in r.rows] == ["284", "085"]
    assert r.rows[1]["fat_pct"].value == 7.2


def test_register_flags_missing_cell_implausible_value_and_duplicate_farmer():
    be = cells_backend([("1", "284", "8.2", "5.3", "9.1"), ("2", "284", "12.0", "5.1", "3.2"), ("3", "085", "9.0", "5.0")])
    r = extract_document(b"x", "register", be, today=TODAY)
    assert any("284 appears 2 times" in w for w in r.warnings)
    assert r.rows[1]["snf_pct"].status == "review" and r.rows[1]["farmer_id"].status == "review"
    assert r.rows[2]["snf_pct"].value is None  # short row: missing, not invented
    assert "rows[2].snf_pct" in r.review_fields()


def test_register_with_no_rows_warns():
    r = extract_document(b"x", "register", FakeBackend(["SOCIETY REGISTER", "nothing here"]), today=TODAY)
    assert r.rows == [] and r.warnings


# ---------------------------------------------------------------- lab result
LAB = ["DEMO LAB - TEST REPORT", "Sample ID: S-0300", "Reported date: 08/11/2026",
       "Urea 22.5 mg/100mL Colorimetric (DMAB)", "Anionic detergent 3.5 mg/L Methylene blue", "Starch Negative Iodine test",
       "Added water (freezing point) 11.1 % Cryoscope"]


def test_lab_result_rows_inherit_header_sample_and_date():
    r = run("lab_result", LAB)
    assert r.fields["sample_id"].value == "S-0300" and r.fields["date"].value == "2026-11-08"
    rows = r.proposed()["rows"]
    assert rows[0] == {"sample_id": "S-0300", "test": "Urea", "result": 22.5, "unit": "mg/100mL",
                       "method": "Colorimetric (DMAB)", "date": "2026-11-08"}
    assert rows[2]["result"] == "negative" and rows[2]["unit"] is None
    assert rows[3]["unit"] == "%" and rows[3]["result"] == 11.1
    assert len(rows) == 4
    for row in r.rows:  # everything verifiable is ok; free-text method is a transcription and always needs a look
        assert all(f.status == "ok" for k, f in row.items() if k != "method" and f.value is not None)
        assert row["method"].status == "review" and "free_text_unverified" in row["method"].issues


def test_lab_result_less_than_qualifier_and_missing_unit_flagged():
    r = run("lab_result", ["Sample ID: S-0001", "Urea <5 mg/100mL Colorimetric", "Sucrose 0.6 Resorcinol"])
    assert "qualifier_less_than" in r.rows[0]["result"].issues and r.rows[0]["result"].status == "review"
    assert "numeric_result_without_unit" in r.rows[1]["unit"].issues


def test_lab_sample_id_must_match_pattern_else_review():
    r = run("lab_result", ["Sample ID: AB-12345678", "Urea 5 mg/100mL x"], VisionConfig(sample_id_pattern=r"^S-\d{4}$"))
    assert r.fields["sample_id"].status == "review" and "format_mismatch" in r.fields["sample_id"].issues


# ---------------------------------------------------------------- label + classify
def ocr(texts):
    return OCRResult([OCRLine(t, (0, 10 * i, 100, 10 * i + 9), 0.9) for i, t in enumerate(texts)], 100, 100, "fake")


def test_label_barcode_is_trusted_and_text_mismatch_is_flagged():
    cfg = VisionConfig()
    code = CodeHit("S-0123", "Code128", (0, 0, 10, 10))
    ok = extract_label(ocr(["S-0123"]), [code], cfg)
    assert ok.fields["sample_id"].value == "S-0123" and ok.fields["sample_id"].status == "ok"
    assert ok.meta["barcode_and_text_agree"] is True
    bad = extract_label(ocr(["S-0132"]), [code], cfg)
    assert bad.fields["sample_id"].status == "review" and bad.warnings
    assert any("barcode_text_mismatch" in i for i in bad.fields["sample_id"].issues)


def test_label_text_only_always_needs_a_person_and_no_code_is_missing():
    cfg = VisionConfig()
    t = extract_label(ocr(["NOT FOR CONSUMPTION", "S-0123"]), [], cfg)
    assert t.fields["sample_id"].value == "S-0123" and "read_from_printed_text_only" in t.fields["sample_id"].issues
    assert t.fields["sample_id"].status == "review"
    assert extract_label(ocr(["hello"]), [], cfg).fields["sample_id"].status == "missing"
    odd = extract_label(None, [CodeHit("https://x.example/q", "QRCode", (0, 0, 1, 1))], cfg)
    assert odd.fields["sample_id"].value is None and odd.warnings


def test_classify_document():
    assert classify_document(ocr(SLIP)) == "receipt"
    assert classify_document(ocr(LAB)) == "lab_result"
    reg = [OCRLine(t, (x, 100 + 40 * i, x + 40, 130 + 40 * i), 0.9) for i in range(6) for x, t in
           zip((10, 100, 200, 300), ("284", "8.2", "5.3", "9.1"))]
    assert classify_document(OCRResult(reg, 500, 500, "fake")) == "register"
    assert classify_document(ocr(["NOT FOR CONSUMPTION", "S-0123"])) == "label"


def test_extract_document_validates_inputs():
    with pytest.raises(ValueError):
        extract_document(b"x", "passport", FakeBackend([]))
    with pytest.raises(ValueError):
        extract_document(b"x", "receipt", None)
    r = extract_document(b"x", "receipt", FakeBackend([]))
    assert r.warnings and r.summary()["ok"] == 0 and r.summary()["needs_review"]


def test_lab_rows_survive_ocr_dropping_the_spaces_between_cells():
    r = run("lab_result", ["SampleID:S-0444", "Reporteddate:11/11/2026", "Urea36.9mg/100mLColorimetric(DMAB)",
                           "Anionicdetergent4.7mg/LMethyleneblue", "StarchPositive Iodine test"])
    assert r.fields["sample_id"].value == "S-0444" and r.fields["date"].value == "2026-11-11"
    assert [(x["test"].value, x["result"].value, x["unit"].value) for x in r.rows] == [
        ("Urea", 36.9, "mg/100mL"), ("Anionicdetergent", 4.7, "mg/L"), ("Starch", "positive", None)]


def test_lab_unknown_test_name_and_unparsed_numeric_lines_are_surfaced():
    r = run("lab_result", ["Sample ID: S-0001", "Zorblax 5 mg/L foo", "Urea 5 mg/L bar", "12 34 56 garbled 7"])
    assert r.rows[0]["test"].status == "review" and "unrecognised_test_name" in r.rows[0]["test"].issues
    assert r.rows[1]["test"].status == "ok"
    assert any("not read as test rows" in w for w in r.warnings)


@pytest.mark.parametrize("raw", ["3.", "789.", "4,"])
def test_number_ending_in_a_decimal_point_is_flagged_as_truncated(raw):
    from vision.fields import numeric_field

    f = numeric_field("fat_pct", raw, 0.99, VisionConfig(), "fat_pct")
    assert f.status == "review" and any(i.startswith("truncated_number") for i in f.issues)


def test_tilted_register_page_is_deskewed_before_rows_and_columns_are_read():
    import math

    th = math.radians(7)
    cols = [60, 190, 400, 560, 700]
    rows = [("1", "284", "8.2", "5.3", "9.1"), ("2", "085", "28.4", "7.2", "8.9"), ("3", "125", "15.2", "6.4", "9.2"),
            ("4", "067", "12.1", "4.0", "8.3"), ("5", "001", "28.5", "3.8", "8.7")]

    def tilt(x, y):  # the page photographed 7 degrees off: y drifts with x
        return x * math.cos(th) + y * math.sin(th), -x * math.sin(th) + y * math.cos(th)

    lines = []
    for x, h in zip(cols, ["SR", "FARMER ID", "QTY (L)", "FAT", "SNF"]):
        cx, cy = tilt(x + 20, 135)
        lines.append(OCRLine(h, (cx - 20, cy - 15, cx + 20, cy + 15), 0.9))
    for i, r in enumerate(rows):
        for x, v in zip(cols, r):
            cx, cy = tilt(x + 20, 200 + 58 * i)
            lines.append(OCRLine(v, (cx - 20, cy - 15, cx + 20, cy + 15), 0.9))
    res = extract_document(b"x", "register", FakeBackend(lines=lines), today=TODAY)
    assert abs(res.meta["skew_deg"]) >= 5
    assert res.proposed()["rows"] == [{"farmer_id": a, "quantity_l": float(b), "fat_pct": float(c), "snf_pct": float(d)}
                                      for _, a, b, c, d in rows]
