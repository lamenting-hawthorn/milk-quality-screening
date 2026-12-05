"""Hand-built inputs for the grounded report writer tests (all synthetic)."""

from __future__ import annotations

import copy

from reports.facts import _record_case_id, build_fact_table


def _rec(serial, dcs, name, date, shift, diag, conf, vehicle="V1", fat=4.2, snf=7.4, clr=24.5):
    return {
        "facility": "FacilityAlpha", "serial_no": serial, "dcs": dcs, "society_name": name, "date": date, "shift": shift,
        "vehicle": vehicle, "qty": 80.0, "fat_pct": fat, "snf_pct": snf, "clr": clr, "z_fat": -0.4, "z_snf": -4.2,
        "z_clr": -3.9, "z_qty": 0.1, "b_fat": 4.3, "b_snf": 8.5, "b_clr": 28.1, "b_qty": 79.0, "file_month": 4,
        "file_year": 2026, "diagnosis": diag, "confidence": conf, "evidence_basis": "single_record",
        "solids_provenance": "snf_derived", "solids_provenance_source": "assumed", "milk_class": "mixed",
    }


def make_bundle():
    records = [
        _rec(11, 101, "Synthetic Society 1", "30-04-2026", "M", "LOW_DENSITY_COMPOSITION_SCREEN", "RESAMPLE"),
        _rec(12, 102, "Synthetic Society 2", "29-04-2026", "E", "LOW_FAT_SCREEN", "REVIEW", vehicle="V2"),
        _rec(13, 103, "Synthetic Society 3", "28-04-2026", "M", "UNCLASSIFIED_SCREENING_SIGNAL", "MONITOR", vehicle="V2"),
    ]
    shared = [
        {"case_id": "route0000000000000001", "facility": "FacilityAlpha", "file_year": 2026, "file_month": 4,
         "screening_date": "27-04-2026", "shift": "M", "case_scope": "ROUTE", "vehicle": "V2", "event_direction": "down",
         "societies_affected": 2, "total_active": 5, "route_active": 3, "pct_flagged": 40.0, "pattern_type": "ROUTE_CLUSTER",
         "channel": "snf+clr", "statistic": 3.1, "screening_category": "ROUTE_CLUSTER_REVIEW", "priority": "REVIEW",
         "recommended_next_step": "Check transport and route sampling before controlled resampling.",
         "common_mode_shift_pct": None},
        {"case_id": "cmode000000000000002", "facility": "FacilityAlpha", "file_year": 2026, "file_month": 4,
         "screening_date": "26-04-2026", "shift": "E", "case_scope": "FACILITY", "vehicle": None, "event_direction": "down",
         "societies_affected": 5, "total_active": 5, "route_active": None, "pct_flagged": 100.0,
         "pattern_type": "COMMON_MODE_SHIFT", "channel": "snf", "statistic": None,
         "screening_category": "COMMON_MODE_SHIFT_REVIEW", "priority": "REVIEW",
         "recommended_next_step": "Check instrument calibration and reception.", "common_mode_shift_pct": 3.4},
    ]
    return {
        "methodology_version": "screening-v3-composite", "disclaimer": "Screening only.",
        "file_identity": {"facility": "FacilityAlpha", "facilities": ["FacilityAlpha"], "file_year": 2026, "file_month": 4,
                          "season": "summer", "filename": "f.xlsx"},
        "processing_metrics": {"records_processed": 1500, "societies_active": 5, "facility_count": 1, "mode": "detection"},
        "report_records": records, "shared_event_cases": shared,
        "sections": {"audit_trail": {"initial_flags": 7, "final_flags": 3, "shared_event_cases": 2},
                     "facility_overview": {"facility_metrics": [
                         {"facility": "FacilityAlpha", "records": 1500, "societies": 5, "avg_fat": 4.31, "avg_snf": 8.4,
                          "avg_clr": 27.9}]}},
    }


def make_cases(bundle):
    """review_cases rows as stored in SQLite, with workflow progress."""
    from reports.facts import cases_from_bundle

    cases = cases_from_bundle(bundle)
    for c in cases:
        c["dcs"] = c.get("dcs")
    by_prio = {c["priority"]: c for c in cases if c["case_scope"] == "SOCIETY"}
    by_prio["RESAMPLE"].update(status="LAB_PENDING", confirmation_reference="COC-2026-0042")
    by_prio["REVIEW"].update(status="DISMISSED", disposition="Resample within limits")
    return cases


def make_labs(bundle):
    cid = _record_case_id(bundle["report_records"][0])
    return [
        {"sample_id": "S-0001", "test": "freezing point", "method": "cryoscopy", "value": -0.512, "unit": "C",
         "outcome": "within_limits", "reported_at": "2026-05-03T10:00:00+05:30", "lab_ref": "LAB-77", "case_id": cid},
        {"sample_id": "S-0001", "test": "urea", "value": 21.0, "unit": "mg/dL", "outcome": "inconclusive",
         "reported_at": "2026-05-03", "lab_ref": "LAB-78", "case_id": cid},
        {"sample_id": "S-0002", "test": "added water", "outcome": "outside_limits", "reported_at": "2026-05-04"},
    ]


def make_drift():
    return [
        {"unit": "1002", "metric": "fat", "days_observed": 30, "threshold": 0.2, "flagged": True, "bias_estimate": 0.31,
         "ci_low": 0.22, "ci_high": 0.40, "prob_exceeds_threshold": 0.93, "detection_date": "2026-04-20",
         "onset_estimate_date": "2026-04-14"},
        {"unit": "1003", "metric": "snf", "days_observed": 30, "threshold": 0.3, "flagged": False},
    ]


def make_engine_alerts():
    base = {"disclaimer": "x", "cold_start": "False", "society_shift_day": "False", "caveat": ""}
    return [
        {**base, "society_id": "SOC1", "farmer_id": "F007", "date": "2026-11-12", "rank": 1, "score": 4.2,
         "action": "re-test", "reason_codes": "LOW_FAT_AND_SNF", "reason": "fat and SNF both low (5% and 4% below usual).",
         "fat_vs_usual": -0.05, "snf_vs_usual": -0.04, "clr_vs_usual": -0.02, "volume_vs_usual": 0.01},
        {**base, "society_id": "SOC1", "farmer_id": "F009", "date": "2026-11-12", "rank": 2, "score": 6.8,
         "action": "send lab sample", "reason_codes": "PERSISTENT", "reason": "pattern built up over several days.",
         "fat_vs_usual": -0.09, "snf_vs_usual": -0.06, "clr_vs_usual": -0.04, "volume_vs_usual": 0.07},
    ]


def full_table():
    b = make_bundle()
    return build_fact_table(b, review_cases=make_cases(b), lab_results=make_labs(b), drift=make_drift(),
                            farmer_alerts=make_engine_alerts())


def clone(x):
    return copy.deepcopy(x)
