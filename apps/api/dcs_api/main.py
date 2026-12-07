from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

    @app.get("/healthz", response_model=HealthOut)
    def healthz():
        hook = app.state.decision
        return {"ok": True, "version": __version__, "scorer": f"{app.state.scorer.name}@{app.state.scorer.version}",
                "decision_backend": hook.backend_name if hook else "off"}

    return app


def app_factory() -> FastAPI:  # uvicorn dcs_api.main:app_factory --factory
    return create_app()
