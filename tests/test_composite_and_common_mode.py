"""Composite solids/density rules, R6 guardrails, common-mode subtraction and route clusters.

Methodology `screening-v3-composite`. Unit tests use a single hand-built society (below the common-mode
minimum, so no subtraction applies); scenario tests use the realistic-noise generator.
"""
import dataclasses

import pandas as pd
import pytest
import realistic_noise as rn

import pipeline

SNF_BASE = 0.25 * 27.5 + 0.22 * 4.0 + 0.72  # 8.475, the formula value at the baseline fat and CLR


def _baseline(**overrides):
    row = {
        "facility": "F", "dcs": 1.0, "society_name": "A", "season": "winter", "record_count": 120, "eligible": 1,
        "fat_pct_mean": 4.0, "fat_pct_std": 0.2, "snf_pct_mean": SNF_BASE, "snf_pct_std": 0.13,
        "clr_mean": 27.5, "clr_std": 0.45, "qty_mean": 100.0, "qty_std": 5.0,
    }
    row.update(overrides)
    return pd.DataFrame([row])


def _record(**overrides):
    row = {"facility": "F", "serial_no": 1, "dcs": 1.0, "society_name": "A", "date": "05-03-2026", "shift": "M",
           "vehicle": "V1", "qty": 100.0, "fat_pct": 4.0, "snf_pct": SNF_BASE, "clr": 27.5, "file_month": 3,
           "file_year": 2026, "season": "winter"}
    row.update(overrides)
    return pd.DataFrame([row])


def _formula_snf(clr, fat):
    return round(0.25 * clr + 0.22 * fat + 0.72, 2)


def _flag(frame, **kwargs):
    """The single flagged record, with its screening category and priority attached."""
    flagged = pipeline.apply_rules(frame, kwargs.pop("baseline", _baseline()), **kwargs)
    assert len(flagged) == 1
    row = flagged.iloc[0].copy()
    row["diagnosis"], row["confidence"], _ = pipeline.diagnose(row)
    return row


# --- composite low/high solids-density rules -------------------------------------------------------------


def test_snf_and_clr_together_are_one_signal_that_does_not_escalate_to_resample():
    row = _flag(_record(clr=25.0, snf_pct=_formula_snf(25.0, 4.0)))

    assert row["R1_snf_drop"] == 1 and row["R7_clr_drop"] == 1  # both representations crossed (columns kept)
    assert row["RL_low_solids_density"] == 1  # but it is one composite signal
    assert row["independent_corroboration"] == 0
    assert (row["diagnosis"], row["confidence"]) == ("LOW_DENSITY_COMPOSITION_SCREEN", "REVIEW")


def test_independent_fat_movement_corroborates_low_solids_and_escalates_to_resample():
    row = _flag(_record(clr=25.0, fat_pct=3.6, snf_pct=_formula_snf(25.0, 3.6)))

    assert row["RL_low_solids_density"] == 1 and row["independent_corroboration"] == 1
    assert (row["diagnosis"], row["confidence"]) == ("LOW_DENSITY_COMPOSITION_SCREEN", "RESAMPLE")


def test_high_solids_is_one_signal_and_escalates_only_with_independent_corroboration():
    solids_only = _flag(_record(clr=30.0, snf_pct=_formula_snf(30.0, 4.0)))
    assert solids_only["RH_high_solids_density"] == 1
    assert solids_only["R5_clr_spike"] == 1  # CLR crossed; formula SNF (+0.6) stayed inside its guardrail
    assert (solids_only["diagnosis"], solids_only["confidence"]) == ("HIGH_DENSITY_COMPOSITION_SCREEN", "REVIEW")

    skim_plus_solids = _flag(_record(clr=30.0, fat_pct=3.5, snf_pct=_formula_snf(30.0, 3.5)))
    assert skim_plus_solids["independent_corroboration"] == 1
    assert skim_plus_solids["confidence"] == "RESAMPLE"


