"""FastAPI application factory, lifespan manager, CORS, health, and route mounting."""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin.router import router as admin_router
from app.advisory.router import router as advisory_router
from app.alerts.router import router as alerts_router
from app.core.config import get_settings
from app.core.database import check_db_health, dispose_engine
from app.core.exceptions import register_exception_handlers
from app.jobs.scheduler import scheduler, shutdown_scheduler, start_scheduler
from app.safety.router import router as safety_router
from app.satellite.fishing_zones import router as fishing_zones_router
from app.satellite.router import router as satellite_router
from app.users.router import router as users_router
from app.voice_rag.router import router as voice_rag_router
from app.whatsapp.client import build_messaging_provider


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Start single-instance APScheduler on boot and clean up scheduler + DB pool on exit."""
    start_scheduler()
    try:
        yield
    finally:
        shutdown_scheduler()
        await dispose_engine()


def create_app() -> FastAPI:
    """Construct the FastAPI ASGI application without executing lifespan side effects."""
    settings = get_settings()
    application = FastAPI(
        title="Matsya Coastal Safety API",
        version="0.1.0",
        description=(
            "Fisher Safety App backend: deterministic sea advisories, Earth Observation layers, "
            "grounded multilingual voice/RAG assistant, safe routing, SOS, and WhatsApp alerts."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_origin_regex=r"^(https://.*\.vercel\.app|http://(localhost|127\.0\.0\.1):(3000|4173|5173))$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.state.messaging = build_messaging_provider(settings)
    register_exception_handlers(application)

    @application.get("/health", tags=["health"])
    async def health_check() -> dict[str, object]:
        db_ok = await check_db_health()
        return {
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "scheduler_running": scheduler.running,
        }

    application.include_router(users_router)
    application.include_router(advisory_router)
    application.include_router(alerts_router)
    application.include_router(satellite_router)
    application.include_router(fishing_zones_router)
    application.include_router(safety_router)
    application.include_router(voice_rag_router)
    application.include_router(admin_router)

    with contextlib.suppress(ImportError):
        from app.whatsapp.webhook import router as whatsapp_router

        application.include_router(whatsapp_router)

    return application


app = create_app()
