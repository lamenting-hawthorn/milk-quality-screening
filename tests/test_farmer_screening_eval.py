import pandas as pd

from farmer_screening import evaluate as ev
from farmer_screening.engine import EngineConfig
from farmer_screening.naive import naive_alerts, naive_scores
from farmer_screening.synth import EpisodeSpec, SynthConfig, generate


def test_wilson_interval_contains_estimate():
    lo, hi = ev.wilson(8, 10)
    assert 0.4 < lo < 0.8 < hi < 1.0
    assert all(pd.isna(x) for x in ev.wilson(0, 0))


def test_naive_baseline_uses_milk_type_minima():
    rec = pd.DataFrame(
        {
            "society_id": "S", "farmer_id": ["a", "b", "c"], "date": pd.Timestamp("2025-11-01"), "shift": "M",
            "quantity_l": 5.0, "fat_pct": [3.0, 6.5, 6.5], "snf_pct": [8.5, 9.2, 9.2],
            "milk_type": ["cow", "buffalo", "cow"],
        }
    )  # fmt: skip
    alerts = naive_alerts(rec)
    assert list(alerts["farmer_id"]) == ["a"]
    assert set(naive_scores(rec).query("eligible")["farmer_id"]) == {"a"}


def test_scoring_function_counts_detection_and_false_alarms():
    d = generate(
        SynthConfig(n_farmers=60, n_days=100, warmup_days=30, seed=5, episodes=(EpisodeSpec("water", 5, 0.15, 0.2),))
    )
    metrics, result, truth, eval_start = ev.run_one(d, EngineConfig())
    m = metrics["screening"]
    assert m["n_episodes"] >= 3 and m["detection_rate"] >= 0.5
    assert 0 <= m["false_alarm_rate_clean"] < 0.05
    assert metrics["naive_uncapped"]["n_alerts"] >= 0
    assert set(metrics) == set(ev.METHODS)


def test_cli_quick_smoke(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "FRAUD_KINDS", ("skim",))
    monkeypatch.setattr(ev, "LEVEL_BINS", {"skim": [(0.3, 0.4)]})
    rc = ev.main(["--out-dir", str(tmp_path), "--seeds", "1", "--farmers", "50", "--episodes-per-cell", "4"])
    assert rc == 0
    table = pd.read_csv(tmp_path / "per_cell_metrics.csv")
    assert {"screening", "naive_uncapped", "naive_capped", "naive_matched"} == set(table["method"])
    assert {
        "detection_rate",
        "alerts_per_society_day",
        "precision",
        "false_alarm_rate_clean",
        "median_ttd_days",
    } <= set(table.columns)
    report = (tmp_path / "report.md").read_text()
    assert "Synthetic data only" in report and "not field performance" in report
    assert (tmp_path / "evaluation.png").exists()