def test_genuinely_independent_snf_and_clr_measurements_do_count_as_corroboration():
    frame = _record(clr=25.0, snf_pct=_formula_snf(25.0, 4.0))
    assumed = _flag(frame)
    supplied = _flag(frame.assign(solids_provenance="independent"))
    by_mapping = _flag(frame, solids_provenance={1.0: "independent"})

    assert (assumed["solids_provenance"], assumed["solids_provenance_source"]) == ("snf_derived", "assumed")
    assert (supplied["solids_provenance"], supplied["solids_provenance_source"]) == ("independent", "supplied")
    assert supplied["independent_corroboration"] == 1 and supplied["confidence"] == "RESAMPLE"
    assert by_mapping["solids_provenance_source"] == "supplied" and by_mapping["confidence"] == "RESAMPLE"
    assert assumed["confidence"] == "REVIEW"


def test_derived_measure_can_be_ignored_so_only_the_measured_one_triggers_the_composite():
    snf_only = _record(snf_pct=7.7)  # SNF alone moved: not consistent with the formula, CLR is normal
    assert pipeline.apply_rules(snf_only, _baseline()).iloc[0]["RL_low_solids_density"] == 1  # default: consulted
    strict = dataclasses.replace(pipeline.SCREENING_CONFIG, consult_derived_measure=False)
    assert pipeline.apply_rules(snf_only, _baseline(), config=strict).empty  # CLR is the measured one


def test_solids_provenance_column_is_validated_and_normalised():
    frame = pd.DataFrame([
        {"Sl No": 1, "Veh No.": "V1", "Date": "01-04-2026", "Shift": "M", "DCS No.": 1, "Society Name": "A",
         "Qty": 10, "Fat %": 5.0, "Snf %": 8.6, "Clr": 28.0, "Solids Provenance": " Formula "},
        {"Sl No": 2, "Veh No.": "V1", "Date": "01-04-2026", "Shift": "E", "DCS No.": 1, "Society Name": "A",
         "Qty": 10, "Fat %": 5.0, "Snf %": 8.6, "Clr": 28.0, "Solids Provenance": "magic"},
    ])
    accepted, rejected, _ = pipeline.inspect_collection_frame(frame, "F", 4, 2026)
    assert list(accepted["solids_provenance"]) == ["snf_derived"]
    assert "invalid_solids_provenance" in rejected.iloc[0]["rejection_reason"]


def test_bundle_documents_the_provenance_assumption_and_rule_mapping():
    _, history, clean = rn.build_scenario(0, n_per_class=2)
    bundle = rn.analyze(clean, history)["report_bundle"]

    assert bundle["methodology_version"] == "screening-v3-composite"
    assert {r["source"] for r in bundle["solids_provenance"]} == {"assumed"}
    rules = {r["id"]: r for r in bundle["sections"]["methodology"]["rules"]}
    assert rules["RL"]["legacy_columns"] == ["R1", "R7"] and rules["RH"]["legacy_columns"] == ["R2", "R5"]
    assert "snf_derived" in bundle["sections"]["methodology"]["provenance_assumption"]


# --- R6: relative, class-aware, mass-balanced ------------------------------------------------------------


def test_r6_needs_a_relative_volume_rise_and_the_class_guardrail_on_composition():
    base = _baseline(fat_pct_std=0.2)
    dilution = _record(qty=118.0, fat_pct=3.4, clr=27.5, snf_pct=_formula_snf(27.5, 3.4))
    assert _flag(dilution, baseline=base)["R6_dilution"] == 1  # litres +18%, fat -0.6 pp, fat-kg flat

    small_rise = _record(qty=106.0, fat_pct=3.0, snf_pct=_formula_snf(27.5, 3.0))
    tight_qty = _baseline(qty_std=2.0)  # z = 3 but only +6% in litres: not a material volume change
    assert pipeline.apply_rules(small_rise, tight_qty)["R6_dilution"].sum() == 0

    mild_fat = _record(qty=118.0, fat_pct=3.65, snf_pct=_formula_snf(27.5, 3.65))  # -0.35 pp < cow guardrail 0.5
    assert pipeline.apply_rules(mild_fat, base).empty
    relaxed = dataclasses.replace(pipeline.SCREENING_CONFIG, r6_guardrail_fraction=0.5)
    assert pipeline.apply_rules(mild_fat, base, config=relaxed)["R6_dilution"].sum() == 1


