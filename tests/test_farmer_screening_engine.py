import numpy as np
import pandas as pd
import pytest

from farmer_screening.alerts import ACTIONS
from farmer_screening.engine import EngineConfig, ScreeningEngine
from farmer_screening.multivariate import HAVE_SKLEARN
from farmer_screening.naive import naive_alerts
from farmer_screening.synth import EpisodeSpec, SocietyEvent, SynthConfig, generate


def small(**kw):
    base = dict(n_farmers=70, n_days=110, warmup_days=30, seed=11, episodes=(), new_farmer_share=0.05)
    base.update(kw)
    return generate(SynthConfig(**base))


def run(data, **cfg):
    return ScreeningEngine(EngineConfig(**cfg)).run(data.screening_input())


def test_no_lookahead_truncating_the_future_changes_nothing():
    d = small(episodes=(EpisodeSpec("water", 5, 0.10, 0.15),))
    full = run(d)
    cutoff = pd.Timestamp(d.config.start) + pd.Timedelta(days=70)
    rec = d.screening_input()
    part = ScreeningEngine().run(rec[rec["date"] <= cutoff])
    cols = ["farmer_id", "date", "score", "dilution_z", "ratio_z", "cusum"]
    a = full.farmer_days[full.farmer_days["date"] <= cutoff][cols].reset_index(drop=True)
    b = part.farmer_days[cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)
    assert (full.alerts["date"] <= cutoff).sum() == len(part.alerts)


def test_rewriting_the_future_does_not_change_past_scores():
    d = small()
    cutoff = pd.Timestamp(d.config.start) + pd.Timedelta(days=60)
    rec = d.screening_input()
    changed = rec.copy()
    future = changed["date"] > cutoff
    changed.loc[future, "fat_pct"] = changed.loc[future, "fat_pct"] * 0.5
    a = ScreeningEngine().run(rec).farmer_days
    b = ScreeningEngine().run(changed).farmer_days
    a, b = a[a["date"] <= cutoff], b[b["date"] <= cutoff]
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


def test_truth_columns_are_never_used():
    d = small(episodes=(EpisodeSpec("skim", 4, 0.2, 0.3),))
    a = ScreeningEngine().run(d.records)  # extra truth_* columns present
    b = ScreeningEngine().run(d.screening_input())
    pd.testing.assert_frame_equal(a.farmer_days, b.farmer_days)


def test_cap_actions_and_reason_codes_never_reject():
    d = small(n_farmers=120, episodes=(EpisodeSpec("water", 14, 0.12, 0.2),))
    res = run(d, cap_per_day=2, z_point=2.5)
    al = res.alerts
    assert len(al) and al.groupby(["society_id", "date"]).size().max() <= 2
    assert set(al["action"]) <= set(ACTIONS)
    assert not al["action"].str.contains("reject", case=False).any()
    assert not al["reason"].str.contains("reject|fraud proven|adulterated", case=False).any()
    assert (al["reason"].str.len() > 20).all() and al["reason_codes"].str.len().gt(0).all()
    ranks = al.groupby(["society_id", "date"])["rank"].apply(list)
    assert all(r == list(range(1, len(r) + 1)) for r in ranks)
    scores = al.groupby(["society_id", "date"])["score"].apply(list)
    assert all(s == sorted(s, reverse=True) for s in scores)


def test_strong_water_episode_is_detected_with_plain_reason():
    d = small(n_farmers=100, episodes=(EpisodeSpec("water", 6, 0.15, 0.2),))
    res = run(d)
    ep = d.episodes
    hit = 0
    for e in ep.itertuples():
        a = res.alerts[(res.alerts["farmer_id"] == e.farmer_id) & res.alerts["date"].between(e.start_date, e.end_date)]
        hit += len(a) > 0
    assert hit >= len(ep) - 1 and len(ep) >= 4
    text = " ".join(res.alerts["reason"])
    assert "below this farmer's usual for this season" in text and "added water" in text


def test_clean_society_has_few_alerts():
    res = run(small(n_farmers=100))
    scored = len(res.farmer_days)
    assert scored > 5000
    assert res.alerts["score"].ge(1).all()
    assert len(res.alerts) / res.farmer_days["date"].nunique() < 3.0  # well under the cap on average


