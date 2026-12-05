"""Adapter: use the `farmer_screening` engine as the API scorer.

Switch with ``DCS_SCORER=dcs_api.farmer_screening_adapter:build`` (default stays the stub
``dcs_api.scoring:DeviationScorer``). Needs numpy and pandas (``pip install -r requirements-farmer.txt``)
and the repository's ``farmer_screening`` package (importable, or found next to ``apps/`` in a checkout).

How it fits the scorer contract
-------------------------------
* ``farmer_screening`` is walk-forward and per society: a farmer-day is compared with that farmer's own
  earlier readings and with the same-day cross-section of the society's other farmers (the society common
  mode). The scorer therefore sets ``needs_society_history`` and receives every record of the society for
  the last ``society_lookback_days`` days, up to and including the record's own day. Nothing later than
  the record's day is ever used, so the score of a record cannot depend on the future.
* The engine needs weeks of data before it alerts (a society must have more than ``warmup_days`` days and
  enough established farmers). Until then this scorer returns no signals. That is why the stub remains the
  default; switch only for societies with history, or after back-loading history through the batch API.
* The engine scores farmer-days, not single readings. A farmer-day alert is attached to the latest record
  that farmer has on that day in the context (the PM record if both shifts are present). If a farmer's AM
  record is synced and scored before the PM record, the day can raise a second alert when PM arrives.
* Alert policy comes from the engine: at most ``cap_per_day`` alerts per society per day, ranked by score;
  every alert has a plain-language reason and a non-punitive action (re-test, or send lab sample).
  Society-wide shifts are not separate alerts (alerts are farmer-scoped here); an individual alert on a
  society-shift day carries a note and ``details["society_shift_day"]``.
* One engine run covers a whole society-day and is cached, so a batch of N records for the same day costs
  one run, not N.
"""
from __future__ import annotations

import sys
from collections import OrderedDict
from pathlib import Path
from typing import Sequence

from .scoring import RecordView, Signal

_SHIFT = {"AM": "M", "PM": "E"}
_SHIFT_ORDER = {"AM": 0, "PM": 1}
_NOTE = " Screening signal only: re-test or take a lab sample to check."


def _import_engine():
    """Import farmer_screening, falling back to the repository root when run from a checkout."""
    try:
        import farmer_screening  # noqa: F401
    except ImportError:
        root = Path(__file__).resolve().parents[3]
        if (root / "farmer_screening").is_dir() and str(root) not in sys.path:
            sys.path.insert(0, str(root))
        import farmer_screening  # noqa: F401, F811
    import pandas as pd

    from farmer_screening import __version__
    from farmer_screening.engine import EngineConfig, ScreeningEngine
    from farmer_screening.schema import METHODOLOGY_VERSION

    return pd, EngineConfig, ScreeningEngine, __version__, METHODOLOGY_VERSION


class FarmerScreeningScorer:
    needs_society_history = True

    def __init__(self, config=None, society_lookback_days: int = 60, cache_size: int = 8, **config_overrides):
        self._pd, engine_config, engine_cls, version, methodology = _import_engine()
        self.config = config or engine_config(**config_overrides)
        self._engine = engine_cls(self.config)
        self.society_lookback_days = society_lookback_days
        self.name = "farmer_screening"
        self.version = f"{version}+{methodology}"
        self._cache: OrderedDict = OrderedDict()
        self._cache_size = cache_size

    # ------------------------------------------------------------------ data
    def _frame(self, records: Sequence[RecordView]):
        pd = self._pd
        rows = [
            {
                "society_id": r.society_id or "society",
                "farmer_id": r.farmer_code,
                "date": pd.Timestamp(r.day),
                "shift": _SHIFT[r.shift],
                "quantity_l": float(r.quantity_l),
                "fat_pct": float(r.fat_pct),
                "snf_pct": float(r.snf_pct),
                "clr": float(r.clr) if r.clr else float("nan"),
                "milk_type": "unknown",
                "analyser_id": None,
            }
            for r in records
        ]
        frame = pd.DataFrame(rows)
        # one reading per farmer, day and shift (a re-weigh keeps the latest)
        return frame.drop_duplicates(["society_id", "farmer_id", "date", "shift"], keep="last")

    def _alerts_for_day(self, record: RecordView, context: list[RecordView]):
        key = (record.society_id, record.day, tuple(sorted(r.id for r in context)))
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        frame = self._frame(context)
        result = self._engine.run(frame)
        alerts = result.alerts
        if len(alerts):
            alerts = alerts[alerts["date"] == self._pd.Timestamp(record.day)]
        self._cache[key] = alerts
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return alerts

    # ----------------------------------------------------------------- scorer
    def score(
        self, record: RecordView, history: Sequence[RecordView], society_history: Sequence[RecordView] | None = None
    ) -> list[Signal]:
        if not society_history or record.day is None:
            return []
        context = {r.id: r for r in society_history if r.day is not None and r.day <= record.day}
        context[record.id] = record
        ordered = sorted(context.values(), key=lambda r: (r.day, _SHIFT_ORDER.get(r.shift, 9), r.collected_at))
        days = {r.day for r in ordered}
        farmers = {r.farmer_code for r in ordered}
        if len(days) <= self.config.warmup_days or len(farmers) < self.config.min_established_for_prior:
            return []  # not enough history for the engine to alert yet

        # one alert per farmer-day: on that farmer's latest record of the day in the context
        mine = [r for r in ordered if r.farmer_code == record.farmer_code and r.day == record.day]
        if mine[-1].id != record.id:
            return []
        alerts = self._alerts_for_day(record, ordered)
        if not len(alerts):
            return []
        rows = alerts[alerts["farmer_id"] == record.farmer_code]
        if not len(rows):
            return []
        a = rows.iloc[0]
        lab = a["action"] == "send lab sample"
        caveat = f" {a['caveat']}" if a.get("caveat") else ""
        action = "Suggested action: send a lab sample." if lab else "Suggested action: re-test."
        message = f"Unusual for this farmer: {a['reason']} {action}{caveat}{_NOTE}"
        return [Signal(
            kind="farmer_screening",
            severity="review" if lab else "watch",
            score=float(a["score"]),
            message=message,
            details={
                "action": a["action"],
                "rank_in_society_day": int(a["rank"]),
                "cap_per_day": self.config.cap_per_day,
                "reason_codes": str(a["reason_codes"]).split(";") if a["reason_codes"] else [],
                "cold_start": bool(a["cold_start"]),
                "society_shift_day": bool(a["society_shift_day"]),
                "fat_vs_usual": float(a["fat_vs_usual"]),
                "snf_vs_usual": float(a["snf_vs_usual"]),
                "clr_vs_usual": float(a["clr_vs_usual"]),
                "volume_vs_usual": float(a["volume_vs_usual"]),
                "context_days": len(days),
                "context_farmers": len(farmers),
            },
        )]


def build() -> FarmerScreeningScorer:
    """Factory for ``DCS_SCORER=dcs_api.farmer_screening_adapter:build``."""
    return FarmerScreeningScorer()
