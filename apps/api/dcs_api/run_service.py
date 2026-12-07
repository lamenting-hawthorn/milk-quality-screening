"""Society-level screening runs: one monthly collection workbook through the repository's engine (pipeline.py).

The upload is checked on the request path (size, type, name, unpacked size). Reading the workbook and running the
engine happen in a background task, and the run row shows the status. Row validation and row rejection are the
ones in `pipeline.inspect_collection_frame`: no data row is dropped without a reason. Later runs of the same union
use the stored monthly statistics of earlier runs as history, as `pipeline.run_pipeline` does."""
from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
import zipfile
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings
from .models import Alert, ScreeningRun, Society, utcnow
from .out_schemas import (
    CommonModeShift,
    RejectedRow,
    RouteCell,
    RouteRow,
    RunCase,
    RunDetail,
    RunSociety,
    RunSummary,
)
from .repo_import import RepoModuleUnavailable, import_repo_module

log = logging.getLogger("dcs_api.runs")
T = TypeVar("T")
_ENGINE_LOCK = threading.Lock()  # the engine is CPU heavy: one run at a time on this process
# The busy check and the insert of a new run must not interleave. The lock works for one process only (see apps/README.md).
ADMISSION_LOCK = threading.Lock()
SHEET_HEAD_BYTES = 8192  # enough to read the <dimension> element at the start of a worksheet
DIMENSION_RE = re.compile(rb'<dimension\s+ref="[A-Za-z]*\d*:?[A-Za-z]*(\d+)"')
STALE_RUN_ERROR = "The run did not finish in time"
MAX_REJECTED_STORED = 500
FACILITY_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
ACTIVE_STATUSES = ("open", "acknowledged", "retest_pending", "lab_pending")


# ---------------------------------------------------------------- request-path checks
def check_upload(filename: str | None, data: bytes, settings: Settings) -> tuple[str, str, int, int]:
    """Return (safe_name, facility, year, month) or raise HTTPException. Nothing is parsed with pandas here."""
    if not filename:
        raise HTTPException(422, "A file name is required")
    safe = Path(filename.replace("\\", "/")).name[:200]
    if not safe.lower().endswith(".xlsx"):
        raise HTTPException(415, "The workbook must be an .xlsx file")
    if len(data) > settings.max_workbook_bytes:
        raise HTTPException(413, f"The workbook is larger than {settings.max_workbook_bytes // (1024 * 1024)} MiB")
    if not data.startswith(b"PK\x03\x04"):
        raise HTTPException(415, "The file is not an .xlsx workbook")
    _check_archive(data, settings)
    try:
        pipeline = import_repo_module("pipeline")
    except RepoModuleUnavailable:
        raise HTTPException(503, "The screening engine is not installed on this server") from None
    parsed = pipeline.parse_filename(safe)
    if parsed is None:
        raise HTTPException(422, "The file name must include 'month of <Month> <Year>', for example "
                                 "'FacilityAlpha milk collection for the month of April 2026.xlsx'")
    facility, month, year = parsed
    if not FACILITY_RE.match(facility):
        raise HTTPException(422, "The first word of the file name must be a facility name (letters, digits, - _ .)")
    return safe, facility, year, month


