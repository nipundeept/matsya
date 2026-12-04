"""Scheduled Jobs 4-6: daily satellite EO ingestion and 30-min cyclone updates."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Any

from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import DataSourceHealth, LandingSite, SourceHealthStatus
from app.advisory.rules import OfficialWarning
from app.advisory.service import AdvisoryService
from app.alerts.service import AlertService
from app.core.database import async_session_factory
from app.ingestion.copernicus_marine import CopernicusMarineAdapter
from app.ingestion.imd_cyclone import ImdCycloneAdapter
from app.ingestion.incois_bloom import IncoisBloomAdapter
from app.ingestion.incois_pfz import IncoisPfzAdapter
from app.ingestion.isro_mosdac import IsroMosdacAdapter
from app.ingestion.nasa_gibs import NasaGibsAdapter
from app.satellite.models import (
    BloomAlert,
    Cyclone,
    CycloneTrackPoint,
    PfzAdvisory,
    SatelliteProvenance,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _session_scope(db: AsyncSession | None):
    if db is not None:
        yield db
        return
    async with async_session_factory() as session:
        yield session


async def _upsert_provenance(db: AsyncSession, rec: Any) -> SatelliteProvenance:
    existing = await db.scalar(
        select(SatelliteProvenance).where(SatelliteProvenance.product_id == rec.product_id)
    )
    if existing is not None:
        return existing
    prov = SatelliteProvenance(
        satellite_name=rec.satellite_name,
        sensor_name=rec.sensor_name,
        product_id=rec.product_id,
        parameter=rec.parameter,
        pass_timestamp=rec.pass_timestamp,
        spatial_resolution_m=rec.spatial_resolution_m,
        cloud_cover_pct=rec.cloud_cover_pct,
        source_url=rec.source_url,
    )
    db.add(prov)
    await db.flush()
    return prov


async def run_daily_satellite_eo_pipeline(
    db: AsyncSession | None = None,
    *,
    target_date: date | None = None,
) -> dict[str, Any]:
    """Run daily EO adapters, record satellite_provenance, PFZ, and bloom notices."""
    run_date = target_date or datetime.now(UTC).date()
    now = datetime.now(UTC)

    async with _session_scope(db) as session:
        provenance_count = 0
        pfz_count = 0
        bloom_count = 0

        site_rows = (await session.execute(select(LandingSite.code, LandingSite.id))).all()
        site_map = {code: sid for code, sid in site_rows}

        # 1. NASA GIBS, Copernicus, ISRO MOSDAC metadata / provenance
        for adapter in (NasaGibsAdapter(), CopernicusMarineAdapter(), IsroMosdacAdapter()):
            try:
                recs = await adapter.fetch(run_date)
                for rec in recs:
                    await _upsert_provenance(session, rec)
                    provenance_count += 1
                session.add(
                    DataSourceHealth(
                        source_name=adapter.source_name,
                        checked_at=now,
                        status=SourceHealthStatus.HEALTHY.value
                        if recs
                        else SourceHealthStatus.STALE.value,
                        freshness_age_s=0 if recs else None,
                        anomaly_flag=False,
                        details_jsonb={"records": len(recs)},
                    )
                )
            except Exception as exc:
                logger.warning("EO adapter %s failed: %s", adapter.source_name, type(exc).__name__)
                session.add(
                    DataSourceHealth(
                        source_name=adapter.source_name,
                        checked_at=now,
                        status=SourceHealthStatus.ERROR.value,
                        anomaly_flag=True,
                        details_jsonb={"error": type(exc).__name__},
                    )
                )
            finally:
                await adapter.aclose()

        # 2. INCOIS PFZ advisories
        pfz_adapter = IncoisPfzAdapter()
        try:
            pfz_res = await pfz_adapter.fetch_pfz_advisories()
            for item in pfz_res.advisories:
                geom_expr = (
                    func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(item.geojson)), 4326)
                    if item.geojson
                    else None
                )
                session.add(
                    PfzAdvisory(
                        site_id=site_map.get(item.site_code) if item.site_code else None,
                        source=item.source,
                        is_official=item.is_official,
                        bulletin_date=item.bulletin_date,
                        advisory_text=item.advisory_text,
                        geom=geom_expr,
                        portal_url=pfz_res.official_portal_url,
                    )
                )
                pfz_count += 1
            session.add(
                DataSourceHealth(
                    source_name=pfz_adapter.source_name,
                    checked_at=now,
                    status=SourceHealthStatus.HEALTHY.value
                    if pfz_res.available
                    else SourceHealthStatus.STALE.value,
                    anomaly_flag=False,
                    details_jsonb={"available": pfz_res.available, "count": pfz_count},
                )
            )
        finally:
            await pfz_adapter.aclose()

        # 3. INCOIS Bloom bulletins (informational only; NEVER alters status_cache)
        bloom_adapter = IncoisBloomAdapter()
        try:
            bulletins = await bloom_adapter.fetch_bloom_bulletins()
            if bulletins:
                prov = await session.scalar(
                    select(SatelliteProvenance)
                    .order_by(SatelliteProvenance.pass_timestamp.desc())
                    .limit(1)
                )
                if prov is not None:
                    for b in bulletins:
                        area_expr = (
                            func.ST_SetSRID(
                                func.ST_GeomFromGeoJSON(json.dumps(b.area_geojson)), 4326
                            )
                            if b.area_geojson
                            else None
                        )
                        session.add(
                            BloomAlert(
                                site_id=site_map.get(b.site_code) if b.site_code else None,
                                provenance_id=prov.id,
                                severity=b.severity,
                                cloud_obscured=False,
                                notice_text=b.notice_text,
                                area_geom=area_expr,
                                detected_at=b.detected_at,
                            )
                        )
                        bloom_count += 1
        finally:
            await bloom_adapter.aclose()

        await session.commit()
        metrics = {
            "provenance_records": provenance_count,
            "pfz_advisories": pfz_count,
            "bloom_alerts": bloom_count,
        }
        logger.info("Satellite EO pipeline complete: %s", metrics)
        return metrics


async def run_cyclone_ingestion_job(
    db: AsyncSession | None = None,
    *,
    cyclone_adapter: ImdCycloneAdapter | None = None,
) -> dict[str, Any]:
    """Fetch official IMD cyclone bulletins, update cyclone tables, and recompute warnings."""
    now = datetime.now(UTC)
    own_adapter = cyclone_adapter is None
    adapter = cyclone_adapter or ImdCycloneAdapter()

    async with _session_scope(db) as session:
        cyclones_upserted = 0
        warnings_count = 0
        try:
            bulletins, warnings = await adapter.fetch_active_cyclones_and_warnings()
            warnings_count = len(warnings)
            for b in bulletins:
                cyc = await session.scalar(select(Cyclone).where(Cyclone.imd_id == b.imd_id))
                if cyc is None:
                    cyc = Cyclone(
                        imd_id=b.imd_id,
                        name=b.name,
                        category=b.category,
                        status=b.status,
                        advisory_text=b.advisory_text,
                        is_official=b.is_official,
                        issued_at=b.issued_at,
                    )
                    session.add(cyc)
                    await session.flush()
                else:
                    cyc.category = b.category
                    cyc.status = b.status
                    cyc.advisory_text = b.advisory_text
                    cyc.issued_at = b.issued_at
                for pt in b.track_points:
                    cone_expr = (
                        func.ST_SetSRID(func.ST_GeomFromGeoJSON(json.dumps(pt.cone_geojson)), 4326)
                        if pt.cone_geojson
                        else None
                    )
                    session.add(
                        CycloneTrackPoint(
                            cyclone_id=cyc.id,
                            point_time=pt.point_time,
                            category=pt.category,
                            wind_kt=pt.wind_kt,
                            position=WKTElement(f"POINT({pt.lon} {pt.lat})", srid=4326),
                            cone_geom=cone_expr,
                        )
                    )
                cyclones_upserted += 1

            session.add(
                DataSourceHealth(
                    source_name=adapter.source_name,
                    checked_at=now,
                    status=SourceHealthStatus.HEALTHY.value
                    if bulletins
                    else SourceHealthStatus.STALE.value,
                    anomaly_flag=False,
                    details_jsonb={"cyclones": cyclones_upserted, "warnings": warnings_count},
                )
            )
            await session.commit()

            if warnings:
                domain_warnings = [
                    OfficialWarning(
                        warning_id=w.warning_id,
                        source=w.source,
                        is_official=True,
                        severity=w.severity,
                        headline=w.title,
                    )
                    for w in warnings
                ]
                transitions = await AdvisoryService().recompute_all_sites(
                    session, official_warnings=domain_warnings, now=now
                )
                await AlertService().dispatch_urgent_alerts(session, transitions, domain_warnings)
        except Exception as exc:
            logger.warning("Cyclone ingestion job error: %s", type(exc).__name__)
            session.add(
                DataSourceHealth(
                    source_name=adapter.source_name,
                    checked_at=now,
                    status=SourceHealthStatus.ERROR.value,
                    anomaly_flag=True,
                    details_jsonb={"error": type(exc).__name__},
                )
            )
            await session.commit()
        finally:
            if own_adapter:
                await adapter.aclose()

        return {"cyclones_upserted": cyclones_upserted, "warnings_count": warnings_count}
