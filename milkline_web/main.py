"""FastAPI application shell for the same-origin MilkLine product."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from milkline_web.config import Settings
from milkline_web.db import Database
from milkline_web.engine_adapter import FixtureError, load_fixture
from milkline_web.schemas import (
    ApprovalRequest,
    CancelDraftRequest,
    DraftRequest,
    EmptyRequest,
    Identifier,
    ResetRequest,
    ScreenRequest,
)
from milkline_web.security import RateLimiter, csrf_token, new_session_secret, secure_compare, session_hash
from milkline_web.service import DomainError, MilkLineService, SessionContext

MAX_BODY_BYTES = 32 * 1024
WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


@dataclass(frozen=True)
class Runtime:
    settings: Settings
    database: Database
    service: MilkLineService


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or Settings.from_env()
    active_settings.validate()
    if active_settings.production and not (WEB_DIST / "index.html").is_file():
        raise RuntimeError("The MilkLine web build is missing.")
    database = Database(active_settings.db_path)
    database.initialize()
    if not database.health():
        raise RuntimeError("MilkLine database schema is not ready.")
    runtime = Runtime(active_settings, database, MilkLineService(active_settings, database))
    rate_limiter = RateLimiter()
    app = FastAPI(title="MilkLine", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.runtime = runtime
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=active_settings.allowed_hosts)

    def apply_security_headers(request: Request, response: Response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "img-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["Permissions-Policy"] = "tools=(self), camera=(), microphone=(), geolocation=()"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Origin-Agent-Cluster"] = "?1"
        if request.url.path.startswith("/api/") or request.url.path == "/healthz":
            response.headers["Cache-Control"] = "no-store"
        if active_settings.production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.middleware("http")
    async def body_and_security_headers(request: Request, call_next):
        singleton_headers = ("host", "origin", "x-csrf-token", "x-session-generation", "content-type", "content-length")
        if any(len(request.headers.getlist(name)) > 1 for name in singleton_headers):
            return apply_security_headers(
                request,
                error_response("INVALID_HEADERS", "Security-sensitive request headers must not be repeated.", 400),
            )
        if len(request.headers.getlist("host")) != 1:
            return apply_security_headers(
                request,
                error_response("INVALID_HEADERS", "The request host is missing or ambiguous.", 400),
            )
        if request.method in {"POST", "PUT", "PATCH"}:
            content_length = request.headers.get("content-length")
            if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
                return apply_security_headers(
                    request,
                    error_response("INVALID_INPUT", "The request body is too large.", 413),
                )
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY_BYTES:
                    return apply_security_headers(
                        request,
                        error_response("INVALID_INPUT", "The request body is too large.", 413),
                    )
                body.extend(chunk)
            request._body = bytes(body)
            if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "application/json" and body:
                try:
                    json.loads(body, object_pairs_hook=_unique_object)
                except (UnicodeDecodeError, ValueError, json.JSONDecodeError, RecursionError):
                    return apply_security_headers(
                        request,
                        error_response("INVALID_INPUT", "The JSON request body is malformed or ambiguous.", 422),
                    )
        response = await call_next(request)
        return apply_security_headers(request, response)

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, error: DomainError):
        response = error_response(error.code, error.message, error.status_code, error.retryable)
        if error.code == "RATE_LIMITED":
            response.headers["Retry-After"] = "60"
        return apply_security_headers(
            request,
            response,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, _error: RequestValidationError):
        return apply_security_headers(
            request,
            error_response("INVALID_INPUT", "The request did not match the expected contract.", 422),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, _error: Exception):
        return apply_security_headers(
            request,
            error_response("INTERNAL", "MilkLine could not complete the operation safely.", 500),
        )

    def require_session(request: Request) -> SessionContext:
        raw_session = request.cookies.get(active_settings.cookie_name)
        if not raw_session:
            raise DomainError("NO_CONTEXT", "Open MilkLine before using this operation.", 401)
        hashed_session = session_hash(raw_session)
        row = database.get_session(hashed_session)
        if row is None:
            raise DomainError("NO_CONTEXT", "The browser session is missing, expired, or revoked.", 401)
        if not rate_limiter.allow(f"read:{hashed_session}", 60):
            raise DomainError("RATE_LIMITED", "Too many requests. Wait a moment and try again.", 429, retryable=True)
        return SessionContext(raw_session, hashed_session, int(row["generation"]))

    def require_mutation(
        request: Request,
        session: SessionContext = Depends(require_session),
        supplied_csrf: str | None = Header(default=None, alias="X-CSRF-Token"),
        supplied_generation: int | None = Header(default=None, alias="X-Session-Generation"),
    ) -> SessionContext:
        if request.headers.get("origin") != active_settings.public_origin:
            raise DomainError("INVALID_INPUT", "The request origin is not allowed.", 403)
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise DomainError("INVALID_INPUT", "State-changing requests require application/json.", 415)
        expected_csrf = csrf_token(active_settings.signing_key, session.raw_session, session.generation)
        if supplied_csrf is None or not secure_compare(supplied_csrf, expected_csrf):
            raise DomainError("INVALID_INPUT", "The request confirmation token is missing or invalid.", 403)
        if supplied_generation != session.generation:
            raise DomainError("STALE_CONTEXT", "The browser session changed. Refresh before continuing.", 409)
        if not rate_limiter.allow(f"write:{session.session_hash}", 12):
            raise DomainError("RATE_LIMITED", "Too many changes. Wait a moment and try again.", 429, retryable=True)
        return session

    @app.get("/healthz")
    def healthz():
        try:
            fixture_ok = load_fixture().manifest["scenario_version"] == "milkline-v1"
        except FixtureError:
            fixture_ok = False
        web_ready = not active_settings.production or (
            (WEB_DIST / "index.html").is_file() and (WEB_DIST / "assets").is_dir()
        )
        if not database.health() or not fixture_ok or not web_ready:
            return JSONResponse({"ok": False, "status": "not_ready"}, status_code=503)
        return {"ok": True, "status": "ready", "schema_version": 1, "fixture": "milkline-v1"}

    @app.get("/api/bootstrap")
    def bootstrap(request: Request):
        client_host = request.client.host if request.client else "unknown"
        if not rate_limiter.allow(f"bootstrap:{client_host}", 30):
            raise DomainError("RATE_LIMITED", "Too many new sessions. Wait a moment and try again.", 429, retryable=True)
        database.prune_expired_sessions()
        raw_session = request.cookies.get(active_settings.cookie_name)
        row = database.get_session(session_hash(raw_session)) if raw_session else None
        set_cookie = row is None
        if row is None:
            raw_session = new_session_secret()
            row = database.create_session(session_hash(raw_session))
        else:
            database.touch_session(row["session_hash"])
        generation = int(row["generation"])
        data = {
            "reports": runtime.service.reports(row["session_hash"]),
            "selected_report_id": "facility-alpha-2026-04",
            "session_generation": generation,
            "csrf_token": csrf_token(active_settings.signing_key, raw_session, generation),
            "synthetic": True,
            "limitation": "MilkLine prioritizes synthetic records for human review; it does not determine safety, fraud, adulteration, contamination, release, or compliance.",
        }
        response = JSONResponse(success(data, generation))
        if set_cookie:
            response.set_cookie(
                active_settings.cookie_name,
                raw_session,
                max_age=8 * 60 * 60,
                secure=active_settings.production,
                httponly=True,
                samesite="lax",
                path="/",
            )
        return response

    @app.get("/api/reports")
    def reports(session: SessionContext = Depends(require_session)):
        return success(runtime.service.reports(session.session_hash), session.generation)

    @app.post("/api/reports/{report_id}/validate")
    def validate_report(
        report_id: Identifier,
        _body: EmptyRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        return success(runtime.service.validate_report(report_id), session.generation, report_id=report_id)

    @app.post("/api/reports/{report_id}/screen")
    def screen_report(
        report_id: Identifier,
        body: ScreenRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        data = runtime.service.screen_report(report_id, body.validation_version)
        return success(data, session.generation, report_id=report_id, run_id=data["run_id"])

    @app.get("/api/cases")
    def list_cases_route(
        report_id: Identifier,
        run_id: Identifier,
        session: SessionContext = Depends(require_session),
        focus: str = Query(default="all", pattern="^(all|repeated_density)$"),
        exclude_low_volume: bool = False,
        limit: int = Query(default=10, ge=1, le=10),
    ):
        data = runtime.service.list_cases(session, report_id, run_id, focus, exclude_low_volume, limit)
        return success(data, session.generation, report_id=report_id, run_id=run_id)

    @app.get("/api/cases/{case_id}/evidence")
    def case_evidence_route(
        case_id: Identifier,
        report_id: Identifier,
        run_id: Identifier,
        session: SessionContext = Depends(require_session),
    ):
        data = runtime.service.case_evidence(session, report_id, run_id, case_id)
        return success(
            data,
            session.generation,
            report_id=report_id,
            run_id=run_id,
            case_id=case_id,
            evidence_version=data["evidence_version"],
        )

    @app.post("/api/cases/{case_id}/draft")
    def draft_route(
        case_id: Identifier,
        report_id: Identifier,
        body: DraftRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        data = runtime.service.create_draft(
            session,
            report_id,
            case_id,
            body.run_id,
            body.evidence_version,
            body.reason,
        )
        return success(
            data,
            session.generation,
            report_id=report_id,
            run_id=body.run_id,
            case_id=case_id,
            evidence_version=body.evidence_version,
        )

    @app.post("/api/cases/{case_id}/draft/cancel")
    def cancel_draft_route(
        case_id: Identifier,
        body: CancelDraftRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        return success(runtime.service.cancel_draft(session, case_id, body.capability), session.generation, case_id=case_id)

    @app.post("/api/cases/{case_id}/approve")
    def approve_route(
        case_id: Identifier,
        body: ApprovalRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        data = runtime.service.approve_draft(
            session,
            case_id,
            body.capability,
            body.agent_proposal,
            body.human_decision,
        )
        return success(
            data,
            session.generation,
            report_id=data["report_id"],
            run_id=data["run_id"],
            case_id=case_id,
            evidence_version=data["evidence_version"],
        )

    @app.get("/api/cases/{case_id}/receipt")
    def receipt_route(
        case_id: Identifier,
        report_id: Identifier,
        run_id: Identifier,
        session: SessionContext = Depends(require_session),
    ):
        data = runtime.service.receipt(session, report_id, run_id, case_id)
        return success(
            data,
            session.generation,
            report_id=report_id,
            run_id=run_id,
            case_id=case_id,
            evidence_version=data["evidence_version"],
        )

    @app.post("/api/demo/reset")
    def reset_route(
        body: ResetRequest,
        session: SessionContext = Depends(require_mutation),
    ):
        if not active_settings.demo_reset_enabled:
            raise DomainError("INVALID_STATE", "Demo reset is disabled.", 403)
        del body
        new_raw_session = new_session_secret()
        new_generation = session.generation + 1
        if not database.reset_session(session.session_hash, session.generation, session_hash(new_raw_session), new_generation):
            raise DomainError("STALE_CONTEXT", "The browser session was already reset.", 409)
        data = {
            "reset": True,
            "reports": runtime.service.reports(session_hash(new_raw_session)),
            "selected_report_id": "facility-alpha-2026-04",
            "session_generation": new_generation,
            "csrf_token": csrf_token(active_settings.signing_key, new_raw_session, new_generation),
        }
        response = JSONResponse(success(data, new_generation))
        response.set_cookie(
            active_settings.cookie_name,
            new_raw_session,
            max_age=8 * 60 * 60,
            secure=active_settings.production,
            httponly=True,
            samesite="lax",
            path="/",
        )
        return response

    if WEB_DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web-assets")

        @app.get("/", include_in_schema=False)
        def web_app():
            return FileResponse(WEB_DIST / "index.html")

        @app.get("/favicon.svg", include_in_schema=False)
        def favicon():
            return FileResponse(WEB_DIST / "favicon.svg")

    return app


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON object key.")
        value[key] = item
    return value


def success(
    data: Any,
    state_version: int,
    report_id: str | None = None,
    run_id: str | None = None,
    case_id: str | None = None,
    evidence_version: str | None = None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "meta": {
            "state_version": state_version,
            "report_id": report_id,
            "run_id": run_id,
            "case_id": case_id,
            "evidence_version": evidence_version,
        },
    }


def error_response(code: str, message: str, status_code: int, retryable: bool = False) -> JSONResponse:
    return JSONResponse(
        {
            "ok": False,
            "error": {"code": code, "message": message, "retryable": retryable, "details": []},
            "meta": {"state_version": None},
        },
        status_code=status_code,
    )


app = create_app()
