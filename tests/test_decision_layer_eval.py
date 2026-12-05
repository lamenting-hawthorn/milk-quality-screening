import numpy as np
import pandas as pd
import pytest

from decision_layer import SafetyPolicy
from decision_layer.backends import RuleBackend
from decision_layer.evaluate import (
    average_precision,
    build_cases,
    ece_brier,
    evaluate_cases,
    evaluate_triage,
    fit_platt,
    main,
    precision_at_k,
    rank_order,
)


def test_precision_at_k_and_ranking_ties():
    y = np.array([1, 0, 1, 0, 0], float)
    order = rank_order(np.array([5, 4, 3, 2, 1.0]), np.zeros(5))
    assert precision_at_k(order, y, 2) == 0.5 and precision_at_k(order, y, 99) == 0.4
    tied = rank_order(np.array([1, 1, 1.0]), np.array([0.1, 0.9, 0.5]))  # secondary breaks the tie
    assert list(tied) == [1, 2, 0]
    assert average_precision(order, y) == pytest.approx((1 + 2 / 3) / 2)


def test_ece_brier_known_values():
    ece, brier = ece_brier(np.array([1.0, 0.0, 1.0, 0.0]), np.array([1, 0, 1, 0]))
    assert ece == 0 and brier == 0
    ece, brier = ece_brier(np.full(10, 0.8), np.array([1] * 5 + [0] * 5))
    assert ece == pytest.approx(0.3) and brier == pytest.approx(0.8 * 0.2**2 * 0 + 0.5 * 0.04 + 0.5 * 0.64)


def test_fit_platt_recovers_direction_and_handles_one_class():
    rng = np.random.default_rng(0)
    x = rng.uniform(1, 3, 2000)
    y = (rng.random(2000) < 1 / (1 + np.exp(-(3 * x - 6)))).astype(float)
    a, b = fit_platt(x, y)
    assert 2.0 < a < 4.0 and -8 < b < -4
    assert fit_platt(x, np.ones_like(x)) is None


@pytest.fixture(scope="module")
def tiny_cases():
    return build_cases([0], n_farmers=60, n_days=110)


def test_build_cases_has_truth_and_engine_fields(tiny_cases):
    assert {"score", "action", "reason_codes", "positive", "seed"} <= set(tiny_cases.columns)
    assert len(tiny_cases) > 10 and tiny_cases["positive"].any()


class ScriptedLowering(RuleBackend):
    """Pretends to be a model: lowers everything one step with 0.9 confidence, and skips if told unavailable."""

    name = "lowerer"
    produces_probabilities = True

    def _decide_many(self, requests):
        out = []
        for r in super()._decide_many(requests):
            ans = dict(r.answers)
            ans["next_action"] = ans["next_action"].__class__(
                "next_action", "choice", "re_test", {"re_test": 0.9, "lab_sample": 0.05, "monitor": 0.05}, 0.9)
            out.append(r.__class__(ans, self.name, "lowerer-1"))
        return out


class Unavailable(RuleBackend):
    name = "cloud-thing"

    def available(self):
        return False, "disabled for the test"


def test_evaluate_cases_rows_and_skips(tiny_cases):
    cal = build_cases([1000], n_farmers=60, n_days=110)
    res, skipped = evaluate_cases(tiny_cases, [RuleBackend(), ScriptedLowering(), Unavailable()], SafetyPolicy(), 8, cal)
    assert skipped == {"cloud-thing": "disabled for the test"}
    assert set(res["backend"]) == {"engine-score", "rule", "lowerer"}
    base = res[res["backend"] == "engine-score"].iloc[0]
    assert base["n_alerts"] == len(tiny_cases) and not np.isnan(base["ece"])  # Platt-calibrated baseline
    rule = res[(res["backend"] == "rule")].iloc[0]
    assert np.isnan(rule["ece"]) and rule["escalation_rate"] == 0
    low = res[(res["backend"] == "lowerer") & (res["ranking"].str.contains("policy"))].iloc[0]
    assert 0 <= low["ece"] <= 1 and low["mean_ms"] >= 0


def test_triage_smoke_runs_offline():
    df = evaluate_triage([RuleBackend()])
    assert set(df["language"]) == {"en", "hi", "gu", "all"} and (df["n"] > 0).all()
    assert df[df["language"] == "all"]["accuracy"].iloc[0] > 0.5


def test_cli_writes_csv_and_markdown_with_caveat(tmp_path, capsys):
    rc = main(["--out-dir", str(tmp_path), "--seeds", "1", "--farmers", "50", "--days", "100", "--backends", "rule,jev"])
    assert rc == 0
    csv = pd.read_csv(tmp_path / "m7_results.csv")
    assert {"engine-score", "rule"} == set(csv["backend"])  # jev is skipped: cloud off by default
    md = (tmp_path / "m7_report.md").read_text()
    assert "Synthetic ground truth cannot validate real performance" in md
    assert "`jev`" in md and "leave the union" in md
    assert (tmp_path / "m7_triage.csv").exists()
