from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import hashing, receipts, services
from .models import (
    Alert,
    AlertEvent,
    AuditLog,
    CollectionRecord,
    Device,
    Farmer,
    LabResult,
    Notification,
    RapidTest,
    Sample,
    Society,
    utcnow,
)
from .out_schemas import (
    AlertOut,
    AuditOut,
    ChainReportOut,
    CollectionOut,
    ExtractionOut,
    FarmerCodeOut,
    FarmerOut,
    LabResultCreated,
    LabResultOut,
    MeOut,
    RapidTestOut,
    ReceiptOut,
    SampleOut,
)
from .schemas import ActionIn, Analyte, BatchIn, DocType, FarmerIn, LabResultIn, RapidResult, SampleIn
from .security import Principal, audit, current_principal, get_db, get_scoped, require, scoped
from .vision_service import VisionUnavailable

router = APIRouter(prefix="/v1")

secretary = require("device", "dcs_secretary")
secretary_or_qa = require("device", "dcs_secretary", "union_qa")
farmer_admin = require("dcs_secretary", "union_qa")  # the PWA only reads farmers; bare device keys cannot create them
qa = require("union_qa")
lab = require("lab")
extractor = require("device", "dcs_secretary", "lab")  # the lab reads its own printouts; union_qa does not scan photos


