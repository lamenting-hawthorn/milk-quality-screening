from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import __version__
from .config import Settings
from .console_routes import router as console_router
from .db import make_engine, make_session_factory
from .decision import build_decision_hook
from .migrations import migrate
from .notify import StubNotifier
from .out_schemas import HealthOut
from .report_routes import router as report_router
from .routes import router
from .run_service import mark_interrupted
from .scoring import load_scorer
from .vision_service import VisionService


def create_app(settings: Settings | None = None, vision: VisionService | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings.database_url)
    migrate(engine)
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    mark_interrupted(make_session_factory(engine))

    app = FastAPI(title="DCS ingestion & review API", version=__version__)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.state.scorer = load_scorer(settings.scorer_spec)
    app.state.decision = build_decision_hook(
        settings.decision_backend, settings.decision_audit_path, settings.decision_salt,
        budget_s=settings.decision_budget_s)
    app.state.notifier = StubNotifier()
    app.state.vision = vision or VisionService(settings)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"],
                       allow_headers=["*"])
    app.include_router(router)
    app.include_router(console_router)
    app.include_router(report_router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # The default handler echoes the rejected input. A NaN there cannot be written as JSON and gave a 500.
        # The input is also not worth echoing, so the reply keeps only the place, the type and the message.
        detail = [{"type": e["type"], "loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.get("/healthz", response_model=HealthOut)
    def healthz():
        hook = app.state.decision
        return {"ok": True, "version": __version__, "scorer": f"{app.state.scorer.name}@{app.state.scorer.version}",
                "decision_backend": hook.backend_name if hook else "off"}

    return app


def app_factory() -> FastAPI:  # uvicorn dcs_api.main:app_factory --factory
    return create_app()
