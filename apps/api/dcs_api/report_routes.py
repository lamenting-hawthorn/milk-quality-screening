"""Grounded report generation (case summary, monthly report) for the caller's own union.

Facts are built in code from tenant-scoped rows (``security.scoped``); the language model, if enabled for this
deployment, only writes prose around ``{{fact:ID}}`` placeholders (see ``reports/`` and ``docs/reports.md``). Every
call is audited with its type, provider, outcome and fact count, never the report text. Only ``union_qa`` keys may call
these endpoints; ``provider`` must be in ``Settings.report_providers``.
"""
from __future__ import annotations

import calendar
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Alert, Farmer, LabResult, Society, Union
from .out_schemas import ReportOut
from .security import Principal, audit, get_db, get_scoped, require, scoped

router = APIRouter(prefix="/v1/reports")
qa = require("union_qa")


class CaseReportIn(BaseModel):
    alert_id: str
    lang: Literal["en"] = "en"
    provider: str = "template"


class MonthlyReportIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM")
    society_id: str | None = None
    lang: Literal["en"] = "en"
    provider: str = "template"


def _reports():
    """Import the ``reports`` package (installed, or found next to ``apps/`` in a checkout)."""
    try:
        import reports  # noqa: F401
    except ImportError:
        root = Path(__file__).resolve().parents[3]
        if (root / "reports").is_dir() and str(root) not in sys.path:
            sys.path.insert(0, str(root))
        try:
            import reports  # noqa: F401, F811
        except ImportError:
            raise HTTPException(503, "Report writer is not installed on this server") from None
    from reports import facts, plan, providers, writer

    return facts, plan, providers, writer


def _provider(request: Request, name: str, providers):
    allowed = request.app.state.settings.report_providers
    if name not in allowed:
        raise HTTPException(403, f"Provider '{name}' is not enabled on this server (enabled: {', '.join(allowed)})")
    try:
        return providers.make_provider(name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


def _alert_rows(db: Session, p: Principal, alerts: list[Alert]) -> list[dict]:
    soc = {s.id: s.code for s in db.scalars(select(Society).where(Society.union_id == p.union_id))}
    far = {f.id: f.code for f in db.scalars(select(Farmer).where(Farmer.union_id == p.union_id))}
    return [{"id": a.id, "society_code": soc.get(a.society_id), "farmer_code": far.get(a.farmer_id), "day": a.day,
             "shift": a.shift, "kind": a.kind, "severity": a.severity, "score": a.score,
             # `message` (and any stored free text) is deliberately NOT passed on: reports use controlled codes only
             "reason_codes": (a.details or {}).get("reason_codes"),
             "status": a.status, "resolution": a.resolution, "sample_id": a.sample_id} for a in alerts]


def _lab_rows(rows: list[LabResult], alert_ref: str | None = None) -> list[dict]:
    return [{"sample_id": r.sample_id, "test": r.test, "method": r.method, "value": r.value, "unit": r.unit,
             "outcome": r.outcome, "reported_at": r.reported_at, "lab_ref": r.lab_ref, "alert_ref": alert_ref}
            for r in rows]


def _respond(report, body_type: str) -> dict:
    prov = dict(report.provenance)
    return {"report_type": body_type, "lang": report.lang, "title": report.title, "markdown": report.to_markdown(),
            "review_status": report.review_status, "provenance": prov,
            "facts_used": [f.to_dict() for f in report.facts_used]}


def _audit(db, p, request, report, detail, society_id=None):
    prov = report.provenance
    audit(db, p, "report.generate", "report", detail.get("alert_id"), society_id,
          {"report_type": prov["report_type"], "lang": report.lang, "provider": prov["provider"], "model": prov["model"],
           "mode": prov["mode"], "attempts": prov["attempts"], "fallback_reason": prov["fallback_reason"],
           "data_leaves_host": prov["data_leaves_host"], "facts_used": len(report.facts_used), **detail})
    db.commit()


@router.post("/case", response_model=ReportOut)
def case_report(body: CaseReportIn, request: Request, p: Principal = Depends(qa), db: Session = Depends(get_db)):
    facts, plan, providers, writer = _reports()
    provider = _provider(request, body.provider, providers)
    alert = get_scoped(db, Alert, body.alert_id, p)  # cross-union ids look like 404
    labs = []
    if alert.sample_id:
        labs = list(db.scalars(scoped(select(LabResult).where(LabResult.sample_id == alert.sample_id), LabResult, p)))
    table = facts.build_fact_table(api_alerts=_alert_rows(db, p, [alert]), lab_results=_lab_rows(labs, alert.id))
    try:
        report = writer.generate_report("case", table, provider=provider, lang=body.lang, subject=alert.id)
    except plan.ReportInputError as exc:
        raise HTTPException(422, str(exc)) from None
    _audit(db, p, request, report, {"alert_id": alert.id}, alert.society_id)
    return _respond(report, "case")


@router.post("/monthly", response_model=ReportOut)
def monthly_report(body: MonthlyReportIn, request: Request, p: Principal = Depends(qa), db: Session = Depends(get_db)):
    facts, plan, providers, writer = _reports()
    provider = _provider(request, body.provider, providers)
    year, month = int(body.month[:4]), int(body.month[5:])
    first, last = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
    society_id = body.society_id
    if society_id is not None and db.scalar(select(Society.id).where(Society.id == society_id, Society.union_id == p.union_id)) is None:
        raise HTTPException(404, "Not found")
    alerts = list(db.scalars(scoped(select(Alert).where(Alert.day >= first, Alert.day <= last), Alert, p, society_id)))
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
    labs = list(db.scalars(scoped(select(LabResult).where(LabResult.reported_at >= start, LabResult.reported_at < end),
                                  LabResult, p, society_id)))
    union = db.get(Union, p.union_id)
    table = facts.build_fact_table(api_alerts=_alert_rows(db, p, alerts), lab_results=_lab_rows(labs), period=(year, month),
                                   union_label=union.name if union else None)
    try:
        report = writer.generate_report("monthly", table, provider=provider, lang=body.lang)
    except plan.ReportInputError as exc:
        raise HTTPException(422, str(exc)) from None
    _audit(db, p, request, report, {"month": body.month, "alerts": len(alerts), "lab_results": len(labs)}, society_id)
    return _respond(report, "monthly")
