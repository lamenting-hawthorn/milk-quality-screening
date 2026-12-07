"""Analyser drift from AMCU readings against stored reference readings (method M4, experiments/drift.py).

An AMCU reading is the fat and SNF stored on a collection record. A reference reading is a lab or plant value for
the SAME milk, stored in `reference_readings`. One source (lab by default, or plant) is used per call, so the two are never mixed. Pairs are grouped per society and analyser (device), averaged per day,
and monitored with the two-sided CUSUM of the M4 method. A flag means "check calibration"; it does not say that the
analyser is wrong, because the reference method has its own error."""
from __future__ import annotations

import math
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CollectionRecord, Device, ReferenceReading, Society
from .out_schemas import DriftOut, DriftPoint, DriftUnitOut
from .repo_import import import_repo_module
from .security import Principal, scoped

CAVEAT = ("Bias is analyser minus reference, so it includes the error of the reference method. "
          "A flag means check the calibration. It does not prove that the analyser is faulty.")


def _num(x) -> float | None:
    if x is None:
        return None
    x = float(x)
    return x if math.isfinite(x) else None


def compute_drift(db: Session, p: Principal, days: int, as_of: date, society_id: str | None = None, *,
                  source: str = "lab") -> DriftOut:
    drift = import_repo_module("experiments.drift")
    pd = import_repo_module("pandas")
    since = as_of - timedelta(days=days - 1)
    q = (select(ReferenceReading, CollectionRecord)
         .join(CollectionRecord, CollectionRecord.id == ReferenceReading.record_id)
         .where(ReferenceReading.day >= since, ReferenceReading.day <= as_of, ReferenceReading.source == source))
    q = scoped(q, ReferenceReading, p, society_id)
    rows = db.execute(q).all()
    thresholds = dict(drift.DEFAULT_THRESHOLDS)
    if not rows:
        return DriftOut(method="cusum", days=days, thresholds=thresholds, pairs_total=0, units=[], caveat=CAVEAT)
    socs = {s.id: s for s in db.scalars(select(Society).where(Society.union_id == p.union_id))}
    devs = {d.id: d for d in db.scalars(select(Device).where(Device.union_id == p.union_id))}
    recs = []
    for ref, rec in rows:
        recs.append({"date": ref.day.isoformat(), "dcs": rec.society_id, "device": rec.device_id,
                     "amcu_fat": rec.fat_pct, "ref_fat": ref.ref_fat_pct if ref.ref_fat_pct is not None else math.nan,
                     "amcu_snf": rec.snf_pct, "ref_snf": ref.ref_snf_pct if ref.ref_snf_pct is not None else math.nan})
    frame = pd.DataFrame(recs)
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    units: list[DriftUnitOut] = []
    for (sid, did), group in frame.groupby(["dcs", "device"], sort=True):
        soc, dev = socs.get(sid), devs.get(did)
        for metric in ("fat", "snf"):
            diff = (group[f"amcu_{metric}"] - group[f"ref_{metric}"]).dropna()
            if diff.empty:
                continue
            daily = diff.groupby(group.loc[diff.index, "date"]).mean()
            label = f"{soc.code if soc else sid[:8]}/{dev.label if dev else did[:8]}"
            res = drift.monitor_series(label, metric, daily, thresholds[metric])
            units.append(DriftUnitOut(
                unit=label, society_id=sid, society_code=soc.code if soc else "", society_name=soc.name if soc else "",
                device_id=did, device_label=dev.label if dev else "", metric=metric, days_observed=res.days_observed,
                pairs=int(len(diff)), sigma=_num(res.sigma), threshold=res.threshold,
                overall_mean_bias=_num(res.overall_mean_bias), flagged=bool(res.flagged),
                detection_date=res.detection_date, onset_estimate_date=res.onset_estimate_date,
                days_onset_to_detection=res.days_onset_to_detection, bias_estimate=_num(res.bias_estimate),
                ci_low=_num(res.ci_low), ci_high=_num(res.ci_high), prob_exceeds_threshold=_num(res.prob_exceeds_threshold),
                series=[DriftPoint(date=d.strftime("%Y-%m-%d"), bias=round(float(v), 4)) for d, v in daily.sort_index().items()]))
    units.sort(key=lambda u: (not u.flagged, u.unit, u.metric))
    return DriftOut(method="cusum", days=days, thresholds=thresholds, pairs_total=len(rows), units=units, caveat=CAVEAT)