# ---------------------------------------------------------------- whoami / farmers
@router.get("/me", response_model=MeOut, response_model_exclude_unset=True)
def me(request: Request, p: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    soc = db.get(Society, p.society_id) if p.society_id else None
    return {"role": p.role, "union_id": p.union_id, "society_id": p.society_id, "device_id": p.device_id,
            "society_name": soc.name if soc else None,
            # Only union QA may ask for reports, so only that role is told which providers this server allows.
            "enabled_report_providers": list(request.app.state.settings.report_providers) if p.role == "union_qa" else []}


def _farmer_out(f: Farmer) -> dict:
    return {"id": f.id, "society_id": f.society_id, "code": f.code, "name": f.name, "phone": f.phone,
            "language": f.language, "notify_consent": f.notify_consent, "active": f.active}


@router.get("/farmers", response_model=list[FarmerOut], response_model_exclude_unset=True)
def list_farmers(society_id: str | None = None, p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    rows = db.scalars(scoped(select(Farmer).order_by(Farmer.code), Farmer, p, society_id)).all()
    return [_farmer_out(f) for f in rows]


@router.get("/farmers/codes", response_model=list[FarmerCodeOut], response_model_exclude_unset=True)
def list_farmer_codes(society_id: str | None = None, p: Principal = Depends(secretary_or_qa),
                      db: Session = Depends(get_db)):
    """The same farmers as GET /v1/farmers, but only id, society, code, language and the consent flag. Names and phones stay on the server."""
    rows = db.scalars(scoped(select(Farmer).order_by(Farmer.code), Farmer, p, society_id)).all()
    return [{"id": f.id, "society_id": f.society_id, "code": f.code, "language": f.language,
             "notify_consent": f.notify_consent} for f in rows]


@router.post("/farmers", status_code=201, response_model=FarmerOut, response_model_exclude_unset=True)
def create_farmer(body: FarmerIn, p: Principal = Depends(farmer_admin), db: Session = Depends(get_db)):
    society_id = p.society_id or body.society_id
    if not society_id or db.scalar(select(Society.id).where(Society.id == society_id, Society.union_id == p.union_id)) is None:
        raise HTTPException(422, "society_id required and must belong to your union")
    f = Farmer(union_id=p.union_id, society_id=society_id, **body.model_dump(exclude={"society_id"}))
    db.add(f)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Farmer code already exists in this society")
    audit(db, p, "farmer.create", "farmer", f.id, society_id, {"code": f.code})
    db.commit()
    return _farmer_out(f)


# ---------------------------------------------------------------- collections
@router.post("/collections/batch")
def ingest(body: BatchIn, request: Request, p: Principal = Depends(secretary), db: Session = Depends(get_db)):
    if p.device_id is None or p.society_id is None:
        raise HTTPException(403, "This key is not bound to a device; ingestion needs a device-bound key")
    hook = request.app.state.decision
    flush = getattr(hook, "flush_audit", None)
    try:
        out = services.ingest_batch(db, p, body.records, request.app.state.scorer, hook)
        audit(db, p, "collections.ingest", "device", p.device_id, p.society_id,
              {"received": len(body.records), "created": out["created"], "alerts_created": out["alerts_created"],
               "statuses": _count([r["status"] for r in out["results"]]),
               **({"decision_layer": out["decision"]} if out.get("decision") else {})})
        db.commit()
    except BaseException:
        if flush is not None:
            db.rollback()
            flush(db, "rolled_back")  # the decision happened but its alert was not stored
        raise
    if flush is not None:  # only now is it true that the alerts these decisions describe exist
        flush(db, "committed")
    return out


@router.get("/device/seq")
def device_seq(p: Principal = Depends(secretary), db: Session = Depends(get_db)):
    """Highest device_seq the server has accepted for the CALLING device (null if none).

    Lets a client whose local counter was lost (cleared storage, reinstall) resume above it.
    Scoped to the key's own device; never reveals another device's sequence.
    """
    if p.device_id is None:
        raise HTTPException(403, "This key is not bound to a device")
    top = db.scalar(select(func.max(CollectionRecord.device_seq)).where(CollectionRecord.device_id == p.device_id))
    return {"device_id": p.device_id, "max_device_seq": top}


def _count(xs: list[str]) -> dict[str, int]:
    d: dict[str, int] = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


def _rec_out(r: CollectionRecord) -> dict:
    return {"id": r.id, "society_id": r.society_id, "device_id": r.device_id, "farmer_code": r.farmer_code,
            "shift": r.shift, "collected_at": r.collected_at.isoformat(), "day": r.day.isoformat(),
            "device_seq": r.device_seq, "quantity_l": r.quantity_l, "fat_pct": r.fat_pct, "snf_pct": r.snf_pct,
            "clr": r.clr, "amount_inr": r.amount_inr, "source": r.source, "chain_index": r.chain_index,
            "record_hash": r.record_hash, "received_at": r.received_at.isoformat()}


@router.get("/collections", response_model=list[CollectionOut], response_model_exclude_unset=True)
def list_collections(day: date | None = None, shift: str | None = None, farmer_code: str | None = None,
                     society_id: str | None = None, limit: int = Query(500, le=2000),
                     p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    q = scoped(select(CollectionRecord), CollectionRecord, p, society_id)
    if day:
        q = q.where(CollectionRecord.day == day)
    if shift:
        q = q.where(CollectionRecord.shift == shift)
    if farmer_code:
        q = q.where(CollectionRecord.farmer_code == farmer_code)
    # The limit keeps the NEWEST rows. The reply is ordered by when the milk was collected (oldest first),
    # not by when the batch happened to sync.
    q = q.order_by(CollectionRecord.collected_at.desc(), CollectionRecord.device_seq.desc()).limit(limit)
    return [_rec_out(r) for r in reversed(db.scalars(q).all())]


@router.get("/collections/verify-chain", response_model=ChainReportOut, response_model_exclude_unset=True)
def verify_chain(device_id: str | None = None, p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    dev_id = device_id or p.device_id
    if not dev_id:
        raise HTTPException(422, "device_id required")
    dev = db.scalar(scoped(select(Device).where(Device.id == dev_id), Device, p))
    if dev is None:
        raise HTTPException(404, "Not found")
    rows = db.scalars(select(CollectionRecord).where(CollectionRecord.device_id == dev.id)
                      .order_by(CollectionRecord.chain_index)).all()
    return {"device_id": dev.id, **hashing.verify_chain(list(rows))}


# ---------------------------------------------------------------- alerts
def _alert_out(a: Alert, events: list[AlertEvent] | None = None) -> dict:
    d = {"id": a.id, "society_id": a.society_id, "farmer_id": a.farmer_id, "record_id": a.record_id,
         "day": a.day.isoformat(), "shift": a.shift, "kind": a.kind, "severity": a.severity, "score": a.score,
         "message": a.message, "details": a.details, "status": a.status, "resolution": a.resolution,
         "sample_id": a.sample_id, "scorer": a.scorer, "scorer_version": a.scorer_version,
         "decision": (a.details or {}).get("decision_layer"),
         "created_at": a.created_at.isoformat(), "updated_at": a.updated_at.isoformat()}
    if events is not None:
        d["events"] = [{"id": e.id, "action": e.action, "from": e.from_status, "to": e.to_status, "note": e.note,
                        "actor_role": e.actor_role, "at": e.created_at.isoformat()} for e in events]
    return d


@router.get("/alerts", response_model=list[AlertOut], response_model_exclude_unset=True)
def list_alerts(day: date | None = None, status: str | None = None, society_id: str | None = None,
                p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    q = scoped(select(Alert), Alert, p, society_id)
    if day:
        q = q.where(Alert.day == day)
    if status:
        q = q.where(Alert.status.in_(status.split(",")))
    return [_alert_out(a) for a in db.scalars(q.order_by(Alert.day.desc(), Alert.score.desc()))]


@router.get("/alerts/{alert_id}", response_model=AlertOut, response_model_exclude_unset=True)
def get_alert(alert_id: str, p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    a = get_scoped(db, Alert, alert_id, p)
    ev = db.scalars(select(AlertEvent).where(AlertEvent.alert_id == a.id).order_by(AlertEvent.created_at)).all()
    return _alert_out(a, list(ev))


# action -> {from_status: to_status}
_TRANSITIONS = {
    "acknowledge": {"open": "acknowledged"},
    "request_retest": {"open": "retest_pending", "acknowledged": "retest_pending"},
    "lab_sample_taken": {"open": "lab_pending", "acknowledged": "lab_pending", "retest_pending": "lab_pending"},
    "resolve": {"open": "resolved", "acknowledged": "resolved", "retest_pending": "resolved", "lab_pending": "resolved"},
    "reopen": {"resolved": "open"},
}
_ACTION_ROLES = {"reopen": ("union_qa",)}


@router.post("/alerts/{alert_id}/actions", response_model=AlertOut, response_model_exclude_unset=True)
def alert_action(alert_id: str, body: ActionIn, p: Principal = Depends(secretary_or_qa),
                 db: Session = Depends(get_db)):
    if p.role not in _ACTION_ROLES.get(body.action, ("device", "dcs_secretary", "union_qa")):
        raise HTTPException(403, f"Role '{p.role}' may not '{body.action}'")
    a = get_scoped(db, Alert, alert_id, p)
    prior = db.get(AlertEvent, body.action_id)
    if prior is not None:  # idempotent retry from an offline queue
        if prior.alert_id != a.id or prior.union_id != p.union_id:
            raise HTTPException(409, "action_id already used")
        return {**_alert_out(a), "idempotent_replay": True}
    to = _TRANSITIONS[body.action].get(a.status)
    if to is None:
        raise HTTPException(409, f"Cannot '{body.action}' while alert is '{a.status}'")
    if body.action == "resolve" and not body.resolution:
        raise HTTPException(422, "resolution is required to resolve an alert")
    if body.action == "lab_sample_taken":
        sid = body.sample_id or f"S-{a.day:%Y%m%d}-{a.id[:6].upper()}"
        if db.scalar(select(Sample.id).where(Sample.union_id == p.union_id, Sample.sample_id == sid)):
            raise HTTPException(409, "sample_id already registered")
        db.add(Sample(union_id=a.union_id, society_id=a.society_id, sample_id=sid, farmer_id=a.farmer_id,
                      record_id=a.record_id, alert_id=a.id, taken_by_key=p.key_id, note=body.note))
        a.sample_id = sid
    db.add(AlertEvent(id=body.action_id, alert_id=a.id, union_id=a.union_id, society_id=a.society_id,
                      action=body.action, from_status=a.status, to_status=to, note=body.note,
                      actor_key_id=p.key_id, actor_role=p.role))
    audit(db, p, f"alert.{body.action}", "alert", a.id, a.society_id,
          {"from": a.status, "to": to, "resolution": body.resolution, "sample_id": a.sample_id})
    a.status, a.updated_at = to, utcnow()
    if body.action == "resolve":
        a.resolution = body.resolution
    if body.action == "reopen":
        a.resolution = None
    db.commit()
    return _alert_out(a)


# ---------------------------------------------------------------- rapid tests
_MAGIC = {b"\xff\xd8\xff": ("image/jpeg", "jpg"), b"\x89PNG": ("image/png", "png"), b"RIFF": ("image/webp", "webp")}
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")


def _rt_out(t: RapidTest) -> dict:
    return {"id": t.id, "society_id": t.society_id, "farmer_code": t.farmer_code, "record_id": t.record_id,
            "alert_id": t.alert_id, "analyte": t.analyte, "result": t.result, "tested_at": t.tested_at.isoformat(),
            "kit_lot": t.kit_lot, "note": t.note, "has_photo": bool(t.photo_path), "photo_sha256": t.photo_sha256,
            "proposed_reading": _proposed_reading_out(t)}


def _proposed_reading_out(t: RapidTest) -> dict | None:
    """Machine proposal stored beside the human result; `agrees` is informational and never changes `result`."""
    r = t.strip_reading
    if not r:
        return None
    return {**r, "agrees_with_entered_result": (r.get("result") == t.result) if r.get("result") in ("positive", "negative") and
            t.result in ("positive", "negative") else None}


@router.post("/rapid-tests", status_code=201)
async def post_rapid_test(
    request: Request,
    id: str = Form(...), analyte: Analyte = Form(...), result: RapidResult = Form(...),
    tested_at: datetime = Form(...), farmer_code: str | None = Form(None), record_id: str | None = Form(None),
    alert_id: str | None = Form(None), kit_lot: str | None = Form(None), note: str | None = Form(None),
    read_strip: bool = Form(False),  # optional: run the strip reader on the photo; stored as a PROPOSAL only
    photo: UploadFile | None = File(None),
    p: Principal = Depends(secretary), db: Session = Depends(get_db),
):
    if not _UUID_RE.match(id):
        raise HTTPException(422, "id must be a UUID")
    if tested_at.tzinfo is None:
        raise HTTPException(422, "tested_at must include a timezone offset")
    if p.society_id is None:
        raise HTTPException(403, "Key not bound to a society")
    digest = hashlib.sha256(json.dumps(
        [id, analyte, result, tested_at.astimezone(timezone.utc).isoformat(), farmer_code, record_id, alert_id, kit_lot, note],
        separators=(",", ":")).encode()).hexdigest()
    existing = db.get(RapidTest, id)
    if existing is not None:
        if existing.union_id != p.union_id or existing.society_id != p.society_id:
            raise HTTPException(409, "id_unavailable")
        if existing.payload_digest != digest:
            raise HTTPException(409, "rapid test id already stored with different content")
        # Late photo on a retry is allowed if none stored yet.
        if photo is not None and not existing.photo_path:
            data = await _store_photo(request, db, existing, photo)
            if read_strip:
                await _attach_strip_reading(request, existing, data)
            db.commit()
        return {**_rt_out(existing), "duplicate": True}

    farmer = None
    if farmer_code:
        farmer = db.scalar(select(Farmer).where(Farmer.society_id == p.society_id, Farmer.code == farmer_code))
        if farmer is None:
            raise HTTPException(422, "unknown farmer_code")
    if record_id:
        get_scoped(db, CollectionRecord, record_id, p)
    if alert_id:
        get_scoped(db, Alert, alert_id, p)
    t = RapidTest(id=id, union_id=p.union_id, society_id=p.society_id, farmer_id=farmer.id if farmer else None,
                  farmer_code=farmer_code, record_id=record_id, alert_id=alert_id, analyte=analyte, result=result,
                  tested_at=tested_at, kit_lot=kit_lot, note=note, payload_digest=digest, created_by_key=p.key_id)
    db.add(t)
    if photo is not None:
        data = await _store_photo(request, db, t, photo)
        if read_strip:
            await _attach_strip_reading(request, t, data)
    audit(db, p, "rapid_test.create", "rapid_test", id, p.society_id,
          {"analyte": analyte, "result": result, "has_photo": photo is not None,
           "strip_reading": _audit_reading(t.strip_reading)})
    db.commit()
    return _rt_out(t)


def _audit_reading(r: dict | None) -> dict | None:
    return None if not r else {"status": r.get("status"), "result": r.get("result"), "confidence": r.get("confidence"),
                               "kit_id": r.get("kit_id"), "calibrated": r.get("calibrated")}


async def _attach_strip_reading(request: Request, t: RapidTest, data: bytes) -> None:
    """Run the optional strip reader. Failure or absence never blocks saving the human-entered result."""
    svc = request.app.state.vision
    if not svc.enabled or not svc.acquire():
        return
    try:
        t.strip_reading = await run_in_threadpool(svc.read_strip, data, t.analyte)
    finally:
        svc.release()


def _read_image_bytes(photo: UploadFile, max_bytes: int) -> bytes:
    data = photo.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(413, "Photo too large")
    kind = next((v for k, v in _MAGIC.items() if data.startswith(k)), None)
    if kind is None or (kind[1] == "webp" and data[8:12] != b"WEBP"):
        raise HTTPException(415, "Photo must be JPEG, PNG or WebP")
    return data


async def _store_photo(request: Request, db: Session, t: RapidTest, photo: UploadFile) -> bytes:
    settings = request.app.state.settings
    data = await photo.read(settings.max_photo_bytes + 1)
    if len(data) > settings.max_photo_bytes:
        raise HTTPException(413, "Photo too large")
    kind = next((v for k, v in _MAGIC.items() if data.startswith(k)), None)
    if kind is None or (kind[1] == "webp" and data[8:12] != b"WEBP"):
        raise HTTPException(415, "Photo must be JPEG, PNG or WebP")
    rel = Path(t.union_id) / t.society_id / f"{t.id}.{kind[1]}"  # server-chosen name only
    path = settings.media_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    t.photo_path, t.photo_content_type = str(rel), kind[0]
    t.photo_sha256 = hashlib.sha256(data).hexdigest()
    return data


@router.get("/rapid-tests", response_model=list[RapidTestOut], response_model_exclude_unset=True)
def list_rapid_tests(farmer_code: str | None = None, alert_id: str | None = None, society_id: str | None = None,
                     p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    q = scoped(select(RapidTest), RapidTest, p, society_id)
    if farmer_code:
        q = q.where(RapidTest.farmer_code == farmer_code)
    if alert_id:
        q = q.where(RapidTest.alert_id == alert_id)
    return [_rt_out(t) for t in db.scalars(q.order_by(RapidTest.tested_at.desc()).limit(500))]


@router.get("/rapid-tests/{test_id}/photo")
def rapid_test_photo(test_id: str, request: Request, p: Principal = Depends(secretary_or_qa),
                     db: Session = Depends(get_db)):
    t = get_scoped(db, RapidTest, test_id, p)
    if not t.photo_path:
        raise HTTPException(404, "No photo")
    return FileResponse(request.app.state.settings.media_dir / t.photo_path, media_type=t.photo_content_type,
                        headers={"X-Content-Type-Options": "nosniff"})


# ---------------------------------------------------------------- photo extraction (proposals only)
@router.post("/extractions", response_model=ExtractionOut, response_model_exclude_unset=True)
def propose_extraction(
    request: Request,
    doc_type: DocType = Form("auto"),
    photo: UploadFile = File(...),
    p: Principal = Depends(extractor),
    db: Session = Depends(get_db),
):
    """Read a photo of a receipt slip / register page / lab printout / sample label and return PROPOSED field values.

    Nothing is saved as a record: the secretary reviews, edits and confirms in the normal entry flow. The photo is not
    stored. The audit log records who asked, the document type, backend, photo hash and counts, never the values.
    """
    if p.society_id is None and p.role != "lab":
        raise HTTPException(403, "Key not bound to a society")
    svc = request.app.state.vision
    if not svc.enabled:
        raise HTTPException(503, "Photo extraction is disabled on this server")
    data = _read_image_bytes(photo, request.app.state.settings.max_photo_bytes)
    if not svc.acquire():
        raise HTTPException(429, "Extraction is busy; try again in a moment")
    try:
        result = svc.extract(data, doc_type)
    except VisionUnavailable as exc:
        raise HTTPException(503, f"Photo extraction is not available: {exc}")
    except (ValueError, OSError) as exc:  # undecodable / oversized image
        raise HTTPException(422, f"Could not read the image: {exc}")
    finally:
        svc.release()
    if p.society_id is not None:  # a lab key has no society, so there is no farmer list to check
        _flag_unknown_farmers(db, p, result)
    out = result.to_dict()
    out["photo_sha256"] = hashlib.sha256(data).hexdigest()
    audit(db, p, "extraction.propose", "photo", out["photo_sha256"], p.society_id,
          {"doc_type": out["doc_type"], "backend": out["backend"], "summary": out["summary"]})
    db.commit()
    return out


def _flag_unknown_farmers(db: Session, p: Principal, result) -> None:
    """Farmer codes are checked against THIS society only (tenant-scoped); unknown ones need a human look."""
    fields = []
    if "farmer_id" in result.fields:
        fields.append(result.fields["farmer_id"])
    fields += [row["farmer_id"] for row in result.rows if "farmer_id" in row]
    codes = {f.value for f in fields if f.value is not None}
    if not codes:
        return
    known = set(db.scalars(select(Farmer.code).where(Farmer.society_id == p.society_id, Farmer.union_id == p.union_id,
                                                      Farmer.code.in_(codes))))
    for f in fields:
        if f.value is not None and f.value not in known:
            f.issues.append("unknown_farmer_code")
            f.status = "review"


# ---------------------------------------------------------------- samples & lab results
@router.post("/samples", status_code=201)
def create_sample(body: SampleIn, p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    if p.society_id is None:
        raise HTTPException(422, "Use a society-bound key (or create the sample from an alert action)")
    farmer = None
    if body.farmer_code:
        farmer = db.scalar(select(Farmer).where(Farmer.society_id == p.society_id, Farmer.code == body.farmer_code))
        if not farmer:
            raise HTTPException(422, "unknown farmer_code")
    if body.record_id:
        get_scoped(db, CollectionRecord, body.record_id, p)
    sid = body.sample_id or f"S-{utcnow():%Y%m%d%H%M%S}-{hashlib.sha1(p.key_id.encode()).hexdigest()[:4].upper()}"
    s = Sample(union_id=p.union_id, society_id=p.society_id, sample_id=sid, farmer_id=farmer.id if farmer else None,
               record_id=body.record_id, taken_by_key=p.key_id, note=body.note)
    db.add(s)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "sample_id already registered")
    audit(db, p, "sample.create", "sample", s.id, p.society_id, {"sample_id": sid})
    db.commit()
    return {"id": s.id, "sample_id": sid}


@router.get("/samples", response_model=list[SampleOut], response_model_exclude_unset=True)
def list_samples(society_id: str | None = None, p: Principal = Depends(require("union_qa", "lab", "dcs_secretary", "device")),
                 db: Session = Depends(get_db)):
    rows = db.scalars(scoped(select(Sample).order_by(Sample.taken_at.desc()).limit(500), Sample, p, society_id))
    return [{"id": s.id, "sample_id": s.sample_id, "society_id": s.society_id, "alert_id": s.alert_id,
             "record_id": s.record_id, "taken_at": s.taken_at.isoformat()} for s in rows]


@router.post("/lab-results", status_code=201, response_model=LabResultCreated, response_model_exclude_unset=True)
def post_lab_result(body: LabResultIn, p: Principal = Depends(lab), db: Session = Depends(get_db)):
    s = db.scalar(select(Sample).where(Sample.union_id == p.union_id, Sample.sample_id == body.sample_id))
    if s is None:
        raise HTTPException(404, "Unknown sample_id")
    if body.id:
        prior = db.get(LabResult, body.id)
        if prior is not None:
            if prior.union_id != p.union_id or prior.sample_pk != s.id:
                raise HTTPException(409, "id_unavailable")
            return {"id": prior.id, "sample_id": prior.sample_id, "duplicate": True}
    r = LabResult(union_id=p.union_id, society_id=s.society_id, sample_pk=s.id, sample_id=s.sample_id,
                  created_by_key=p.key_id, **body.model_dump(exclude={"sample_id", "id"}),
                  **({"id": body.id} if body.id else {}))
    db.add(r)
    audit(db, p, "lab_result.create", "lab_result", r.id, s.society_id,
          {"sample_id": s.sample_id, "test": body.test, "outcome": body.outcome})
    db.commit()
    return {"id": r.id, "sample_id": r.sample_id}


@router.get("/lab-results", response_model=list[LabResultOut], response_model_exclude_unset=True)
def list_lab_results(sample_id: str | None = None, society_id: str | None = None,
                     p: Principal = Depends(require("union_qa", "lab", "dcs_secretary", "device")),
                     db: Session = Depends(get_db)):
    q = scoped(select(LabResult), LabResult, p, society_id)
    if sample_id:
        q = q.where(LabResult.sample_id == sample_id)
    return [{"id": r.id, "sample_id": r.sample_id, "society_id": r.society_id, "test": r.test, "method": r.method,
             "value": r.value, "unit": r.unit, "outcome": r.outcome, "reported_at": r.reported_at.isoformat(),
             "lab_ref": r.lab_ref, "note": r.note} for r in db.scalars(q.order_by(LabResult.reported_at.desc()).limit(500))]


# ---------------------------------------------------------------- receipts
def _receipt(db: Session, p: Principal, rec: CollectionRecord, lang: str | None) -> dict:
    farmer = db.get(Farmer, rec.farmer_id)
    lang = lang or farmer.language
    if lang not in receipts.LANGUAGES:
        raise HTTPException(422, f"lang must be one of {receipts.LANGUAGES}")
    text = receipts.render_receipt(lang=lang, name=farmer.name, day=rec.day, shift=rec.shift,
                                   quantity_l=rec.quantity_l, fat=rec.fat_pct, snf=rec.snf_pct, amount=rec.amount_inr)
    return {"record_id": rec.id, "farmer_code": rec.farmer_code, "lang": lang, "text": text, "chars": len(text),
            "sms_segments_estimate": receipts.segments(text),
            "translation_review": receipts.language_review_status()[lang]}


@router.get("/receipts/{record_id}", response_model=ReceiptOut, response_model_exclude_unset=True)
def get_receipt(record_id: str, lang: str | None = None, p: Principal = Depends(secretary_or_qa),
                db: Session = Depends(get_db)):
    return _receipt(db, p, get_scoped(db, CollectionRecord, record_id, p), lang)


@router.get("/receipts", response_model=list[ReceiptOut], response_model_exclude_unset=True)
def list_receipts(day: date, farmer_code: str, lang: str | None = None, p: Principal = Depends(secretary_or_qa),
                  db: Session = Depends(get_db)):
    rows = db.scalars(scoped(select(CollectionRecord).where(
        CollectionRecord.day == day, CollectionRecord.farmer_code == farmer_code), CollectionRecord, p)
        .order_by(CollectionRecord.collected_at)).all()
    return [_receipt(db, p, r, lang) for r in rows]


@router.post("/receipts/{record_id}/send", response_model=ReceiptOut, response_model_exclude_unset=True)
def send_receipt(record_id: str, request: Request, channel: str = "sms", lang: str | None = None,
                 p: Principal = Depends(secretary), db: Session = Depends(get_db)):
    rec = get_scoped(db, CollectionRecord, record_id, p)
    farmer = db.get(Farmer, rec.farmer_id)
    if not farmer.notify_consent or not farmer.phone:
        raise HTTPException(409, "Farmer has no recorded notification consent / phone number")
    r = _receipt(db, p, rec, lang)
    status = request.app.state.notifier.send(phone=farmer.phone, body=r["text"])
    db.add(Notification(union_id=p.union_id, society_id=rec.society_id, farmer_id=farmer.id, record_id=rec.id,
                        channel=channel, language=r["lang"], body=r["text"], status=status))
    audit(db, p, "receipt.send", "collection_record", rec.id, rec.society_id, {"channel": channel, "status": status})
    db.commit()
    return {**r, "status": status}


# ---------------------------------------------------------------- audit
@router.get("/audit", response_model=list[AuditOut], response_model_exclude_unset=True)
def list_audit(entity_type: str | None = None, entity_id: str | None = None, limit: int = Query(200, le=1000),
               p: Principal = Depends(secretary_or_qa), db: Session = Depends(get_db)):
    q = select(AuditLog).where(AuditLog.union_id == p.union_id)
    if p.society_id:
        q = q.where(AuditLog.society_id == p.society_id)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    return [{"id": a.id, "at": a.at.isoformat(), "actor_role": a.actor_role, "action": a.action,
             "entity_type": a.entity_type, "entity_id": a.entity_id, "society_id": a.society_id, "detail": a.detail}
            for a in db.scalars(q.order_by(AuditLog.id.desc()).limit(limit))]
