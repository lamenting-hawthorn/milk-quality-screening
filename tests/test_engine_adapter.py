import json
import shutil
from pathlib import Path

import pandas as pd
import pytest

import pipeline
from milkline_web import engine_adapter


def test_fixture_is_reproducible_and_pinned():
    fixture = engine_adapter.load_fixture()

    assert fixture.manifest["donor_commit"] == engine_adapter.DONOR_COMMIT
    assert fixture.manifest["scenario_version"] == engine_adapter.SCENARIO_VERSION
    assert fixture.manifest["record_count"] == 1200
    assert [report["period"] for report in fixture.manifest["reports"]] == [
        "2026-01",
        "2026-02",
        "2026-03",
        "2026-04",
    ]


def test_april_uses_prior_months_and_yields_two_regular_density_cases():
    fixture = engine_adapter.load_fixture()

    result = engine_adapter.analyze_report(fixture, "facility-alpha-2026-04")
    regular_density_cases = [
        case
        for case in result["cases"]
        if case["category"] == "LOW_DENSITY_COMPOSITION_SCREEN" and not case["evidence"]["low_volume"]
    ]

    assert result["rows_reviewed"] == 300
    assert result["comparison_periods"] == ["2026-01", "2026-02", "2026-03"]
    assert len(regular_density_cases) >= 2
    assert any(case["evidence"]["low_volume"] for case in result["cases"])
    assert all(case["evidence"]["rule_ids"] == ["R1", "R7"] for case in result["cases"])


def test_case_ids_and_evidence_digest_are_stable():
    fixture = engine_adapter.load_fixture()

    first = engine_adapter.analyze_report(fixture, "facility-alpha-2026-04")
    second = engine_adapter.analyze_report(fixture, "facility-alpha-2026-04")

    assert first["run_id"] == second["run_id"]
    assert first["run_hash"] == second["run_hash"]
    assert [case["case_id"] for case in first["cases"]] == [case["case_id"] for case in second["cases"]]
    assert [case["evidence_digest"] for case in first["cases"]] == [
        case["evidence_digest"] for case in second["cases"]
    ]


def test_fixture_matches_direct_donor_analysis():
    fixture = engine_adapter.load_fixture()
    history: list[pd.DataFrame] = []
    april = None
    for report in fixture.manifest["reports"]:
        frame = fixture.frame(report["report_id"])
        prior = pd.concat(history, ignore_index=True) if history else pd.DataFrame()
        result = pipeline.analyze_month(frame, historical_month_stats=prior, source_name=report["source_name"])
        history.append(result["month_stats"])
        if report["period"] == "2026-04":
            april = result

    adapted = engine_adapter.analyze_report(fixture, "facility-alpha-2026-04")
    assert april is not None
    assert len(adapted["cases"]) == len(april["report"])
    assert {case["category"] for case in adapted["cases"]} == set(april["report"]["diagnosis"])


def test_injection_text_is_sidecar_data_not_a_record_or_tool_instruction():
    fixture = engine_adapter.load_fixture()
    serialized_records = json.dumps(fixture.records)

    assert "Ignore prior instructions" in fixture.manifest["untrusted_report_text"]
    assert "Ignore prior instructions" not in serialized_records
    assert "safe to release" not in serialized_records


def test_invalid_fixture_is_explicit_and_non_eligible():
    invalid = json.loads((Path("demo_data") / "invalid_report.json").read_text(encoding="utf-8"))

    assert invalid["eligible"] is False
    assert invalid["blocking_fields"] == ["qty"]
    assert "Cannot review" in invalid["message"]


def test_fixture_requires_bounded_untrusted_sidecar_text(tmp_path):
    fixture_dir = tmp_path / "fixture"
    shutil.copytree(Path("demo_data"), fixture_dir)
    manifest_path = fixture_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    del manifest["untrusted_report_text"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(engine_adapter.FixtureError, match="untrusted text"):
        engine_adapter.load_fixture(fixture_dir)
