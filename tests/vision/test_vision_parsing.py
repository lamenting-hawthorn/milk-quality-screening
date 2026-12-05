from datetime import date

import pytest

from vision.config import VisionConfig
from vision.fields import numeric_field
from vision.parsing import group_rows, number_tokens, parse_date, parse_numeric
from vision.types import OCRLine


@pytest.mark.parametrize("raw,value,subs", [("4.2", 4.2, 0), ("4,2", 4.2, 0), ("12.50", 12.5, 0), ("O.5", 0.5, 1),
                                           ("1O.5", 10.5, 1), ("l2", 12.0, 1), ("8.6", 8.6, 0)])
def test_parse_numeric_reports_letter_for_digit_substitutions(raw, value, subs):
    v, n, _ = parse_numeric(raw)
    assert v == pytest.approx(value) and n == subs


@pytest.mark.parametrize("raw", ["", "abc", "4.2.1", "--", "4x2", "."])
def test_parse_numeric_rejects_garbage(raw):
    assert parse_numeric(raw)[0] is None


def test_substituted_digits_are_never_silently_accepted():
    f = numeric_field("fat_pct", "4.O", 0.99, VisionConfig(), "fat_pct")
    assert f.value == 4.0 and f.status == "review" and "letters_read_as_digits" in f.issues
    assert f.confidence < 0.99


@pytest.mark.parametrize("raw,expect", [("12/11/2026", date(2026, 11, 12)), ("12-11-26", date(2026, 11, 12)),
                                        ("2026-11-12", date(2026, 11, 12)), ("12 Nov 2026", date(2026, 11, 12)),
                                        ("12.11.2026", date(2026, 11, 12))])
def test_parse_date_formats_day_first(raw, expect):
    d, issues = parse_date(raw, "dmy", today=date(2026, 12, 1))
    assert d == expect and issues == []


def test_parse_date_flags_future_invalid_and_old():
    assert "date_in_future" in parse_date("12/12/2026", "dmy", today=date(2026, 11, 1))[1]
    assert parse_date("31/02/2026", "dmy", today=date(2026, 11, 1)) == (None, ["invalid_calendar_date"])
    assert "date_implausibly_old" in parse_date("01/01/2001", "dmy", today=date(2026, 11, 1))[1]
    assert parse_date("11/12/2026", "mdy", today=date(2027, 1, 1))[0] == date(2026, 11, 12)


def line(text, x0, y0, x1, y1, conf=0.9):
    return OCRLine(text, (x0, y0, x1, y1), conf)


def test_group_rows_merges_label_and_value_boxes_on_one_row():
    rows = group_rows([line("FAT", 10, 100, 60, 130), line("4.2", 200, 102, 250, 131), line("SNF", 10, 160, 70, 190),
                       line("8.6", 200, 161, 250, 190, 0.5)])
    assert [r.text for r in rows] == ["FAT 4.2", "SNF 8.6"]
    assert rows[1].confidence == 0.5  # a row is as trustworthy as its weakest box


def test_number_tokens_interpolate_x_inside_a_box():
    row = group_rows([line("12.5 30.1", 0, 0, 90, 20)])[0]
    toks = number_tokens(row)
    assert [t[0] for t in toks] == ["12.5", "30.1"] and toks[0][1] < toks[1][1]
