"""FastAPI router for landing sites, safety statuses, forecasts, ratings, and health."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.advisory.schemas import (
    CompactSiteSummaryOut,
    DataSourceHealthOut,
    ForecastSlotOut,
    LandingSiteOut,
    SiteRatingOut,
    SiteStatusResponse,
)
from app.advisory.service import AdvisoryService
from app.core.dependencies import DbSession, check_etag_not_modified, not_modified_response

router = APIRouter(prefix="/api/v1", tags=["advisory"])
service = AdvisoryService()


@router.get("/sites", response_model=list[LandingSiteOut])
async def list_sites(
    db: DbSession,
    district: str | None = None,
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
) -> list[LandingSiteOut]:
    """List active coastal landing sites, optionally filtered by district or ordered by distance."""
    return await service.list_sites(db, district=district, lat=lat, lon=lon)


@router.get("/sites/{site_id}", response_model=LandingSiteOut)
async def get_site(site_id: UUID, db: DbSession) -> LandingSiteOut:
    """Return metadata and coordinates for a single landing site."""
    return await service.get_site(db, site_id)


@router.get("/sites/{site_id}/status", response_model=SiteStatusResponse)
async def get_site_status(
    site_id: UUID,
    db: DbSession,
    response: Response,
    lang: Literal["kn", "en", "hi"] = "kn",
) -> SiteStatusResponse:
    """Return current and 3-day deterministic 3-hourly safety status for a site."""
    response.headers["Cache-Control"] = "public, max-age=180"
    return await service.get_site_status(db, site_id, lang=lang)


@router.get("/sites/{site_id}/summary", response_model=CompactSiteSummaryOut)
async def get_site_summary(
    site_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    lang: Literal["kn", "en", "hi"] = "kn",
) -> CompactSiteSummaryOut | Response:
    """Return compact low-bandwidth summary with ETag / 304 Not Modified support."""
    summary, etag = await service.get_compact_summary(db, site_id, lang=lang)
    if check_etag_not_modified(request, response, etag, max_age_s=180):
        return not_modified_response(etag, max_age_s=180)
    return summary


@router.get("/sites/{site_id}/forecasts", response_model=list[ForecastSlotOut])
async def get_site_forecasts(site_id: UUID, db: DbSession) -> list[ForecastSlotOut]:
    """Return normalized marine forecast slots for a landing site."""
    return await service.get_site_forecasts(db, site_id)


@router.get("/sites/{site_id}/rating", response_model=SiteRatingOut)
async def get_site_rating(
    site_id: UUID,
    db: DbSession,
    lang: Literal["kn", "en", "hi"] = "kn",
) -> SiteRatingOut:
    """Return deterministic sea-condition rating (Calm/Moderate/Rough) for a site."""
    return await service.get_site_rating(db, site_id, lang=lang)


@router.get("/health/sources", response_model=list[DataSourceHealthOut])
async def get_data_source_health(db: DbSession) -> list[DataSourceHealthOut]:
    """Return recent freshness and anomaly status entries for external forecast sources."""
    return await service.get_data_source_health(db)
