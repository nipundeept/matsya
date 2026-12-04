"""Scheduled Jobs 1-3: forecast ingestion, status/rating recompute, and urgent alerts."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import (
    DataSourceHealth,
    Forecast,
    LandingSite,
    SourceHealthStatus,
)
from app.advisory.rules import OfficialWarning
from app.advisory.service import AdvisoryService
from app.alerts.service import AlertService
from app.core.database import async_session_factory
from app.ingestion.base import NormalizedForecastRecord
from app.ingestion.fallback_marine import FallbackMarineAdapter
from app.ingestion.incois_ocean import IncoisOceanAdapter

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _SiteCoord:
    id: Any
    code: str
    lat: float
    lon: float


@asynccontextmanager
async def _session_scope(db: AsyncSession | None):
    if db is not None:
        yield db
        return
    async with async_session_factory() as session:
        yield session


async def _upsert_forecast_records(
    db: AsyncSession,
    records: list[NormalizedForecastRecord],
    site_map: dict[str, Any],
    *,
    has_warning: bool = False,
) -> int:
    upserted = 0
    for rec in records:
        site_id = site_map.get(rec.site_code)
        if site_id is None:
            continue
        existing = await db.scalar(
            select(Forecast).where(
                Forecast.site_id == site_id,
                Forecast.slot_start == rec.slot_start,
                Forecast.source == rec.source,
            )
        )
        if existing is None:
            db.add(
                Forecast(
                    site_id=site_id,
                    source=rec.source,
                    is_official=rec.is_official,
                    slot_start=rec.slot_start,
                    slot_end=rec.slot_end,
                    wave_height_m=rec.wave_height_m,
                    wave_period_s=rec.wave_period_s,
                    wind_speed_ms=rec.wind_speed_ms,
                    current_speed_ms=rec.current_speed_ms,
                    fetched_at=rec.fetched_at,
                    is_valid=True,
                    incois_warning_flag=has_warning and rec.is_official,
                )
            )
        else:
            existing.slot_end = rec.slot_end
            existing.wave_height_m = rec.wave_height_m
            existing.wave_period_s = rec.wave_period_s
            existing.wind_speed_ms = rec.wind_speed_ms
            existing.current_speed_ms = rec.current_speed_ms
            existing.fetched_at = rec.fetched_at
            existing.is_official = rec.is_official
            existing.is_valid = True
        upserted += 1
    return upserted


async def run_forecast_ingestion_and_advisory_pipeline(
    db: AsyncSession | None = None,
    *,
    incois_adapter: IncoisOceanAdapter | None = None,
    fallback_adapter: FallbackMarineAdapter | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Ingest official/fallback forecasts, record health, and recompute status_cache."""
    eval_now = now or datetime.now(UTC)
    own_incois = incois_adapter is None
    own_fallback = fallback_adapter is None
    incois = incois_adapter or IncoisOceanAdapter()
    fallback = fallback_adapter or FallbackMarineAdapter()

    async with _session_scope(db) as session:
        site_rows = (
            await session.execute(
                select(
                    LandingSite.id,
                    LandingSite.code,
                    func.ST_Y(LandingSite.location),
                    func.ST_X(LandingSite.location),
                ).where(LandingSite.is_active.is_(True))
            )
        ).all()
        sites = [
            _SiteCoord(id=r[0], code=r[1], lat=float(r[2]), lon=float(r[3]))
            for r in site_rows
        ]
        site_map = {s.code: s.id for s in sites}

        official_records: list[NormalizedForecastRecord] = []
        official_warnings = []
        try:
            official_records = await incois.fetch_forecasts(sites)
            official_warnings = await incois.fetch_high_wave_warnings()
            incois_status = (
                SourceHealthStatus.HEALTHY.value
                if official_records
                else SourceHealthStatus.STALE.value
            )
            session.add(
                DataSourceHealth(
                    source_name=incois.source_name,
                    checked_at=eval_now,
                    status=incois_status,
                    freshness_age_s=0 if official_records else None,
                    anomaly_flag=False,
                    details_jsonb={"records": len(official_records)},
                )
            )
        except Exception as exc:
            logger.warning("INCOIS ingestion error: %s", type(exc).__name__)
            session.add(
                DataSourceHealth(
                    source_name=incois.source_name,
                    checked_at=eval_now,
                    status=SourceHealthStatus.ERROR.value,
                    anomaly_flag=True,
                    details_jsonb={"error": type(exc).__name__},
                )
            )
        finally:
            if own_incois:
                await incois.aclose()

        covered_codes = {r.site_code for r in official_records}
        missing_sites = [s for s in sites if s.code not in covered_codes]
        fallback_records: list[NormalizedForecastRecord] = []
        if missing_sites:
            try:
                fallback_records = await fallback.fetch_forecasts(missing_sites)
                fb_status = (
                    SourceHealthStatus.HEALTHY.value
                    if fallback_records
                    else SourceHealthStatus.ERROR.value
                )
                session.add(
                    DataSourceHealth(
                        source_name=fallback.source_name,
                        checked_at=eval_now,
                        status=fb_status,
                        freshness_age_s=0 if fallback_records else None,
                        anomaly_flag=False,
                        details_jsonb={"records": len(fallback_records)},
                    )
                )
            except Exception as exc:
                logger.warning("Fallback marine ingestion error: %s", type(exc).__name__)
                session.add(
                    DataSourceHealth(
                        source_name=fallback.source_name,
                        checked_at=eval_now,
                        status=SourceHealthStatus.ERROR.value,
                        anomaly_flag=True,
                        details_jsonb={"error": type(exc).__name__},
                    )
                )
            finally:
                if own_fallback:
                    await fallback.aclose()

        all_records = [*official_records, *fallback_records]
        upserted = await _upsert_forecast_records(
            session,
            all_records,
            site_map,
            has_warning=bool(official_warnings),
        )
        await session.flush()

        advisory_svc = AdvisoryService()
        domain_warnings = [
            OfficialWarning(
                warning_id=w.warning_id,
                source=w.source,
                is_official=True,
                severity=w.severity,
                headline=w.title,
            )
            for w in official_warnings
        ]
        transitions = await advisory_svc.recompute_all_sites(
            session,
            official_warnings=domain_warnings,
            now=eval_now,
        )

        if transitions or domain_warnings:
            await AlertService().dispatch_urgent_alerts(
                session, transitions, domain_warnings
            )

        metrics = {
            "sites_count": len(sites),
            "official_records": len(official_records),
            "fallback_records": len(fallback_records),
            "forecasts_upserted": upserted,
            "transitions_count": len(transitions),
        }
        logger.info("Forecast pipeline complete: %s", metrics)
        return metrics
