"""Admin API router protected strictly by `X-Admin-API-Key`."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.advisory.schemas import DataSourceHealthOut
from app.advisory.service import AdvisoryService
from app.core.database import check_db_health
from app.core.dependencies import DbSession, require_admin_api_key
from app.jobs.forecast_jobs import run_forecast_ingestion_and_advisory_pipeline
from app.jobs.safety_jobs import (
    run_daily_advisory_dispatch_job,
    run_overdue_trip_monitor_job,
)
from app.jobs.satellite_jobs import (
    run_cyclone_ingestion_job,
    run_daily_satellite_eo_pipeline,
)
from app.jobs.scheduler import scheduler
from app.safety.schemas import HelplineAdminIn, HelplineOut
from app.safety.service import HelplineService
from app.voice_rag.schemas import RagDocumentCreateIn, RagDocumentOut
from app.voice_rag.service import VoiceRagAssistantService
from scripts.seed_db import seed_all

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_api_key)],
)

_advisory_svc = AdvisoryService()
_helpline_svc = HelplineService()
_rag_svc = VoiceRagAssistantService()


@router.post("/seed")
async def trigger_seed(
    db: DbSession,
    include_samples: bool = False,
) -> dict[str, Any]:
    """Idempotently seed landing sites, safe locations, helplines, and restricted zones."""
    counts = await seed_all(
        db,
        include_dev_baseline=True,
        include_sample_forecasts_and_rag=include_samples,
    )
    return {"status": "ok", "counts": counts}


@router.post("/ingestion/run")
async def trigger_ingestion(
    db: DbSession,
    target: Literal["all", "forecasts", "satellite", "cyclones"] = "all",
) -> dict[str, Any]:
    """Trigger manual forecast, cyclone, or satellite EO ingestion cycles."""
    results: dict[str, Any] = {}
    if target in ("all", "forecasts"):
        results["forecasts"] = await run_forecast_ingestion_and_advisory_pipeline(db=db)
    if target in ("all", "cyclones"):
        results["cyclones"] = await run_cyclone_ingestion_job(db=db)
    if target in ("all", "satellite"):
        results["satellite"] = await run_daily_satellite_eo_pipeline(db=db)
    return {"status": "ok", "results": results}


@router.post("/ingest/forecasts")
async def ingest_forecasts(db: DbSession) -> dict[str, Any]:
    """Run the forecast ingestion and advisory recomputation pipeline."""
    return {"status": "ok", "results": await run_forecast_ingestion_and_advisory_pipeline(db=db)}


@router.post("/ingest/satellite")
async def ingest_satellite(db: DbSession) -> dict[str, Any]:
    """Run the daily satellite EO ingestion pipeline."""
    return {"status": "ok", "results": await run_daily_satellite_eo_pipeline(db=db)}


@router.post("/ingest/cyclones")
async def ingest_cyclones(db: DbSession) -> dict[str, Any]:
    """Run the IMD cyclone ingestion job."""
    return {"status": "ok", "results": await run_cyclone_ingestion_job(db=db)}


@router.post("/jobs/overdue-trips")
async def trigger_overdue_trips(db: DbSession) -> dict[str, Any]:
    """Run the overdue trip check-in scanner manually."""
    return {"status": "ok", "results": await run_overdue_trip_monitor_job(db=db)}


@router.post("/alerts/daily/run")
async def trigger_daily_alerts(db: DbSession) -> dict[str, Any]:
    """Trigger daily personalized alert dispatch for the current IST minute."""
    dispatched = await run_daily_advisory_dispatch_job(db=db)
    return {"status": "ok", "dispatched_count": dispatched}


@router.post("/rag/documents", response_model=RagDocumentOut, status_code=status.HTTP_201_CREATED)
@router.post("/rag/index", response_model=RagDocumentOut, status_code=status.HTTP_201_CREATED)
async def index_rag_document(
    body: RagDocumentCreateIn, db: DbSession
) -> RagDocumentOut:
    """Chunk, embed, and store an official RAG document."""
    return await _rag_svc.ingest_document(db, body)


@router.get("/health")
async def admin_system_health(db: DbSession) -> dict[str, Any]:
    """Return database, scheduler, and latest data-source health status."""
    sources = await _advisory_svc.get_data_source_health(db)
    return {
        "status": "ok",
        "database": await check_db_health(),
        "scheduler_running": scheduler.running,
        "sources_count": len(sources),
        "sources": [s.model_dump(mode="json") for s in sources[:10]],
    }


@router.get("/health/sources", response_model=list[DataSourceHealthOut])
@router.get("/sources", response_model=list[DataSourceHealthOut])
async def get_sources_health(db: DbSession) -> list[DataSourceHealthOut]:
    """Return recent data-source health telemetry entries."""
    return await _advisory_svc.get_data_source_health(db)


@router.get("/helplines", response_model=list[HelplineOut])
async def list_admin_helplines(
    db: DbSession, lang: Literal["kn", "en", "hi"] = "en"
) -> list[HelplineOut]:
    """List active official emergency helplines."""
    return await _helpline_svc.list_active_helplines(db, lang=lang)


@router.post("/helplines", response_model=HelplineOut, status_code=status.HTTP_201_CREATED)
async def create_helpline(body: HelplineAdminIn, db: DbSession) -> HelplineOut:
    """Create a new verified helpline record."""
    return await _helpline_svc.upsert_helpline(db, body)


@router.put("/helplines/{helpline_id}", response_model=HelplineOut)
async def update_helpline(
    helpline_id: UUID, body: HelplineAdminIn, db: DbSession
) -> HelplineOut:
    """Update an existing helpline record."""
    return await _helpline_svc.upsert_helpline(db, body, helpline_id=helpline_id)


@router.delete("/helplines/{helpline_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_helpline(helpline_id: UUID, db: DbSession) -> None:
    """Soft-deactivate a helpline record."""
    await _helpline_svc.deactivate_helpline(db, helpline_id)
