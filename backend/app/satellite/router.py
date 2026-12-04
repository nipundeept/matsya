"""FastAPI router for satellite EO layers, fronts, fish zones, PFZ, blooms, and cyclones."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.core.dependencies import DbSession
from app.satellite.schemas import (
    BloomAlertOut,
    CycloneOut,
    FishAggregationZoneOut,
    GeoJsonFeatureCollectionOut,
    HazardDetectionOut,
    LayerMetadataOut,
    OceanIndicatorOut,
    PfzResponseOut,
    SatelliteProvenanceOut,
)
from app.satellite.service import SatelliteService, _parse_bbox

router = APIRouter(prefix="/api/v1/satellite", tags=["satellite"])
service = SatelliteService()


@router.get("/layers", response_model=list[LayerMetadataOut])
async def list_layers(db: DbSession) -> list[LayerMetadataOut]:
    """List available Earth Observation layer metadata and provenance."""
    return await service.list_layers(db)


@router.get("/layers/{parameter}/geojson", response_model=GeoJsonFeatureCollectionOut)
async def get_layer_geojson(
    parameter: Literal["sst", "chlorophyll", "cloud"],
    db: DbSession,
    response: Response,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_km: float | None = Query(default=None, gt=0.0, le=1000.0),
) -> GeoJsonFeatureCollectionOut:
    """Return GeoJSON FeatureCollection for an EO parameter filtered by bbox or radius."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await service.get_layer_geojson(
        db,
        parameter,
        bbox=_parse_bbox(bbox),
        lat=lat,
        lon=lon,
        radius_km=radius_km,
    )


@router.get("/indicators/{site_id}", response_model=OceanIndicatorOut)
async def get_ocean_indicator(site_id: UUID, db: DbSession) -> OceanIndicatorOut:
    """Return latest SST and Chlorophyll-a indicators for a landing site."""
    return await service.get_ocean_indicator(db, site_id)


@router.get("/fronts", response_model=GeoJsonFeatureCollectionOut)
async def get_fronts(
    db: DbSession,
    response: Response,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
) -> GeoJsonFeatureCollectionOut:
    """Return detected thermal/chlorophyll ocean fronts as GeoJSON."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await service.get_fronts(db, bbox=_parse_bbox(bbox))


@router.get("/fish-zones/{site_id}", response_model=list[FishAggregationZoneOut])
async def get_fish_zones(site_id: UUID, db: DbSession) -> list[FishAggregationZoneOut]:
    """Return non-official satellite heuristic fish aggregation zone hints near a site."""
    return await service.get_fish_zones(db, site_id)


@router.get("/pfz", response_model=PfzResponseOut)
async def get_pfz(
    db: DbSession,
    site_id: UUID | None = None,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_km: float | None = Query(default=None, gt=0.0, le=1000.0),
) -> PfzResponseOut:
    """Return official PFZ advisories filtered spatially or by site."""
    return await service.get_pfz_advisories(
        db,
        site_id=site_id,
        bbox=_parse_bbox(bbox),
        lat=lat,
        lon=lon,
        radius_km=radius_km,
    )


@router.get("/blooms", response_model=list[BloomAlertOut])
async def get_blooms(
    db: DbSession,
    site_id: UUID | None = None,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
) -> list[BloomAlertOut]:
    """Return informational algal bloom watch notices (never alters safety status)."""
    return await service.get_bloom_alerts(db, site_id=site_id, bbox=_parse_bbox(bbox))


@router.get("/cyclones", response_model=list[CycloneOut])
async def get_cyclones(db: DbSession) -> list[CycloneOut]:
    """Return active and recent IMD cyclone track advisories."""
    return await service.get_cyclones(db)


@router.get("/hazards", response_model=list[HazardDetectionOut])
async def get_hazards(
    db: DbSession,
    bbox: str | None = Query(default=None, description="min_lon,min_lat,max_lon,max_lat"),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lon: float | None = Query(default=None, ge=-180.0, le=180.0),
    radius_km: float | None = Query(default=None, gt=0.0, le=1000.0),
) -> list[HazardDetectionOut]:
    """Return EO oil-spill and vessel anomaly hazard detections."""
    return await service.get_hazard_detections(
        db,
        bbox=_parse_bbox(bbox),
        lat=lat,
        lon=lon,
        radius_km=radius_km,
    )


@router.get("/provenance/today", response_model=list[SatelliteProvenanceOut])
async def get_provenance_today(db: DbSession) -> list[SatelliteProvenanceOut]:
    """Return satellite sensor and pass provenance records."""
    return await service.get_today_provenance(db)
