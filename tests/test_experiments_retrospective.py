from pathlib import Path

import pandas as pd
import pytest

from experiments import retrospective
from experiments.synthetic import generate_retrospective_example

SHIPPED_EXAMPLE = Path(__file__).resolve().parents[1] / "experiments" / "examples" / "lab_log_example.csv"


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    out = tmp_path_factory.mktemp("retro")
    manifest = generate_retrospective_example(out, seed=11)
    return manifest, retrospective.run_retrospective(manifest["workbooks_dir"], manifest["lab_log"])


def test_example_runs_end_to_end(example):
    _, result = example
    s = result["summary"]
    c = s["confusion"]
    assert sum(c.values()) == s["lab_rows_evaluated"] > 20
    assert c["true_positive"] + c["false_negative"] >= 12
    assert s["recall_lab_tested_only"]["value"] >= 0.8  # 15-25% water in a cow/mixed estate
    assert s["precision_lab_tested_only"]["denominator"] == c["true_positive"] + c["false_positive"]
    assert s["flags_per_1000_screened_records"] is not None
    assert s["lead_time_days"]["n"] > 0
    assert s["lab_rows_unmatched"] == 0


def test_outputs_state_selection_bias(example, tmp_path):
    _, result = example
    paths = retrospective.write_outputs(result, tmp_path)
    report = open(paths["markdown"], encoding="utf-8").read()
    assert "selection bias" in report.lower()
    assert "lab-tested" in report
    matches = pd.read_csv(paths["csv"])
    assert {"match_status", "flagged", "confirmed", "lead_days"} <= set(matches.columns)


def test_cli_end_to_end(example, tmp_path, capsys):
    manifest, _ = example
    code = retrospective.main(
        ["--source-dir", manifest["workbooks_dir"], "--lab-log", manifest["lab_log"], "--output-dir", str(tmp_path), "--tolerance-days", "1"]
    )
    assert code == 0
    assert (tmp_path / "retrospective_report.md").exists()
    assert '"tolerance_days": 1' in capsys.readouterr().out


def test_write_example_cli(tmp_path, capsys):
    assert retrospective.main(["--write-example", str(tmp_path / "ex")]) == 0
    assert (tmp_path / "ex" / "lab_log.csv").exists()


def test_tolerance_matches_neighbouring_days(example):
    manifest, _ = example
    frames = retrospective.load_month_frames(manifest["workbooks_dir"])
    records = retrospective.run_blind(frames)
    lab = retrospective.read_lab_log(manifest["lab_log"])
    shifted = lab.assign(lab_date=lab["lab_date"] + pd.Timedelta(days=1))
    strict = retrospective.match_lab_to_flags(records, shifted, tolerance_days=0)
    loose = retrospective.match_lab_to_flags(records, shifted, tolerance_days=1)
    assert (loose["match_status"] == "evaluated").sum() > (strict["match_status"] == "evaluated").sum()


def test_lab_log_validation(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("date,shift,dcs,test,result,rejected\n2026-01-01,M,1,x,maybe,no\n")
    with pytest.raises(ValueError, match="result"):
        retrospective.read_lab_log(bad)
    missing = tmp_path / "missing.csv"
    missing.write_text("date,dcs\n2026-01-01,1\n")
    with pytest.raises(ValueError, match="missing required"):
        retrospective.read_lab_log(missing)


def test_confirmed_logic_and_blank_shift(tmp_path):
    path = tmp_path / "lab.csv"
    path.write_text(
        "date,shift,dcs,test,result,rejected\n"
        "2026-01-01,,1,MBRT,pass,yes\n"
        "01-01-2026,Morning,1,MBRT,pass,no\n"
        "2026-01-02,E,1,MBRT,positive,no\n"
    )
    lab = retrospective.read_lab_log(path)
    assert lab["confirmed"].tolist() == [True, False, True]
    assert lab["shift_norm"].tolist() == [None, "M", "E"]


def test_shipped_example_lab_log_parses():
    lab = retrospective.read_lab_log(SHIPPED_EXAMPLE)
    assert len(lab) >= 10 and lab["confirmed"].any() and (~lab["confirmed"]).any()
