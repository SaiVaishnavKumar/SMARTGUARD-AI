"""FastAPI application entrypoint for SMARTGUARD AI."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.alerts_reports_devices import alerts_router, devices_router, reports_router
from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.equipment import equipment_router, sensors_router
from app.api.routes.ingestion import datasets_router, measurements_router, replay_router
from app.api.routes.knowledge_maintenance import knowledge_router, maintenance_router
from app.api.routes.ml_diagnostics import diagnostics_router, ml_router, models_router
from app.api.routes.trust_faults import fault_router, trust_router
from app.core.config import get_settings
from app.database.session import Base, SessionLocal, engine
from app.services.seed import seed_demo_environment


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_environment(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SMARTGUARD AI API",
        description=(
            "Trust-Aware Predictive Maintenance Platform using Sensor Reliability Assessment, "
            "Explainable Machine Learning, and Evidence-Grounded RAG Assistance."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for router in (
        auth_router,
        dashboard_router,
        equipment_router,
        sensors_router,
        measurements_router,
        datasets_router,
        replay_router,
        trust_router,
        fault_router,
        ml_router,
        diagnostics_router,
        models_router,
        knowledge_router,
        maintenance_router,
        alerts_router,
        reports_router,
        devices_router,
    ):
        app.include_router(router)

    @app.get("/health", tags=["Health"])
    @app.get("/api/health", tags=["Health"])
    def health_check():
        return {
            "status": "ok",
            "service": settings.app_name,
            "phase": "PHASE_I_SOFTWARE_DEMO",
            "llm_provider": settings.llm_provider,
            "database_backend": "postgresql" if "postgresql" in settings.database_url else "sqlite",
        }

    return app


app = create_app()