def test_new_farmer_gets_cold_start_treatment():
    d = small(new_farmer_share=0.15)
    res = run(d)
    cold = res.farmer_days[res.farmer_days["cold_start"]]
    assert len(cold) > 0
    first_seen = d.records.groupby("farmer_id")["date"].min()
    late = first_seen[first_seen > pd.Timestamp(d.config.start) + pd.Timedelta(days=20)].index
    assert len(late) > 0
    sub = res.farmer_days[res.farmer_days["farmer_id"].isin(late)]
    assert len(sub) > 0  # scored via society/milk-type priors, not skipped
    assert np.isfinite(sub["score"]).all()


def test_society_wide_offset_is_flagged_as_society_not_farmers():
    ev = SocietyEvent("analyser_offset", start_day=70, length=10, fat_rel=-0.06, clr_abs=-1.0)
    d = small(n_farmers=120, society_events=(ev,))
    res = run(d)
    days = pd.date_range(pd.Timestamp(d.config.start) + pd.Timedelta(days=70), periods=10)
    sd = res.society_days.set_index("date")
    flagged = sd.loc[days, "society_shift"]
    assert flagged.sum() >= 7
    assert "society-wide" in sd.loc[flagged[flagged].index[0], "message"]
    in_event = res.farmer_days[res.farmer_days["date"].isin(days)]
    other = res.farmer_days[
        (res.farmer_days["date"] >= days[0] - pd.Timedelta(days=15)) & (res.farmer_days["date"] < days[0])
    ]
    assert in_event["alerted"].mean() < 0.02 and in_event["alerted"].mean() < other["alerted"].mean() * 3 + 0.01
    # the fixed-threshold baseline, by contrast, is pushed around by the same event
    rec = d.screening_input()
    naive_in = naive_alerts(rec[rec["date"].isin(days)])
    naive_out = naive_alerts(rec[rec["date"].isin(other["date"].unique())])
    assert len(naive_in) / len(days) > len(naive_out) / max(1, other["date"].nunique())


@pytest.mark.parametrize(
    "backend",
    ["mahalanobis", pytest.param("iforest", marks=pytest.mark.skipif(not HAVE_SKLEARN, reason="needs scikit-learn"))],
)
def test_multivariate_backends_run(backend):
    d = small(episodes=(EpisodeSpec("skim", 4, 0.3, 0.4),))
    res = run(d, mv_backend=backend, mv_min_rows=300)
    assert res.farmer_days["score_mv"].max() > 0


def test_unknown_backend_is_rejected():
    with pytest.raises(ValueError):
        run(small(), mv_backend="magic")


def test_missing_clr_is_estimated_not_dropped():
    d = small()
    rec = d.screening_input()
    rec["clr"] = np.nan
    res = ScreeningEngine().run(rec)
    assert len(res.farmer_days) > 1000


def test_society_check_rarely_fires_on_a_clean_society():
    res = run(small(n_farmers=100, n_days=140))
    ready = res.society_days[res.society_days["ready"]]
    assert len(ready) > 80 and ready["society_shift"].mean() < 0.10


def test_run_cli_writes_alerts_and_rejections(tmp_path):
    from farmer_screening.cli import main

    d = small(n_farmers=60, episodes=(EpisodeSpec("water", 5, 0.15, 0.2),))
    rec = d.screening_input()
    rec["date"] = rec["date"].dt.strftime("%d-%m-%Y")
    bad = rec.iloc[[0]].copy()
    bad["fat_pct"] = 99.0
    src = tmp_path / "in.csv"
    pd.concat([rec, bad]).to_csv(src, index=False)
    out = tmp_path / "out"
    assert main([str(src), "--out-dir", str(out)]) == 0
    rejected = pd.read_csv(out / "rejected_rows.csv")
    assert len(rejected) == 1 and "fat_pct outside plausible range" in rejected["rejection_reasons"].iloc[0]
    alerts = pd.read_csv(out / "alerts.csv")
    assert len(alerts) > 0 and set(alerts["action"]) <= {"re-test", "send lab sample"}
    assert main([str(tmp_path / "missing.json")]) == 2


def test_common_mode_is_leave_one_out():
    import numpy as np

    from farmer_screening.engine import _leave_one_out_median

    rng = np.random.default_rng(3)
    for n in (3, 4, 11, 12):
        r = rng.normal(size=(n + 2, 5))
        r[n // 2, 1] = r[0, 1]  # a tie
        est = np.zeros(n + 2, dtype=bool)
        est[:n] = True
        full = np.median(r[est], axis=0)
        got = _leave_one_out_median(r, est, full)
        for i in range(n + 2):
            pool = [j for j in range(n) if j != i]
            assert np.allclose(got[i], np.median(r[pool], axis=0))
