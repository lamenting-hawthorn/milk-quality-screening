import pytest
from reports_fixtures import clone, full_table, make_bundle, make_cases, make_drift, make_engine_alerts, make_labs

from reports.facts import FACT_ID_RE, FactTable, add_alerts, build_fact_table, case_prefix


def test_case_identity_matches_pipeline():
    import pandas as pd

    import pipeline
    from reports.facts import _record_case_id

    row = make_bundle()["report_records"][0]
    frame = pd.DataFrame([{**row, "date": row["date"]}])
    expected = pipeline._review_case_rows(frame)["case_id"].iloc[0]
    assert _record_case_id(row) == expected


def test_every_fact_has_stable_id_value_unit_and_source():
    t = full_table()
    assert len(t) > 100
    for fact in t.facts.values():
        assert FACT_ID_RE.match(fact.id)
        assert fact.unit and fact.source and fact.label and fact.display != ""
    again = full_table()
    assert [f.to_dict() for f in t.facts.values()] == [f.to_dict() for f in again.facts.values()]


def test_aggregates_are_counted_in_code():
    t = full_table()
    assert t.value("cases_total_count") == 5
    assert t.value("cases_resample_count") == 1 and t.value("cases_review_count") == 3 and t.value("cases_monitor_count") == 1
    assert t.value("cases_scope_route_count") == 1 and t.value("cases_scope_facility_count") == 1
    assert t.value("cases_status_lab_pending_count") == 1 and t.value("cases_status_dismissed_count") == 1
    assert t.value("cases_open_items_count") == 4  # LAB_PENDING + OPEN monitor + 2 OPEN shared; DISMISSED is closed
    assert t.value("pattern_route_cluster_count") == 1 and t.value("pattern_common_mode_shift_count") == 1
    assert t.value("records_processed") == 1500 and t["records_processed"].source == "bundle:processing_metrics"


def test_cases_sorted_by_priority_and_sources_point_at_case_ids():
    t = full_table()
    first = t.cases[0]
    assert t.value(f"{first}_priority") == "RESAMPLE"
    cid = t.value(f"{first}_case_id")
    assert t[f"{first}_priority"].source == f"case:{cid}"
    assert t[f"{first}_fat_pct"].source.startswith(f"case:{cid};bundle:report_records;serial_no=")
    assert case_prefix(cid) == first


def test_shared_pattern_and_common_mode_facts():
    t = full_table()
    route = case_prefix("route0000000000000001")
    assert t.value(f"{route}_vehicle") == "V2" and t.value(f"{route}_societies_affected") == 2
    assert t.value(f"{route}_pct_flagged") == 40.0 and t[f"{route}_pct_flagged"].display == "40.0"
    cm = case_prefix("cmode000000000000002")
    assert t[f"{cm}_common_mode_shift_pct"].display == "3.4"


def test_cases_from_other_periods_are_ignored():
    b = make_bundle()
    cases = make_cases(b) + [{"case_id": "x" * 20, "file_year": 2026, "file_month": 3, "priority": "RESAMPLE",
                              "status": "OPEN", "screening_category": "X", "case_scope": "SOCIETY"}]
    t = build_fact_table(b, review_cases=cases)
    assert t.value("cases_total_count") == 5


def test_lab_results_link_to_case_and_count_outcomes():
    t = full_table()
    first = t.cases[0]
    assert len(t.links[first]) == 2
    assert t.value("lab_results_count") == 3 and t.value("lab_within_limits_count") == 1
    assert t.value("lab_outside_limits_count") == 1 and t.value("lab_inconclusive_count") == 1
    assert t["lab_s_0001_freezing_point_value"].display == "-0.512 C"
    assert t["lab_s_0001_freezing_point_reported"].display == "03-05-2026"
    assert t["lab_s_0001_urea_sample_id"].source.startswith("lab:S-0001")


def test_drift_facts_only_for_flagged_series():
    t = full_table()
    assert t.value("drift_series_count") == 2 and t.value("drift_flagged_count") == 1
    assert t["drift_1002_fat_bias_estimate"].display == "+0.31"
    assert "drift_1003_snf_bias_estimate" not in t
    assert t["drift_1002_fat_detection_date"].display == "20-04-2026"


def test_engine_alerts_and_cold_start_string_flag():
    t = full_table()
    assert t.value("farmer_alerts_retest_count") == 1 and t.value("farmer_alerts_lab_sample_count") == 1
    p = t.alerts[0]
    assert t.value(f"{p}_farmer_id") == "F007" and t[f"{p}_fat_vs_usual_pct"].display == "-5.0"
    assert t.value(f"{p}_cold_start") is False  # the string "False" must not become True


def test_api_alerts_flavor():
    t = FactTable()
    add_alerts(t, [{"id": "abcdef12-0000", "society_code": "S1", "farmer_code": "001", "day": "2026-11-02",
                    "kind": "composition", "severity": "review", "score": 3.5, "message": "m", "status": "open"},
                   {"id": "99999999-0000", "society_code": "S1", "farmer_code": "002", "day": "2026-11-03",
                    "kind": "composition", "severity": "info", "score": 1.5, "message": "m", "status": "resolved",
                    "resolution": "retest_clear"}], flavor="api")
    assert t.value("alerts_status_open_count") == 1 and t.value("alerts_open_items_count") == 1
    assert t.value("alerts_severity_review_count") == 1 and t.alerts[0] == "alert_abcdef12"


def test_fact_id_collision_with_different_value_raises():
    t = FactTable()
    t.add("x", "x", 1, "count", "s")
    t.add("x", "x", 1, "count", "s")  # identical: fine
    with pytest.raises(ValueError):
        t.add("x", "x", 2, "count", "s")
    with pytest.raises(ValueError):
        t.add("Bad ID", "x", 1, "count", "s")


def test_inputs_are_not_mutated():
    b, c, l_, d, a = make_bundle(), None, None, make_drift(), make_engine_alerts()
    c, l_ = make_cases(b), make_labs(b)
    snap = clone((b, c, l_, d, a))
    build_fact_table(b, review_cases=c, lab_results=l_, drift=d, farmer_alerts=a)
    assert snap == (b, c, l_, d, a)
