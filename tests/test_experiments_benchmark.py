import numpy as np
import pandas as pd
import pytest

from experiments import benchmark
from experiments.common import snf_from_clr_fat, wilson_interval, write_workbooks
from experiments.synthetic import SyntheticConfig, generate_dataset

TINY = SyntheticConfig(classes=("cow", "buffalo"), societies_per_class=3)


def test_wilson_interval_basics():
    lo, hi = wilson_interval(0, 10)
    assert lo == 0.0 and 0.2 < hi < 0.4
    lo, hi = wilson_interval(10, 10)
    assert hi == 1.0 and lo > 0.6
    assert all(np.isnan(v) for v in wilson_interval(0, 0))


def test_synthetic_snf_is_formula_derived_and_unclipped():
    data = generate_dataset(TINY, seed=1)
    frame = data.target
    residual = frame["snf_pct"] - snf_from_clr_fat(frame["clr"], frame["fat_pct"])
    assert residual.abs().max() < 0.25  # formula + small noise + rounding only
    assert set(data.classes.values()) == {"cow", "buffalo"}
    assert frame["fat_pct"].nunique() > 50  # continuous, not clipped to a few values


@pytest.mark.parametrize("scenario", benchmark.SCENARIOS)
def test_adulterate_effects(scenario):
    frame = generate_dataset(TINY, seed=2).target
    out = benchmark.adulterate(frame, [0, 5], scenario, 0.2)
    assert out.loc[0, "fat_pct"] == pytest.approx(frame.loc[0, "fat_pct"] * 0.8, abs=0.01)
    untouched = out.drop(index=[0, 5]).reset_index(drop=True)
    pd.testing.assert_frame_equal(untouched, frame.drop(index=[0, 5]).reset_index(drop=True))
    if scenario == "water":
        assert out.loc[0, "clr"] == pytest.approx(frame.loc[0, "clr"] * 0.8, abs=0.06)
        assert out.loc[0, "qty"] > frame.loc[0, "qty"]
    elif scenario == "water_solids":
        assert out.loc[0, "clr"] == frame.loc[0, "clr"]
        assert out.loc[0, "qty"] > frame.loc[0, "qty"]
    else:
        assert out.loc[0, "clr"] > frame.loc[0, "clr"]
        assert out.loc[0, "qty"] == frame.loc[0, "qty"]


def test_infer_milk_classes_recovers_synthetic_classes():
    config = SyntheticConfig(societies_per_class=4)
    data = generate_dataset(config, seed=3)
    from experiments.common import history_month_stats

    inferred = benchmark.infer_milk_classes(history_month_stats(data.history))
    agree = np.mean([inferred[d] == c for d, c in data.classes.items()])
    assert agree >= 0.9


def test_pass_mark_logic():
    def det(rate_by_class):
        return pd.DataFrame(
            [{"scenario": "water", "level": 0.10, "class": c, "injected": 100, "detected": int(r * 100), "rate": r, "ci_low": 0, "ci_high": 1} for c, r in rate_by_class.items()]
        )

    fa_ok = pd.DataFrame([{"class": "all", "records": 1000, "flagged": 5, "rate": 0.005, "ci_low": 0, "ci_high": 1}])
    fa_bad = fa_ok.assign(rate=0.03)
    assert benchmark.pass_mark(det({"cow": 1.0, "buffalo": 0.95}), fa_ok)["passed"]
    assert not benchmark.pass_mark(det({"cow": 1.0, "buffalo": 0.5}), fa_ok)["passed"]
    assert not benchmark.pass_mark(det({"cow": 1.0, "buffalo": 0.95}), fa_bad)["passed"]
    assert not benchmark.pass_mark(det({"cow": 1.0}).iloc[0:0], fa_ok)["evaluable"]


def test_synthetic_benchmark_end_to_end_and_outputs(tmp_path, capsys):
    code = benchmark.main(
        [
            "--output-dir", str(tmp_path), "--seeds", "1", "--levels", "10,25", "--scenarios", "water",
            "--per-society", "2", "--societies-per-class", "3", "--classes", "cow,buffalo",
        ]
    )
    assert code == 0
    assert "PASS MARK:" in capsys.readouterr().out
    results = pd.read_csv(tmp_path / "benchmark_results.csv")
    assert {"detection", "false_alarm"} == set(results["kind"])
    assert {"rate", "ci_low", "ci_high"} <= set(results.columns)
    det = results[(results["kind"] == "detection") & (results["level"] == 0.25)]
    assert (det["rate"] > 0.5).all()  # 25% water is obvious in every class
    assert "Pass mark" in (tmp_path / "benchmark_summary.md").read_text()
    assert (tmp_path / "benchmark_detection.png").stat().st_size > 1000


def test_benchmark_on_real_workbook_folder(tmp_path):
    data = generate_dataset(TINY, seed=4)
    write_workbooks([*data.history, data.target], tmp_path / "wb")
    class_csv = tmp_path / "classes.csv"
    pd.DataFrame({"dcs": list(data.classes), "class": list(data.classes.values())}).to_csv(class_csv, index=False)
    result = benchmark.run_benchmark(
        source_dir=tmp_path / "wb",
        class_map=benchmark.read_class_map(class_csv),
        seeds=1, levels=(0.25,), scenarios=("water",), per_society=2,
    )
    assert set(result["detection"]["class"]) == {"cow", "buffalo"}
    assert "2026-03" in result["meta"]["source"]


def test_real_data_needs_enough_history(tmp_path):
    data = generate_dataset(SyntheticConfig(classes=("cow",), societies_per_class=2, history_months=2), seed=5)
    write_workbooks([*data.history, data.target], tmp_path)
    with pytest.raises(ValueError, match="months before the target"):
        benchmark.run_benchmark(source_dir=tmp_path, seeds=1, levels=(0.1,), scenarios=("water",))


def test_cluster_bootstrap_is_wider_than_record_level_wilson_when_clusters_differ():
    import numpy as np

    from experiments.benchmark import cluster_bootstrap_interval

    # 20 clusters of 50 records: half detect everything, half nothing (extreme between-cluster variation)
    events = np.array([50] * 10 + [0] * 10)
    trials = np.full(20, 50)
    lo, hi = cluster_bootstrap_interval(events, trials)
    wlo, whi = wilson_interval(int(events.sum()), int(trials.sum()))
    assert hi - lo > 3 * (whi - wlo)
    assert lo < 0.5 < hi
    assert cluster_bootstrap_interval(events, trials) == (lo, hi)  # deterministic
    assert cluster_bootstrap_interval(np.array([3]), np.array([10])) == wilson_interval(3, 10)  # one cluster
