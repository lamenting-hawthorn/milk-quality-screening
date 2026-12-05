"""The farmer_screening engine as the API scorer (DCS_SCORER=dcs_api.farmer_screening_adapter:build)."""
import random
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

pytest.importorskip("pandas", reason="the farmer-screening adapter needs numpy and pandas (requirements-farmer.txt)")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conftest import T0, World, _key, _society  # noqa: E402
from dcs_api.config import Settings  # noqa: E402
from dcs_api.farmer_screening_adapter import FarmerScreeningScorer, build  # noqa: E402
from dcs_api.main import create_app  # noqa: E402
from dcs_api.models import Union  # noqa: E402
from dcs_api.scoring import RecordView, Scorer, load_scorer  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

D0 = date(2026, 9, 1)
FARMERS = [f"{i:03d}" for i in range(1, 13)]


def _reading(rng, base, day_index, shift):
    """Realistic scatter: fat ~2.5%, SNF ~0.8% of the farmer's level, small daily wobble; SNF follows CLR and fat."""
    fat = base["fat"] * (1 + rng.gauss(0, 0.025)) + (0.1 if shift == "PM" else 0.0)
    clr = base["clr"] * (1 + rng.gauss(0, 0.006))
    snf = 0.25 * clr + 0.22 * fat + 0.72
    qty = base["qty"] * (1 + rng.gauss(0, 0.06))
    return qty, fat, snf, clr


def _society_records(days, diluted=(), dilution=0.15, seed=7, farmers=FARMERS):
    """Records for `farmers` over `days` days; the last day dilutes the farmers in `diluted`."""
    rng = random.Random(seed)
    bases = {f: {"fat": rng.uniform(3.8, 5.0), "clr": rng.uniform(27.0, 28.5), "qty": rng.uniform(4, 12)} for f in farmers}
    out = []
    for d in range(days):
        day = D0 + timedelta(days=d)
        for f in farmers:
            for shift in ("AM", "PM"):
                qty, fat, snf, clr = _reading(rng, bases[f], d, shift)
                if d == days - 1 and f in diluted:
                    qty, fat, snf, clr = qty / (1 - dilution), fat * (1 - dilution), snf * (1 - dilution), clr * (1 - dilution)
                at = datetime(day.year, day.month, day.day, 0 if shift == "AM" else 11, 30, tzinfo=timezone.utc)
                out.append(RecordView(str(uuid.uuid4()), f, shift, at, qty, fat, snf, clr, society_id="S1", day=day))
    return out


def _signals_for_last_day(scorer, records):
    """Score every record of the last day exactly as the API would: context = all records, history unused."""
    last = max(r.day for r in records)
    out = {}
    for r in records:
        if r.day == last:
            sigs = scorer.score(r, [], society_history=records)
            if sigs:
                out[r.farmer_code, r.shift] = sigs
    return out


def test_adapter_satisfies_the_scorer_contract_and_loads_by_spec():
    scorer = load_scorer("dcs_api.farmer_screening_adapter:build")
    assert isinstance(scorer, Scorer) and isinstance(scorer, FarmerScreeningScorer)
    assert scorer.name == "farmer_screening" and "farmer-screening" in scorer.version
    assert scorer.needs_society_history is True


def test_abstains_until_the_society_has_enough_history():
    scorer = build()
    short = _society_records(days=10, diluted=FARMERS[:3], dilution=0.3)
    assert _signals_for_last_day(scorer, short) == {}  # engine warm-up not met: no signals, stub should stay default
    few_farmers = [r for r in _society_records(days=25, diluted=("001",)) if r.farmer_code in FARMERS[:4]]
    assert _signals_for_last_day(scorer, few_farmers) == {}
    assert scorer.score(short[-1], [], society_history=None) == []