def _check_archive(data: bytes, settings: Settings) -> None:
    """Zip checks that read only the directory of the archive and the head of each worksheet."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            entries = zf.infolist()
            if len(entries) > settings.max_workbook_zip_entries:
                raise HTTPException(413, f"The workbook has more than {settings.max_workbook_zip_entries} files inside")
            if sum(i.file_size for i in entries) > settings.max_workbook_unpacked_bytes:
                raise HTTPException(413, "The workbook is too large when unpacked")
            names = {i.filename for i in entries}
            if "xl/workbook.xml" not in names:
                raise HTTPException(415, "The file is not an .xlsx workbook")
            for name in sorted(n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml")):
                with zf.open(name) as sheet:
                    rows = declared_rows(sheet.read(SHEET_HEAD_BYTES))
                if rows is not None and rows > settings.max_workbook_rows:
                    raise HTTPException(422, f"The workbook has more than {settings.max_workbook_rows} rows")
    except zipfile.BadZipFile:
        raise HTTPException(415, "The file is not an .xlsx workbook") from None


def declared_rows(sheet_head: bytes) -> int | None:
    """The last row that a worksheet declares in its <dimension> element, or None if it declares none.
    The value comes from the file, so `_analyse` checks the real row count again after the read."""
    found = DIMENSION_RE.search(sheet_head)
    return int(found.group(1)) if found else None


# ---------------------------------------------------------------- summaries
def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def summary_of(run: ScreeningRun) -> RunSummary:
    s = (run.result or {}).get("summary", {})
    return RunSummary(
        id=run.id, status=run.status, filename=run.filename, facility=run.facility, file_year=run.file_year,
        file_month=run.file_month, size_bytes=run.size_bytes, created_at=run.created_at.isoformat(),
        started_at=_iso(run.started_at), finished_at=_iso(run.finished_at), error=run.error,
        mode=s.get("mode"), rows_seen=s.get("rows_seen"), accepted_rows=s.get("accepted_rows"),
        rejected_rows=s.get("rejected_rows"), review_case_count=s.get("review_case_count"))


def detail_of(run: ScreeningRun) -> RunDetail:
    res = run.result or {}
    s = res.get("summary", {})
    base = summary_of(run).model_dump()
    return RunDetail(
        **base, rejection_counts=s.get("rejection_counts", {}), methodology_version=s.get("methodology_version"),
        disclaimer=s.get("disclaimer"), rejected=[RejectedRow(**r) for r in res.get("rejected", [])],
        rejected_truncated=bool(res.get("rejected_truncated")),
        review_cases=[RunCase(**c) for c in res.get("review_cases", [])],
        facility_clusters=[RunCase(**c) for c in res.get("facility_clusters", [])],
        route_clusters=[RunCase(**c) for c in res.get("route_clusters", [])],
        common_mode_shifts=[CommonModeShift(**c) for c in res.get("common_mode_shifts", [])],
        routes=[RouteRow(**r) for r in res.get("routes", [])],
        societies=[RunSociety(**r) for r in res.get("societies", [])])


# ---------------------------------------------------------------- the background job
def mark_interrupted(session_factory: sessionmaker[Session]) -> None:
    """A run that was queued or running when the server stopped will never finish. Say so."""
    with session_factory() as db:
        for run in db.scalars(select(ScreeningRun).where(ScreeningRun.status.in_(("queued", "running")))):
            run.status, run.error, run.finished_at = "failed", "The server stopped before the run finished", utcnow()
        db.commit()


def fail_stale_runs(db: Session, union_id: str, stale_after_s: float) -> None:
    """Mark a queued or running run as failed when it is older than the deadline. Does not commit."""
    cutoff = utcnow() - timedelta(seconds=stale_after_s)
    for run in db.scalars(select(ScreeningRun).where(
            ScreeningRun.union_id == union_id, ScreeningRun.status.in_(("queued", "running")),
            ScreeningRun.created_at < cutoff)):
        run.status, run.error, run.finished_at = "failed", STALE_RUN_ERROR, utcnow()


def has_active_run(db: Session, union_id: str) -> bool:
    count = db.scalar(select(func.count()).select_from(ScreeningRun).where(
        ScreeningRun.union_id == union_id, ScreeningRun.status.in_(("queued", "running"))))
    return bool(count)


def execute_run(session_factory: sessionmaker[Session], run_id: str, data: bytes, max_rows: int) -> None:
    """Run the engine and store the result. Any failure, also one at the final commit, ends with a `failed` row."""
    with session_factory() as db:
        try:
            _execute(db, run_id, data, max_rows)
        except Exception:  # noqa: BLE001 - the reason stays in the server log
            log.exception("screening run %s could not be stored", run_id)
            db.rollback()
            _record_failure(session_factory, run_id, "The result of the run could not be saved")


def _execute(db: Session, run_id: str, data: bytes, max_rows: int) -> None:
    # Each state change is a conditional write. A run that the stale deadline marked `failed` stays failed:
    # its late result is discarded, so a retry of the same month does not give two `done` rows.
    if not _transition(db, run_id, ("queued",), status="running", started_at=utcnow()):
        log.warning("screening run %s is no longer queued; it does not start", run_id)
        return
    run = db.get(ScreeningRun, run_id)
    try:
        with _ENGINE_LOCK:
            result, stats = _analyse(db, run, data, max_rows)
        values = {"status": "done", "result": result, "month_stats": stats, "error": None}
    except _RunFailed as exc:
        db.rollback()
        values = {"status": "failed", "error": str(exc), "result": exc.result}
    except Exception:  # noqa: BLE001 - the reason stays in the server log; the console gets a plain sentence
        log.exception("screening run %s failed", run_id)
        db.rollback()
        values = {"status": "failed", "error": "The engine could not process this workbook"}
    if not _transition(db, run_id, ("running",), finished_at=utcnow(), **values):
        log.warning("screening run %s finished after it was marked stale; its result is discarded", run_id)


def _transition(db: Session, run_id: str, from_states: tuple[str, ...], **values: object) -> bool:
    """Write `values` only while the run is in one of `from_states`. Returns False when another writer won."""
    changed = db.execute(
        update(ScreeningRun)
        .where(ScreeningRun.id == run_id, ScreeningRun.status.in_(from_states))
        .values(**values)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return changed == 1


def _record_failure(session_factory: sessionmaker[Session], run_id: str, message: str) -> None:
    """Write `failed` in a new session. If this write fails too, the stale deadline frees the union later."""
    try:
        with session_factory() as db:
            run = db.get(ScreeningRun, run_id)
            if run is not None and run.status in ("queued", "running"):
                run.status, run.error, run.finished_at = "failed", message, utcnow()
                db.commit()
    except Exception:  # noqa: BLE001
        log.exception("screening run %s could not be marked failed", run_id)


class _RunFailed(Exception):
    def __init__(self, message: str, result: dict | None = None):
        super().__init__(message)
        self.result = result


_DCS_CODE_RE = re.compile(r"(?:DCS[-_ ]?)?0*(\d+)", re.IGNORECASE | re.ASCII)


def dcs_key(code: str | int | None) -> str:
    """A DCS number without leading zeros, from '1', '001' or 'DCS-001' (all give '1').

    Any other shape ('10A', '1.5', 'S-2024-001') gives '' and links to nothing. A wrong link would attach another
    society's alerts to a screening case, so an unmatched code is the safe result."""
    m = _DCS_CODE_RE.fullmatch(str(code).strip()) if code is not None else None
    return str(int(m.group(1))) if m else ""


