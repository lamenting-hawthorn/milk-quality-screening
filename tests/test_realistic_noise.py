"""Scenarios with realistic, unclipped day-to-day noise.

The synthetic demo clips noise at +/-1.4 sigma, so it cannot show false-alarm or detection
behaviour. These tests use realistic_noise.py (Gaussian noise, three milk classes, SNF
derived from CLR and fat) and assert the engine's measured operating characteristics.
"""
import json
import sqlite3

import pandas as pd
import pytest
import realistic_noise as rn

import build_report
import pipeline

SEEDS = (0, 1, 2)


@pytest.fixture(scope="module")
def scenarios():
    return {seed: rn.build_scenario(seed) for seed in SEEDS}


def test_false_alarm_rate_on_clean_months_is_at_most_one_percent(scenarios):
    records = flagged = societies = recurring = 0
    for _, history, clean in scenarios.values():
        m = rn.clean_month_metrics(clean, history)
        records += m["records"]
        flagged += m["flagged"]
        societies += clean["dcs"].nunique()
        recurring += m["societies_with_recurring"]
    assert flagged / records <= 0.01
    assert recurring / societies <= 0.05  # honest societies are not tagged as recurring


def test_clean_month_with_history_is_labelled_detection_with_no_records_summary(scenarios):
    _, history, clean = scenarios[0]
    result = rn.analyze(clean, history)

    assert result["mode"] == "detection"
    summary = result["report_bundle"]["sections"]["executive_summary"]
    assert summary["mode"] == "detection"
    if result["report"].empty:
        assert "No screening records this period" in summary["summary"]
    assert "history is not yet sufficient" not in summary["summary"]


@pytest.mark.parametrize("level", [0.10, 0.15, 0.20])
def test_water_dilution_is_detected_in_every_milk_class(scenarios, level):
    totals = {cls: [0, 0] for cls in rn.CLASSES}
    for seed, (_, history, clean) in scenarios.items():
        for cls, (hit, n) in rn.detection_by_class(clean, history, "water", level, seed).items():
            totals[cls][0] += hit
            totals[cls][1] += n
    for cls, (hit, n) in totals.items():
        assert hit / n >= 0.90, f"{cls} detection {hit}/{n} at {level:.0%} water"


def test_milk_class_is_inferred_from_baseline_and_can_be_supplied(scenarios):
    societies, history, clean = scenarios[0]
    truth = {("SimFacility", float(s["dcs"])): s["cls"] for s in societies}
    baselines = pipeline.build_baselines_from_month_stats(history, 2026, 3)
    inferred = pipeline.resolve_milk_classes(clean.drop(columns="_cls"), baselines)
    assert all(source == "inferred" for _, source in inferred.values())
    assert all(truth[key] == cls for key, (cls, _) in inferred.items())

    supplied = pipeline.resolve_milk_classes(clean.assign(milk_class="buffalo").drop(columns="_cls"), baselines)
    assert {value for value in supplied.values()} == {("buffalo", "supplied")}
    by_mapping = pipeline.resolve_milk_classes(
        clean.drop(columns="_cls"), baselines, milk_classes={clean["dcs"].iloc[0]: "COW"}
    )
    assert by_mapping[("SimFacility", float(clean["dcs"].iloc[0]))] == ("cow", "supplied")