def test_r6_is_a_mass_balance_test_fat_kg_must_not_have_followed_the_litres_up():
    # Litres +18% with fat concentration down so fat-kg is flat: dilution-like, fires.
    dilution = _record(qty=118.0, fat_pct=3.4, snf_pct=_formula_snf(27.5, 3.4))
    assert _flag(dilution)["R6_dilution"] == 1
    # The tolerance is the gate: demanding that fat-kg FELL by 20% blocks the same (flat fat-kg) record, so a
    # rise in litres that brought proportionally more fat is not read as dilution.
    tight = dataclasses.replace(pipeline.SCREENING_CONFIG, r6_fat_kg_tolerance=-0.2)
    assert pipeline.apply_rules(dilution, _baseline(), config=tight).empty


# --- common-mode subtraction -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def scenario():
    return rn.build_scenario(0)


def _shift_everyone(clean, level):
    df = clean.copy()
    df["clr"] = (df["clr"] * (1 - level)).round(1)
    df["fat_pct"] = (df["fat_pct"] * (1 - level)).round(2)
    df["snf_pct"] = (0.25 * df["clr"] + 0.22 * df["fat_pct"] + 0.72).round(2)
    return df


def test_uniform_three_percent_union_wide_shift_flags_no_society_but_opens_a_systemic_case(scenario):
    _, history, clean = scenario
    shifted = _shift_everyone(clean, 0.03)

    result = rn.analyze(shifted, history)
    assert result["report"].empty
    assert result["flagged"].empty
    cases = result["shared_event_cases"]
    systemic = cases[cases["pattern_type"] == "COMMON_MODE_SHIFT"]
    assert len(systemic) >= 20  # reported (one case per facility day), never silently absorbed
    assert (systemic["event_direction"] == "down").all() and (systemic["case_scope"] == "FACILITY").all()
    assert (systemic["screening_category"] == "COMMON_MODE_SHIFT_REVIEW").all()
    assert (systemic["common_mode_shift_pct"] < -1.0).all()

    without = rn.analyze(shifted, history, config=dataclasses.replace(pipeline.SCREENING_CONFIG, common_mode=False))
    assert len(without["report"]) > 0  # the same data flags individual societies without the subtraction


def test_large_uniform_shift_that_would_flag_everyone_is_removed_and_reported_systemically(scenario):
    _, history, clean = scenario
    shifted = _shift_everyone(clean, 0.08)

    result = rn.analyze(shifted, history)
    assert result["report"].empty
    assert (result["shared_event_cases"]["pattern_type"] == "COMMON_MODE_SHIFT").sum() >= 25
    without = rn.analyze(shifted, history, config=dataclasses.replace(pipeline.SCREENING_CONFIG, common_mode=False))
    assert len(without["report"]) > 0.5 * len(clean)  # old behaviour: most records flagged


def test_individual_dilution_on_top_of_a_union_wide_shift_is_still_flagged(scenario):
    _, history, clean = scenario
    df = _shift_everyone(clean, 0.03)
    target = df[(df["dcs"] == df["dcs"].iloc[0])].sample(3, random_state=1).index
    for i in target:
        df.loc[i] = rn.adulterate(df.loc[i], "water", 0.15)

    result = rn.analyze(df, history)
    flagged_serials = set(result["report"]["serial_no"].astype(int))
    injected = set(df.loc[target, "serial_no"].astype(int))
    assert len(flagged_serials & injected) >= 2
    assert len(flagged_serials - injected) <= 1