def society_links(items: Iterable[tuple[str, T]]) -> dict[str, T]:
    """Map dcs_key -> value for societies whose key is unique. A key that two societies share links to none."""
    seen: dict[str, list[T]] = {}
    for code, value in items:
        key = dcs_key(code)
        if key:
            seen.setdefault(key, []).append(value)
    return {key: values[0] for key, values in seen.items() if len(values) == 1}


def _s(v) -> str | None:
    if v is None or (isinstance(v, float) and v != v):
        return None
    t = str(v).strip()
    return t or None


def _iso_day(dmy: str) -> str:
    return datetime.strptime(dmy, "%d-%m-%Y").date().isoformat()


def _serials(value) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, (list, tuple, set)):
        return {str(v).strip() for v in value}
    return {t for t in re.split(r"[,;\s]+", str(value).strip("[]() ")) if t}


def _analyse(db: Session, run: ScreeningRun, data: bytes, max_rows: int) -> tuple[dict, list]:
    pipeline = import_repo_module("pipeline")
    pd = import_repo_module("pandas")
    try:
        frame = pd.read_excel(io.BytesIO(data), engine="openpyxl")
    except Exception as exc:  # noqa: BLE001
        raise _RunFailed("The workbook could not be read") from exc
    if len(frame) > max_rows:
        raise _RunFailed(f"The workbook has more than {max_rows} rows")
    try:
        accepted, rejected, diag = pipeline.inspect_collection_frame(frame, run.facility, run.file_month, run.file_year)
    except pipeline.InputValidationError as exc:
        raise _RunFailed(str(exc)) from exc
    rejected_rows = [
        RejectedRow(source_row=int(r["source_row"]), reason=str(r["rejection_reason"]), dcs=_s(r.get("dcs")),
                    society_name=_s(r.get("society_name")), date=_s(r.get("date")), shift=_s(r.get("shift"))).model_dump()
        for r in rejected.head(MAX_REJECTED_STORED).to_dict("records")]
    summary = {"rows_seen": diag["rows_seen"], "accepted_rows": diag["accepted_rows"],
               "rejected_rows": diag["rejected_rows"], "rejection_counts": diag["rejection_counts"],
               "methodology_version": pipeline.METHODOLOGY_VERSION, "disclaimer": pipeline.SCREENING_DISCLAIMER}
    partial = {"summary": summary, "rejected": rejected_rows, "rejected_truncated": len(rejected) > MAX_REJECTED_STORED}
    if not len(accepted):
        raise _RunFailed("The workbook has no usable data rows after validation", partial)

    prior = list(db.scalars(select(ScreeningRun).where(
        ScreeningRun.union_id == run.union_id, ScreeningRun.status == "done", ScreeningRun.id != run.id)))
    history = pd.concat([pd.DataFrame(r.month_stats) for r in prior if r.month_stats], ignore_index=True) \
        if any(r.month_stats for r in prior) else pd.DataFrame()
    month_df = accepted.reset_index(drop=True)
    out = pipeline.analyze_month(month_df, historical_month_stats=history, source_name=run.filename)
    mode = out["mode"]
    cases = pipeline._review_case_rows(out["report"], out["shared_event_cases"])
    shared = out["shared_event_cases"]
    pattern_of = {r["case_id"]: _s(r.get("pattern_type")) for r in shared.to_dict("records")} if len(shared) else {}
    soc_by_key = society_links((s.code, s.id) for s in db.scalars(select(Society).where(Society.union_id == run.union_id)))

    def to_case(r: dict) -> dict:
        dcs = None if r.get("dcs") is None or r["dcs"] != r["dcs"] else str(int(r["dcs"]))
        day_iso = _iso_day(str(r["screening_date"]))
        sid = soc_by_key.get(dcs_key(dcs)) if dcs else None
        alert_ids: list[str] = []
        if sid:
            alert_ids = [a.id for a in db.scalars(select(Alert).where(
                Alert.union_id == run.union_id, Alert.society_id == sid, Alert.day == date.fromisoformat(day_iso),
                Alert.status.in_(ACTIVE_STATUSES)).limit(20))]
        pct = r.get("pct_flagged")
        return RunCase(
            case_id=str(r["case_id"]), scope=r["case_scope"], pattern=pattern_of.get(r["case_id"]), dcs=dcs,
            society_name=str(r["society_name"]), screening_date=day_iso, shift=str(r["shift"]),
            category=str(r["screening_category"]), priority=str(r["priority"]), next_step=str(r["recommended_next_step"]),
            vehicle=_s(r.get("vehicle")), societies_affected=int(r["societies_affected"]),
            pct_flagged=None if pct is None or pct != pct else float(pct), society_id=sid, alert_ids=alert_ids).model_dump()

    rows = [to_case(r) for r in cases.to_dict("records")]
    review = [c for c in rows if c["scope"] == "SOCIETY"]
    common = [c for c in rows if c["pattern"] == "COMMON_MODE_SHIFT"]
    facility = [c for c in rows if c["scope"] == "FACILITY" and c["pattern"] != "COMMON_MODE_SHIFT"]
    route = [c for c in rows if c["scope"] == "ROUTE"]
    shift_rows = []
    if len(shared):
        by_id = {r["case_id"]: r for r in shared.to_dict("records")}
        for c in common:
            r = by_id.get(c["case_id"], {})
            stat, shp = r.get("statistic"), r.get("common_mode_shift_pct")
            shift_rows.append(CommonModeShift(
                case_id=c["case_id"], screening_date=c["screening_date"], shift=c["shift"], channel=_s(r.get("channel")),
                direction=_s(r.get("event_direction")), statistic=None if stat is None or stat != stat else float(stat),
                shift_pct=None if shp is None or shp != shp else float(shp)).model_dump())
    # Route table: every vehicle with its societies; a cell is highlighted when a route cluster names it.
    members: dict[str, set[str]] = {}
    if len(shared):
        serial_dcs = {str(sn): str(int(d)) for sn, d in zip(month_df["serial_no"], month_df["dcs"])}
        for r in shared.to_dict("records"):
            if r["case_scope"] == "ROUTE":
                members.setdefault(str(r["vehicle"]), set()).update(
                    serial_dcs[s] for s in _serials(r.get("serial_nos")) if s in serial_dcs)
    route_rows = []
    for vehicle, g in month_df.groupby("vehicle", sort=True):
        cells = g.drop_duplicates("dcs").sort_values("dcs")
        v_cases = [c for c in route if c["vehicle"] == str(vehicle)]
        route_rows.append(RouteRow(
            vehicle=str(vehicle), clustered=bool(v_cases), case_ids=[c["case_id"] for c in v_cases],
            pct_flagged=max((c["pct_flagged"] for c in v_cases if c["pct_flagged"] is not None), default=None),
            societies=[RouteCell(dcs=str(int(d)), society_name=str(n), clustered=str(int(d)) in members.get(str(vehicle), set()))
                       for d, n in zip(cells["dcs"], cells["society_name"])]).model_dump())
    classes = pipeline.resolve_milk_classes(month_df, out["baselines"]) if mode == "detection" else {}
    flagged = out["flagged"]
    soc_rows = []
    for dcs, g in month_df.groupby("dcs", sort=True):
        klass, source = classes.get((run.facility, dcs), (None, None))
        soc_rows.append(RunSociety(
            dcs=str(int(dcs)), society_name=str(g["society_name"].iloc[0]), vehicle=_s(g["vehicle"].iloc[0]),
            milk_class=klass, milk_class_source=source, records=int(len(g)),
            flagged=int((flagged["dcs"] == dcs).sum()) if len(flagged) else 0).model_dump())
    summary.update({"mode": mode, "review_case_count": len(rows), "societies_screened": len(classes)})
    result = {"summary": summary, "rejected": rejected_rows, "rejected_truncated": len(rejected) > MAX_REJECTED_STORED,
              "review_cases": review, "facility_clusters": facility, "route_clusters": route,
              "common_mode_shifts": shift_rows, "routes": route_rows, "societies": soc_rows}
    stats = pipeline._jsonable(out["month_stats"].to_dict("records"))
    return result, stats


def file_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
