# Scorer interface (plugging in `farmer_screening`)

Alerts come from a **scorer**: any object with `name`, `version` and
`score(record, history) -> list[Signal]` (see `dcs_api/scoring.py`, a `typing.Protocol`).

```python
@dataclass(frozen=True)
class RecordView:   # ORM-free; id, farmer_code, shift, collected_at (UTC), quantity_l, fat_pct, snf_pct, clr
@dataclass(frozen=True)
class Signal:       # kind, severity ("info"|"watch"|"review"), score, message, details(dict)

class Scorer(Protocol):
    name: str; version: str
    def score(self, record: RecordView, history: Sequence[RecordView]) -> list[Signal]: ...
```

Contract

- Called once per **newly accepted** record, after it is stored, inside the ingest request.
- `history`: that farmer's earlier records for the **same shift**, oldest first, at most 30,
  tenant-scoped by the API. Late-synced records are scored against what existed *before their
  collection time*, not before their arrival time.
- Return `[]` for "nothing to flag". Never raise for ordinary data; an exception fails the batch (TODO: isolate).
- `Signal.message` is neutral English shown to staff. It must describe a screening signal and
  suggest a re-test or lab sample. It must not name an adulterant or imply fraud, and nothing
  downstream rejects milk or changes payment because of it.
- `(record_id, scorer name, signal.kind)` is unique: re-scoring the same record cannot duplicate alerts.
  Bump `version` when the model changes; it is stored on every alert for later audit.

Selecting a scorer

`DCS_SCORER="package.module:attr"` where `attr` is a scorer instance, a class, or a zero-arg factory.
Default: `dcs_api.scoring:DeviationScorer` (robust z-score per farmer, needs >= 5 prior records).

Optional society context

A scorer that needs the whole society (the farmer engine compares each farmer with the society's
same-day common mode) sets `needs_society_history = True` and accepts a keyword
`society_history`. The API then passes every record of the society (all farmers, both shifts) from the
last `society_lookback_days` days (default 60) up to and including the record's own day, oldest first,
tenant-scoped, one query per society-day per batch. It includes the record itself and same-day peers
(they are the common mode) and never anything later than that day. `RecordView` carries optional
`society_id` and `day` for this. Scorers without the flag are called exactly as before.

## Using `farmer_screening` (implemented)

`dcs_api/farmer_screening_adapter.py` wraps `farmer_screening.engine.ScreeningEngine`:

```bash
pip install -r requirements-farmer.txt          # numpy, pandas (make install does this)
export DCS_SCORER=dcs_api.farmer_screening_adapter:build
```

(`farmer_screening` is imported from the installed package, or from the repository root when running from a
checkout. The Docker image only contains `apps/`, so it keeps the stub unless the package is added to the image.)

What it does

- Walk-forward and per society: a farmer-day is scored only from that farmer's earlier readings and the
  same-day cross-section of the society; nothing after the record's day is used (tested).
- Abstains (returns no signals) until the society has more than `warmup_days` (14) days of records and at
  least `min_established_for_prior` (8) farmers. This is why the **stub stays the default**: a new society
  gets stub alerts from its 6th record per farmer, and farmer-engine alerts only after about three weeks.
  Back-load history through `POST /v1/collections/batch` (any `collected_at`) before switching a society.
- Alert cap and ranking come from the engine (`cap_per_day`, default 5 per society per day, ranked by
  score). Each alert has a plain-language reason, a non-punitive action (`re-test` or `send lab sample`,
  mapped to severity `watch` / `review`) and the SNF/CLR caveat where relevant. No reject action exists.
- `Signal.details` holds the reason codes, rank, action, cold-start flag, society-shift flag and the
  percentage movement against the farmer's usual.

Known limits

- The engine scores farmer-days, so the alert is attached to the farmer's latest record that day (PM if both
  shifts are present). If the AM record is synced and scored before the PM record, the day can raise a
  second alert when PM arrives.
- Society-wide shift notices are not separate alerts (alerts are farmer-scoped); an individual alert on such a
  day carries a note and `details["society_shift_day"]`.
- One engine run per society-day (cached) over up to 60 days of that society's records: fine for a few hundred
  farmers; move to an incremental/stateful engine before hosting many large societies.
- Calibration and false-alarm review per `docs/field-pilot.md` is still required before any alert is shown to
  a secretary in a pilot. All farmer-engine numbers are synthetic.
