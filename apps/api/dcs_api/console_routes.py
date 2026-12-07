"""Endpoints that serve the web console: overview, societies, devices, drift, reference readings and screening runs.

Every query goes through security.scoped(). Cross-tenant ids look like 404. State changes are audited."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import analytics, drift_service, run_service
from .models import CollectionRecord, ReferenceReading, ScreeningRun, Society
from .out_schemas import (
    DevicesOut,
    DriftOut,
    OverviewOut,
    ReferenceReadingIn,
    ReferenceReadingOut,
    RunDetail,
    RunsOut,
    RunSummary,
    SocietiesOut,
)
from .repo_import import RepoModuleUnavailable, import_repo_module
from .security import Principal, audit, get_db, require, scoped

router = APIRouter(prefix="/v1")
qa = require("union_qa")
society_staff = require("union_qa", "dcs_secretary", "device")
qa_or_lab = require("union_qa", "lab")
lab = require("lab")

Days = Query(30, ge=1, le=365, description="Length of the reporting window in days, ending on `as_of`")
AsOf = Query(None, description="Last day of the window. Default: today (UTC). Use it for reproducible reports.")


def _names(db: Session, p: Principal) -> dict[str, str]:
    return {s.id: s.name for s in db.scalars(select(Society).where(Society.union_id == p.union_id))}


@router.get("/overview", response_model=OverviewOut)
def get_overview(days: int = Days, as_of: date | None = AsOf, p: Principal = Depends(qa), db: Session = Depends(get_db)):
    return analytics.overview(db, p, days, as_of or analytics.today_utc(), _names(db, p))


@router.get("/societies", response_model=SocietiesOut)
def get_societies(days: int = Days, as_of: date | None = AsOf, p: Principal = Depends(qa), db: Session = Depends(get_db)):
    try:
        pipeline = import_repo_module("pipeline")
        infer = pipeline.infer_milk_class
    except RepoModuleUnavailable:
        def infer(_fat, _clr):  # the class stays unknown without the engine
            return None
    rows = analytics.societies(db, p, days, as_of or analytics.today_utc(), infer)
    latest = _latest_done_run(db, p)
    if latest is not None:  # a class that the latest run supplied or inferred (with baselines) wins over the rough guess
        by_code = {s["dcs"]: s for s in (latest.result or {}).get("societies", [])}
        for r in rows:
            hit = by_code.get(r.code)
            if hit and hit.get("milk_class"):
                r.milk_class, r.milk_class_source = hit["milk_class"], hit.get("milk_class_source")
    return SocietiesOut(days=days, baseline_days=analytics.BASELINE_DAYS,
                        min_baseline_readings=analytics.MIN_BASELINE_READINGS, societies=rows)


@router.get("/devices", response_model=DevicesOut)
def get_devices(p: Principal = Depends(society_staff), db: Session = Depends(get_db)):
    """Society-bound keys see the devices of their own society only (security.scoped)."""
    return DevicesOut(devices=analytics.devices(db, p))


# ---------------------------------------------------------------- drift
@router.get("/drift", response_model=DriftOut)
def get_drift(days: int = Query(90, ge=7, le=365), as_of: date | None = AsOf, society_id: str | None = None,
              p: Principal = Depends(qa_or_lab), db: Session = Depends(get_db)):
    if society_id is not None and db.scalar(select(Society.id).where(Society.id == society_id, Society.union_id == p.union_id)) is None:
        raise HTTPException(404, "Not found")
    try:
        return drift_service.compute_drift(db, p, days, as_of or analytics.today_utc(), society_id)
    except RepoModuleUnavailable:
        raise HTTPException(503, "The drift method is not installed on this server") from None


def _ref_out(r: ReferenceReading, code: str, duplicate: bool | None = None) -> ReferenceReadingOut:
    return ReferenceReadingOut(id=r.id, society_id=r.society_id, society_code=code, record_id=r.record_id, day=r.day.isoformat(),
                               source=r.source, ref_fat_pct=r.ref_fat_pct, ref_snf_pct=r.ref_snf_pct, lab_ref=r.lab_ref,
                               duplicate=duplicate)


@router.post("/reference-readings", status_code=201, response_model=ReferenceReadingOut)
def post_reference_reading(body: ReferenceReadingIn, p: Principal = Depends(lab), db: Session = Depends(get_db)):
    """A lab or plant value for the same milk as one collection record. It feeds the drift method."""
    if body.ref_fat_pct is None and body.ref_snf_pct is None:
        raise HTTPException(422, "Give ref_fat_pct, ref_snf_pct or both")
    soc = db.scalar(select(Society).where(Society.union_id == p.union_id, Society.code == body.society_code))
    if soc is None:
        raise HTTPException(404, "Unknown society_code")
    recs = list(db.scalars(scoped(select(CollectionRecord).where(
        CollectionRecord.society_id == soc.id, CollectionRecord.farmer_code == body.farmer_code,
        CollectionRecord.day == body.day, CollectionRecord.shift == body.shift), CollectionRecord, p).limit(2)))
    if not recs:
        raise HTTPException(404, "No collection record matches that society, farmer, day and shift")
    if len(recs) > 1:
        raise HTTPException(409, "More than one record matches; the reading cannot be paired with one of them")
    rec = recs[0]
    if body.id:
        prior = db.get(ReferenceReading, body.id)
        if prior is not None:
            if prior.union_id != p.union_id or prior.record_id != rec.id:
                raise HTTPException(409, "id_unavailable")
            return _ref_out(prior, soc.code, True)
    r = ReferenceReading(union_id=p.union_id, society_id=soc.id, device_id=rec.device_id, record_id=rec.id, day=rec.day,
                         source=body.source, ref_fat_pct=body.ref_fat_pct, ref_snf_pct=body.ref_snf_pct,
                         lab_ref=body.lab_ref, note=body.note, created_by_key=p.key_id,
                         **({"id": body.id} if body.id else {}))
    db.add(r)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This record already has a reference reading from this source") from None
    audit(db, p, "reference_reading.create", "reference_reading", r.id, soc.id,
          {"source": body.source, "has_fat": body.ref_fat_pct is not None, "has_snf": body.ref_snf_pct is not None})
    db.commit()
    return _ref_out(r, soc.code)


@router.get("/reference-readings", response_model=list[ReferenceReadingOut])
def list_reference_readings(limit: int = Query(100, ge=1, le=500), p: Principal = Depends(qa_or_lab),
                            db: Session = Depends(get_db)):
    codes = {s.id: s.code for s in db.scalars(select(Society).where(Society.union_id == p.union_id))}
    rows = db.scalars(scoped(select(ReferenceReading).order_by(ReferenceReading.received_at.desc()).limit(limit),
                             ReferenceReading, p))
    return [_ref_out(r, codes.get(r.society_id, "")) for r in rows]


# ---------------------------------------------------------------- screening runs
def _latest_done_run(db: Session, p: Principal) -> ScreeningRun | None:
    return db.scalar(select(ScreeningRun).where(ScreeningRun.union_id == p.union_id, ScreeningRun.status == "done")
                     .order_by(ScreeningRun.file_year.desc(), ScreeningRun.file_month.desc(), ScreeningRun.created_at.desc()).limit(1))


@router.post("/screening-runs", status_code=202, response_model=RunSummary)
async def create_screening_run(request: Request, background: BackgroundTasks, file: UploadFile = File(...),
                               p: Principal = Depends(qa), db: Session = Depends(get_db)):
    """Upload one monthly collection workbook. The engine runs after the reply; poll GET /v1/screening-runs/{id}."""
    settings = request.app.state.settings
    data = await file.read(settings.max_workbook_bytes + 1)
    safe, facility, year, month = run_service.check_upload(file.filename, data, settings.max_workbook_bytes,
                                                            settings.max_workbook_unpacked_bytes)
    busy = db.scalar(select(func.count()).select_from(ScreeningRun).where(
        ScreeningRun.union_id == p.union_id, ScreeningRun.status.in_(("queued", "running"))))
    if busy:
        raise HTTPException(409, "Another run for this union is still in progress")
    same = db.scalar(select(func.count()).select_from(ScreeningRun).where(
        ScreeningRun.union_id == p.union_id, ScreeningRun.facility == facility, ScreeningRun.file_year == year,
        ScreeningRun.file_month == month, ScreeningRun.status == "done"))
    if same:
        raise HTTPException(409, "This facility and month were already screened")
    run = ScreeningRun(union_id=p.union_id, filename=safe, facility=facility, file_year=year, file_month=month,
                       size_bytes=len(data), file_sha256=run_service.file_digest(data), created_by_key=p.key_id)
    db.add(run)
    db.flush()
    audit(db, p, "screening_run.create", "screening_run", run.id, None,
          {"facility": facility, "year": year, "month": month, "size_bytes": len(data), "sha256": run.file_sha256})
    db.commit()
    background.add_task(run_service.execute_run, request.app.state.session_factory, run.id, data)
    return run_service.summary_of(run)


@router.get("/screening-runs", response_model=RunsOut)
def list_screening_runs(p: Principal = Depends(qa), db: Session = Depends(get_db)):
    rows = db.scalars(select(ScreeningRun).where(ScreeningRun.union_id == p.union_id)
                      .order_by(ScreeningRun.created_at.desc()).limit(100))
    return RunsOut(runs=[run_service.summary_of(r) for r in rows])


@router.get("/screening-runs/{run_id}", response_model=RunDetail)
def get_screening_run(run_id: str, p: Principal = Depends(qa), db: Session = Depends(get_db)):
    run = db.scalar(select(ScreeningRun).where(ScreeningRun.id == run_id, ScreeningRun.union_id == p.union_id))
    if run is None:
        raise HTTPException(404, "Not found")
    return run_service.detail_of(run)