def test_common_mode_is_skipped_for_facilities_with_too_few_societies():
    # One society: nothing to estimate a common mode from, so the record is evaluated against its own baseline.
    row = _flag(_record(clr=25.0, snf_pct=_formula_snf(25.0, 4.0)))
    assert row["cm_clr_pct"] == 0.0 and row["common_mode_slot"] == 0


def test_a_large_minority_of_diluted_societies_does_not_drag_the_common_mode(scenario):
    _, history, clean = scenario
    df = clean.copy()
    slot = (df["date"] == "10-03-2026") & (df["shift"] == "M")
    chosen = df[slot].sample(frac=0.43, random_state=3).index  # 43% of societies diluted 20%
    for i in chosen:
        df.loc[i] = rn.adulterate(df.loc[i], "water", 0.20)
    result = rn.analyze(df, history)
    flagged = set(result["report"]["serial_no"].astype(int))
    injected = set(df.loc[chosen, "serial_no"].astype(int))
    assert len(flagged & injected) >= 0.9 * len(injected)
    assert len(flagged - injected) <= 1  # the undiluted majority is not made to look "high" by a biased median


# --- route (vehicle) clusters ----------------------------------------------------------------------------


def _dilute_on_vehicle(clean, vehicle, count, level, date="20-03-2026", shift="E"):
    df = clean.copy()
    idx = df[(df["date"] == date) & (df["shift"] == shift) & (df["vehicle"] == vehicle)].index[:count]
    for i in idx:
        df.loc[i] = rn.adulterate(df.loc[i], "water", level)
    return df, idx


@pytest.mark.parametrize("count", [2, 3])
def test_two_or_three_diluted_societies_on_one_vehicle_are_reported_and_stay_in_the_report(scenario, count):
    _, history, clean = scenario
    df, idx = _dilute_on_vehicle(clean, "V0", count, 0.10)

    result = rn.analyze(df, history)
    routes = result["shared_event_cases"].query("case_scope == 'ROUTE'")
    assert list(routes["vehicle"]) == ["V0"]
    assert routes.iloc[0]["pattern_type"] == "ROUTE_CLUSTER" and routes.iloc[0]["priority"] == "REVIEW"
    assert routes.iloc[0]["societies_affected"] >= 2 and routes.iloc[0]["screening_date"] == "20-03-2026"
    injected = set(df.loc[idx, "serial_no"].astype(int))
    assert injected & set(result["report"]["serial_no"].astype(int))  # society records are never suppressed
    assert routes.iloc[0]["serial_nos"]  # the member records are listed on the case
    assert result["report_bundle"]["shared_event_cases"]  # reaches the bundle (and so SQLite / PDF)


def test_route_cluster_is_reported_even_when_each_society_is_below_its_own_alarm(scenario):
    _, history, clean = scenario
    df, idx = _dilute_on_vehicle(clean, "V0", 3, 0.05)  # 5% water: individually weak, jointly clear

    result = rn.analyze(df, history)
    routes = result["shared_event_cases"].query("case_scope == 'ROUTE'")
    assert list(routes["vehicle"]) == ["V0"]
    individually = set(result["report"]["serial_no"].astype(int)) & set(df.loc[idx, "serial_no"].astype(int))
    assert len(individually) < len(idx)


def test_clean_months_open_almost_no_route_clusters():
    total = 0
    for seed in (0, 1, 2):
        _, history, clean = rn.build_scenario(seed)
        cases = rn.analyze(clean, history)["shared_event_cases"]
        total += int((cases["case_scope"] == "ROUTE").sum())
    assert total <= 1


def test_route_cases_reach_review_cases_with_pattern_metadata(scenario):
    _, history, clean = scenario
    df, _ = _dilute_on_vehicle(clean, "V0", 3, 0.10)
    result = rn.analyze(df, history)
    rows = pipeline._review_case_rows(result["report"], result["shared_event_cases"])
    routes = rows[rows["case_scope"] == "ROUTE"]
    assert len(routes) == 1 and routes.iloc[0]["vehicle"] == "V0" and routes.iloc[0]["status"] == "OPEN"
