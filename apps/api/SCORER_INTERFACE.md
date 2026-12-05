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

Wiring `farmer_screening` (when it exists) is a small adapter, for example in `dcs_api/farmer_screening_adapter.py`:

```python
class FarmerScreeningScorer:
    name = "farmer_screening"; version = farmer_screening.__version__
    def score(self, record, history):
        result = farmer_screening.screen(to_frame(history), to_row(record))   # real API TBD
        return [Signal(kind=s.code, severity=map_severity(s), score=s.score,
                       message=s.neutral_text, details=s.evidence) for s in result.signals]
def build(): return FarmerScreeningScorer()
```
then `DCS_SCORER=dcs_api.farmer_screening_adapter:build`. Open items for that integration:
batch scoring (the real package is likely period-based, not per-record), seasonal baselines
across societies (needs a union-level read path), and calibration/false-alarm review per
`docs/field-pilot.md` before any alert is shown to a secretary in a pilot.