def test_buffalo_dilution_is_caught_that_fixed_cow_guardrails_would_miss():
    # Buffalo baseline SNF ~9.7: a 10% dilution gives SNF ~8.8, above the old absolute SNF < 8.0 guardrail.
    baseline = pd.DataFrame([{
        "facility": "F", "dcs": 1.0, "society_name": "B", "season": "winter", "record_count": 120, "eligible": 1,
        "fat_pct_mean": 6.6, "fat_pct_std": 0.25, "snf_pct_mean": 9.66, "snf_pct_std": 0.13,
        "clr_mean": 30.0, "clr_std": 0.45, "qty_mean": 300.0, "qty_std": 25.0,
    }])
    row = {"facility": "F", "serial_no": 1, "dcs": 1.0, "society_name": "B", "date": "05-03-2026", "shift": "M",
           "vehicle": "V1", "qty": 330.0, "fat_pct": 5.94, "snf_pct": 8.78, "clr": 27.0, "file_month": 3,
           "file_year": 2026, "season": "winter"}
    frame = pd.DataFrame([row])
    flagged = pipeline.apply_rules(frame, baseline)
    assert len(flagged) == 1
    assert flagged.iloc[0]["milk_class"] == "buffalo"
    assert flagged.iloc[0]["R1_snf_drop"] == 1 and flagged.iloc[0]["R7_clr_drop"] == 1
    assert flagged.iloc[0]["evidence_basis"] == "single_record"
    # An explicitly supplied class with stricter guardrails (cow: 0.5 SNF) still flags; a custom config can silence it.
    import dataclasses

    strict = dataclasses.replace(
        pipeline.SCREENING_CONFIG,
        guardrails={**pipeline.SCREENING_CONFIG.guardrails,
                    "buffalo": pipeline.Guardrails(2.0, 2.0, 2.0, 5.0, 5.0)},
    )
    assert pipeline.apply_rules(frame, baseline, config=strict).empty


def test_sustained_moderate_shift_needs_cusum_and_an_isolated_one_does_not_fire():
    baseline = pd.DataFrame([{
        "facility": "F", "dcs": 1.0, "society_name": "A", "season": "winter", "record_count": 120, "eligible": 1,
        "fat_pct_mean": 5.0, "fat_pct_std": 0.2, "snf_pct_mean": 8.6, "snf_pct_std": 0.2,
        "clr_mean": 28.0, "clr_std": 0.5, "qty_mean": 100.0, "qty_std": 10.0,
    }])

    def month(snf_by_day):
        return pd.DataFrame([
            {"facility": "F", "serial_no": day, "dcs": 1.0, "society_name": "A", "date": f"{day:02d}-03-2026",
             "shift": "M", "vehicle": "V1", "qty": 100.0, "fat_pct": 5.0, "snf_pct": snf, "clr": 28.0,
             "file_month": 3, "file_year": 2026, "season": "winter"}
            for day, snf in snf_by_day.items()
        ])

    # z = -3.25 (below the 3.5 single-record bar) but beyond the 0.6 SNF guardrail.
    isolated = month({1: 8.6, 2: 7.95, 3: 8.6, 4: 8.6})
    assert pipeline.apply_rules(isolated, baseline).empty

    sustained = month({day: (7.95 if 3 <= day <= 12 else 8.6) for day in range(1, 15)})
    flagged = pipeline.apply_rules(sustained, baseline)
    assert 3 not in set(flagged["serial_no"])  # first records: no sustained evidence yet
    # CUSUM restarts after each alarm, so a sustained shift re-alarms every second record (not continuously)
    assert {4, 6, 8, 10, 12} <= set(flagged["serial_no"])
    assert set(flagged["evidence_basis"]) == {"cusum"}


def test_recurring_indicator_requires_more_signals_than_chance_predicts():
    report = pd.DataFrame([
        {"facility": "F", "dcs": 1.0, "society_name": "A", "diagnosis": "LOW_DENSITY_SCREEN", "confidence": "REVIEW",
         "date": f"{day:02d}-03-2026"}
        for day in (3, 9)
    ])

    def records(n):
        return pd.DataFrame({"facility": ["F"] * n, "dcs": [1.0] * n})

    assert pipeline.build_recurring_signal_indicators(report, records=records(60))  # 2 of 60: improbable by chance
    assert not pipeline.build_recurring_signal_indicators(report, records=records(2000))  # 2 of 2000: not unusual
    assert pipeline.build_recurring_signal_indicators(report, records=records(60))[0]["chance_probability"] < 0.01
    assert pipeline.binomial_tail(2, 10, 0.5) == pytest.approx(1 - 0.5**10 - 10 * 0.5**10)