def test_clean_day_is_quiet_and_a_diluted_farmer_gets_a_plain_language_alert():
    scorer = build()
    clean = _society_records(days=30)
    assert len(_signals_for_last_day(scorer, clean)) <= 1  # a clean day raises (almost) nothing

    records = _society_records(days=30, diluted=("003",), dilution=0.2)
    signals = _signals_for_last_day(scorer, records)
    assert [k for k in signals if k[0] == "003"] == [("003", "PM")]  # one alert per farmer-day, on the latest record
    (signal,) = signals["003", "PM"]
    assert signal.kind == "farmer_screening" and signal.severity in {"watch", "review"}
    assert "fat and SNF both low" in signal.message and "Suggested action" in signal.message
    assert "re-test" in signal.message or "lab sample" in signal.message
    assert not any(word in signal.message.lower() for word in ("fraud", "adulterat", "reject", "cheat"))
    assert signal.details["action"] in {"re-test", "send lab sample"} and "LOW_FAT_AND_SNF" in signal.details["reason_codes"]
    assert signal.details["cap_per_day"] == 5


def test_alert_cap_per_society_day_is_respected():
    scorer = build()
    farmers = [f"{i:03d}" for i in range(1, 31)]
    # 9 of 30 farmers (30%, a minority, so not read as a society-wide shift) diluted by 25%
    records = _society_records(days=30, diluted=tuple(farmers[:9]), dilution=0.25, farmers=farmers)
    signals = _signals_for_last_day(scorer, records)
    assert len(signals) == scorer.config.cap_per_day  # more than 5 are eligible; the cap keeps the top 5
    ranks = sorted(s[0].details["rank_in_society_day"] for s in signals.values())
    assert ranks == list(range(1, len(ranks) + 1))


def test_scores_are_walk_forward_future_records_cannot_change_a_score():
    scorer = build()
    records = _society_records(days=30, diluted=("005",), dilution=0.2)
    target = next(r for r in records if r.farmer_code == "005" and r.day == D0 + timedelta(days=29) and r.shift == "PM")
    baseline = scorer.score(target, [], society_history=records)
    assert baseline

    later = _society_records(days=34, diluted=("005", "006", "007"), dilution=0.3, seed=99)  # unrelated future days
    future_only = [r for r in later if r.day > D0 + timedelta(days=29)]
    again = scorer.score(target, [], society_history=records + future_only)
    assert [(s.score, s.message) for s in again] == [(s.score, s.message) for s in baseline]


def test_end_to_end_through_the_api_with_the_adapter_selected(tmp_path):
    app = create_app(Settings(database_url="sqlite://", media_dir=tmp_path / "media",
                              scorer_spec="dcs_api.farmer_screening_adapter:build"))
    w = World(app)
    with Session(app.state.engine) as db:
        union = Union(code="U1", name="U1")
        db.add(union)
        db.flush()
        soc, dev = _society(db, union, "S1", farmers=tuple(FARMERS))
        _key(db, w, "sec", "dcs_secretary", union, soc, dev)
        db.commit()
    assert w.client.get("/healthz").json()["scorer"].startswith("farmer_screening@")

    records = _society_records(days=22, diluted=("002",), dilution=0.2)
    seq = 0
    payloads_by_day: dict = {}
    for r in records:
        t = T0 + timedelta(days=(r.day - D0).days, hours=0 if r.shift == "AM" else 11)
        payloads_by_day.setdefault(r.day, []).append({
            "id": str(uuid.uuid4()), "device_seq": seq, "farmer_code": r.farmer_code, "shift": r.shift,
            "collected_at": t.isoformat(), "quantity_l": round(r.quantity_l, 2), "fat_pct": round(r.fat_pct, 2),
            "snf_pct": round(r.snf_pct, 2), "clr": round(r.clr, 1), "source": "amcu"})
        seq += 1
    alerts_created = {}
    for day in sorted(payloads_by_day):
        res = w.client.post("/v1/collections/batch", json={"records": payloads_by_day[day]}, headers=w.h("sec"))
        assert res.status_code == 200, res.text
        alerts_created[day] = res.json()["alerts_created"]

    last = max(alerts_created)
    assert all(n == 0 for day, n in alerts_created.items() if day < last)  # warm-up and clean days: quiet
    assert alerts_created[last] >= 1
    stored = w.client.get("/v1/alerts", headers=w.h("sec")).json()
    assert {a["scorer"] for a in stored} == {"farmer_screening"}
    flagged = [a for a in stored if "fat and SNF both low" in a["message"]]
    assert flagged and "Screening signal only" in flagged[0]["message"]
