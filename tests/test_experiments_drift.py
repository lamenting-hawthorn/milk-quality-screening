import numpy as np
import pandas as pd

from experiments import drift


def _first(results, unit, metric):
    return next(r for r in results if r.unit == unit and r.metric == metric)


def test_planted_offset_detected_within_seven_days():
    pairs, truth = drift.generate_drift_data(seed=3)
    onset = pd.Timestamp(truth["onset_date"])
    results = drift.analyze_pairs(_prep(pairs))
    for metric in ("fat", "snf"):
        r = _first(results, "2000", metric)
        assert r.flagged
        assert (pd.Timestamp(r.detection_date) - onset).days <= 7
        assert r.detection_date >= truth["onset_date"]  # no look-ahead / early false alarm
        assert r.ci_low > 0 and r.prob_exceeds_threshold > 0.5
        assert abs(r.bias_estimate - truth["drifted"]["2000"][metric]) < 0.15


def _prep(pairs):
    out = pairs.copy()
    out["date"] = pd.to_datetime(out["date"])
    return out


def test_no_false_alarms_on_calibrated_societies():
    pairs, _ = drift.generate_drift_data(n_societies=8, days=120, seed=9)
    results = drift.analyze_pairs(_prep(pairs))
    clean = [r for r in results if r.unit != "2000"]
    assert len(clean) == 14
    assert not any(r.flagged for r in clean)


def test_negative_drift_and_custom_threshold():
    pairs, truth = drift.generate_drift_data(drifted={2001: {"fat": -0.35, "snf": 0.0}}, seed=4)
    results = drift.analyze_pairs(_prep(pairs))
    r = _first(results, "2001", "fat")
    assert r.flagged and r.bias_estimate < 0
    assert (pd.Timestamp(r.detection_date) - pd.Timestamp(truth["onset_date"])).days <= 7
    assert not _first(results, "2001", "snf").flagged
    # an offset below the default threshold is ignored, but caught with a tighter one
    small, _ = drift.generate_drift_data(drifted={2000: {"fat": 0.12, "snf": 0.0}}, seed=5)
    assert not _first(drift.analyze_pairs(_prep(small)), "2000", "fat").flagged
    tight = drift.analyze_pairs(_prep(small), thresholds={"fat": 0.08})
    assert _first(tight, "2000", "fat").flagged


def test_rolling_method_also_detects():
    pairs, truth = drift.generate_drift_data(seed=3)
    r = _first(drift.analyze_pairs(_prep(pairs), method="rolling"), "2000", "fat")
    assert r.flagged
    assert (pd.Timestamp(r.detection_date) - pd.Timestamp(truth["onset_date"])).days <= 7


def test_robust_sigma_ignores_step_change():
    rng = np.random.default_rng(0)
    series = np.r_[rng.normal(0, 0.05, 50), rng.normal(1.0, 0.05, 50)]
    assert 0.03 < drift.robust_sigma(series) < 0.08


def test_cli_roundtrip_and_device_column(tmp_path, capsys):
    csv = tmp_path / "pairs.csv"
    assert drift.main(["--write-example", str(csv)]) == 0
    assert drift.main(["--pairs", str(csv), "--output-dir", str(tmp_path / "o")]) == 0
    assert "2000" in (tmp_path / "o" / "drift_report.md").read_text()
    frame = pd.read_csv(csv).assign(device="A1")
    frame.to_csv(csv, index=False)
    results = drift.analyze_pairs(drift.read_pairs(csv))
    assert _first(results, "2000/A1", "fat").flagged