@pytest.fixture(scope="module")
def coordinated(scenarios):
    _, history, clean = scenarios[0]
    return rn.coordinated_event(clean, history, level=0.20, fraction=0.4)


def test_coordinated_event_stays_in_individual_report_and_opens_facility_case(coordinated):
    result, serials = coordinated
    flagged = set(result["flagged"]["serial_no"].astype(int)) & serials
    assert len(flagged) >= 0.9 * len(serials)  # rules fire
    assert flagged <= set(result["report"]["serial_no"].astype(int))  # and nothing is suppressed any more
    assert (result["flagged"]["seasonal_likely"] == 0).all()

    cases = result["shared_event_cases"]
    facility = cases[(cases["case_scope"] == "FACILITY") & (cases["pattern_type"] == "FACILITY_CLUSTER")]
    assert len(facility) == 1
    row = facility.iloc[0]
    assert row["screening_date"] == "15-03-2026" and row["shift"] == "M"
    assert row["societies_affected"] >= 8 and row["pct_flagged"] > 30
    assert row["priority"] == "REVIEW" and row["case_id"]

    bundle = result["report_bundle"]
    assert bundle["shared_event_cases"] and bundle["sections"]["shared_event_review"]["rows"]
    assert bundle["sections"]["audit_trail"]["shared_event_cases"] == len(cases)
    assert "shared-pattern review case" in bundle["sections"]["executive_summary"]["summary"]
    assert result["mode"] == "detection"


def test_vehicle_concentrated_event_opens_route_cases(scenarios):
    _, history, clean = scenarios[0]
    df = clean.copy()
    slot = (df["date"] == "20-03-2026") & (df["shift"] == "E")
    on_routes = slot & df["vehicle"].isin(["V0", "V1", "V2"])
    for i in df[on_routes].index:
        df.loc[i] = rn.adulterate(df.loc[i], "water", 0.20)
    result = rn.analyze(df, history)

    cases = result["shared_event_cases"]
    routes = cases[cases["case_scope"] == "ROUTE"]
    assert set(routes["vehicle"]) == {"V0", "V1", "V2"}
    assert (routes["societies_affected"] >= 2).all()
    cluster = cases[cases["pattern_type"] == "FACILITY_CLUSTER"]
    assert len(cluster) == 1
    assert "V0" in cluster.iloc[0]["recommended_next_step"]


def test_shared_event_cases_reach_review_cases_sqlite_bundle_and_pdf(monkeypatch, tmp_path):
    societies, history, clean = rn.build_scenario(5, n_per_class=4)
    rng_frames = []
    for year, month in rn.HISTORY:
        rng_frames.append(rn.month_frame(societies, year, month, __import__("numpy").random.default_rng(month)))
    df = clean.copy()
    slot = df[(df["date"] == "15-03-2026") & (df["shift"] == "M")].sample(frac=0.5, random_state=1).index
    for i in slot:
        df.loc[i] = rn.adulterate(df.loc[i], "water", 0.20)
    records = pd.concat([*rng_frames, df], ignore_index=True).drop(columns="_cls")
    monkeypatch.setattr(pipeline, "load_all", lambda source_dir: records)

    result = pipeline.run_pipeline("synthetic", tmp_path / "screening.db")

    assert len(result["shared_event_cases"]) >= 1
    with sqlite3.connect(tmp_path / "screening.db") as connection:
        rows = connection.execute(
            "SELECT case_scope, status, screening_category FROM review_cases WHERE case_scope != 'SOCIETY'"
        ).fetchall()
        bundle_json = connection.execute(
            "SELECT bundle_json FROM report_bundles WHERE file_month = 3"
        ).fetchone()[0]
    assert rows and all(status == "OPEN" for _, status, _ in rows)
    assert {scope for scope, _, _ in rows} >= {"FACILITY"}
    assert json.loads(bundle_json)["shared_event_cases"]

    pdf = build_report.render_report_bundle(result["report_bundle"], tmp_path / "report.pdf")
    assert pdf.read_bytes().startswith(b"%PDF-")
