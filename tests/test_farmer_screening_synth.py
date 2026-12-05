import numpy as np
import pandas as pd

from farmer_screening.synth import (
    EpisodeSpec,
    SocietyEvent,
    SynthConfig,
    generate,
)


def small(**kw):
    base = dict(n_farmers=80, n_days=110, warmup_days=30, seed=3)
    base.update(kw)
    return SynthConfig(**base)


def test_deterministic_and_canonical():
    a, b = generate(small()), generate(small())
    pd.testing.assert_frame_equal(a.records, b.records)
    cols = {
        "society_id",
        "farmer_id",
        "date",
        "shift",
        "quantity_l",
        "fat_pct",
        "snf_pct",
        "clr",
        "milk_type",
        "analyser_id",
    }
    assert cols <= set(a.screening_input().columns)
    assert not any(c.startswith("truth_") for c in a.screening_input().columns)
    assert a.records["farmer_id"].nunique() <= 80 and set(a.records["shift"]) == {"M", "E"}


def test_signatures_and_milk_types_are_plausible():
    r = generate(small(episodes=())).records
    by = r.groupby("truth_true_milk_type")["fat_pct"].mean()
    assert by["buffalo"] > by["mixed"] > by["cow"]
    per_farmer = r.groupby("farmer_id")["fat_pct"].agg(["mean", "std"])
    assert per_farmer["mean"].std() > 0.3  # farmers differ ...
    assert per_farmer["std"].median() < 0.5  # ... but each is stable
    assert r["milk_type"].isna().any() and r["milk_type"].notna().any()
    assert (r["truth_label"] == "clean").all()


def test_missing_days_and_new_farmers():
    r = generate(small(episodes=(), new_farmer_share=0.2)).records
    counts = r.groupby("farmer_id")["date"].nunique()
    assert counts.min() < 100  # late joiners / dry periods / absences
    assert counts.max() <= 110


def test_fraud_effects_have_the_documented_direction():
    spec = tuple(EpisodeSpec(k, 12, 0.10, 0.20) for k in ("water", "water_solids", "skim"))
    d = generate(small(episodes=spec, n_farmers=150, n_days=140))
    r = d.records
    assert (r[r["truth_is_fraud"]]["date"] >= pd.Timestamp(d.config.start) + pd.Timedelta(days=30)).all()
    assert len(d.episodes) >= 25

    def ratio(label, col):
        sub = r[r["truth_label"] == label]
        own = r[(r["truth_label"] == "clean") & r["farmer_id"].isin(sub["farmer_id"])].groupby("farmer_id")[col].mean()
        return float((sub.groupby("farmer_id")[col].mean() / own).mean())

    assert ratio("water", "fat_pct") < 0.92 and ratio("water", "snf_pct") < 0.92 and ratio("water", "quantity_l") > 1.05
    assert ratio("water_solids", "fat_pct") < 0.92 and ratio("water_solids", "snf_pct") > 0.97
    assert ratio("skim", "fat_pct") < 0.9 and ratio("skim", "snf_pct") > 0.99


def test_society_events_hit_everyone_and_are_labelled():
    ev = SocietyEvent("analyser_offset", start_day=60, length=10, fat_rel=-0.05, clr_abs=-1.0)
    d = generate(small(episodes=(), society_events=(ev,)))
    r = d.records
    hit = r[r["truth_label"] == "analyser_offset"]
    assert hit["date"].nunique() == 10 and r["truth_society_event"].sum() == len(hit)
    assert not r["truth_is_fraud"].any()
    before = r[
        (r["date"] >= pd.Timestamp(d.config.start) + pd.Timedelta(days=45))
        & (r["date"] < pd.Timestamp(d.config.start) + pd.Timedelta(days=60))
    ]
    assert hit["clr"].mean() < before["clr"].mean() - 0.5
    assert len(d.events) == 1 and np.isclose(d.events["clr_abs"].iloc[0], -1.0)
