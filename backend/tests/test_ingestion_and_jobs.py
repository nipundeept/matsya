"""Tests for ingestion adapters, idempotent admin seeding, and background jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import DataSourceHealth, Forecast, LandingSite, StatusCache
from app.ingestion.fallback_marine import FallbackMarineAdapter
from app.ingestion.incois_ocean import IncoisOceanAdapter
from app.jobs.forecast_jobs import run_forecast_ingestion_and_advisory_pipeline
from app.jobs.safety_jobs import run_nightly_cleanup_job
from app.jobs.satellite_jobs import run_daily_satellite_eo_pipeline
from app.jobs.scheduler import register_jobs, scheduler
from app.safety.models import Helpline, SafeLocation
from app.satellite.models import SatelliteProvenance


@pytest.mark.asyncio
async def test_admin_seed_idempotent_and_helpline_crud(
    db_session: AsyncSession, async_client: AsyncClient, admin_api_key: str
) -> None:
    headers = {"X-Admin-API-Key": admin_api_key}

    r1 = await async_client.post("/api/v1/admin/seed", headers=headers)
    assert r1.status_code == 200
    counts1 = r1.json()["counts"]
    assert counts1["landing_sites"] >= 3
    assert counts1["safe_locations"] >= 3
    assert counts1["helplines"] >= 3

    sites_before = await db_session.scalar(select(func.count()).select_from(LandingSite))
    safe_before = await db_session.scalar(select(func.count()).select_from(SafeLocation))
    help_before = await db_session.scalar(select(func.count()).select_from(Helpline))

    # Re-running seed must remain strictly idempotent (zero duplicates).
    r2 = await async_client.post("/api/v1/admin/seed", headers=headers)
    assert r2.status_code == 200

    assert await db_session.scalar(select(func.count()).select_from(LandingSite)) == sites_before
    assert await db_session.scalar(select(func.count()).select_from(SafeLocation)) == safe_before
    assert await db_session.scalar(select(func.count()).select_from(Helpline)) == help_before

    # Admin helpline CRUD
    create_resp = await async_client.post(
        "/api/v1/admin/helplines",
        json={
            "name_en": "Test Rescue Desk",
            "category": "FISHERIES_DEPT",
            "phone_number": "1800-000-111",
            "display_order": 9,
            "is_official": True,
        },
        headers=headers,
    )
    assert create_resp.status_code == 201
    helpline_id = create_resp.json()["id"]

    list_resp = await async_client.get("/api/v1/admin/helplines", headers=headers)
    assert list_resp.status_code == 200
    assert any(h["id"] == helpline_id for h in list_resp.json())


@pytest.mark.asyncio
async def test_fallback_marine_adapter_normalization_and_provenance() -> None:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    mock_payload = {
        "hourly": {
            "time": [
                now.strftime("%Y-%m-%dT%H:%M"),
                (now + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                (now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
                (now + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"),
            ],
            "wave_height": [1.1, 1.2, 1.3, 1.6],
            "wave_period": [7.5, 7.4, 7.3, 7.0],
            "ocean_current_velocity": [0.4, 0.4, 0.5, 0.6],
        }
    }

    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=mock_payload)

    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as mock_client:
        adapter = FallbackMarineAdapter(client=mock_client)
        records = await adapter.fetch_forecasts(
            [{"code": "KAR_MALPE", "lat": 13.35, "lon": 74.70}]
        )

    assert len(records) == 2
    assert all(r.source == "OPEN_METEO_MARINE" for r in records)
    assert all(r.is_official is False for r in records)
    assert records[0].wave_height_m == 1.1


@pytest.mark.asyncio
async def test_forecast_and_satellite_jobs_update_db_and_health(
    db_session: AsyncSession, async_client: AsyncClient, admin_api_key: str
) -> None:
    headers = {"X-Admin-API-Key": admin_api_key}
    await async_client.post("/api/v1/admin/seed", headers=headers)

    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    mock_payload = {
        "hourly": {
            "time": [now.strftime("%Y-%m-%dT%H:%M")],
            "wave_height": [0.9],
            "wave_period": [8.0],
            "ocean_current_velocity": [0.3],
        }
    }
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=mock_payload))
    async with httpx.AsyncClient(transport=transport) as mock_client:
        metrics = await run_forecast_ingestion_and_advisory_pipeline(
            db=db_session,
            incois_adapter=IncoisOceanAdapter(),
            fallback_adapter=FallbackMarineAdapter(client=mock_client),
            now=now,
        )

    assert metrics["sites_count"] >= 3
    assert metrics["forecasts_upserted"] >= 3
    assert await db_session.scalar(select(func.count()).select_from(Forecast)) >= 3
    assert await db_session.scalar(select(func.count()).select_from(StatusCache)) >= 3
    assert await db_session.scalar(select(func.count()).select_from(DataSourceHealth)) >= 2

    # Satellite EO pipeline records provenance cleanly offline.
    sat_metrics = await run_daily_satellite_eo_pipeline(db=db_session, target_date=now.date())
    assert sat_metrics["provenance_records"] >= 3
    assert await db_session.scalar(select(func.count()).select_from(SatelliteProvenance)) >= 3

    # Admin health/sources inspection
    health_resp = await async_client.get("/api/v1/admin/health/sources", headers=headers)
    assert health_resp.status_code == 200
    assert len(health_resp.json()) >= 2

    # Nightly cleanup + scheduler registration sanity
    cleanup_metrics = await run_nightly_cleanup_job(db=db_session)
    assert "expired_login_codes" in cleanup_metrics
    register_jobs(scheduler)
    job_ids = {job.id for job in scheduler.get_jobs()}
    assert {
        "forecast_pipeline_job",
        "cyclone_ingestion_job",
        "satellite_daily_pipeline_job",
        "daily_advisory_dispatch_job",
        "overdue_trip_monitor_job",
        "nightly_cleanup_job",
    }.issubset(job_ids)
