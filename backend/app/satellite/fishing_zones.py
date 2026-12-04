"""Safety-gated PostGIS service and FastAPI router for Fish Aggregation & PFZ hotspots."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from geoalchemy2 import Geography
from pyproj import Geod
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.advisory.service import AdvisoryService
from app.core.dependencies import DbSession
from app.core.exceptions import NotFoundError
from app.safety.routing import SafeRoutingService
from app.safety.service import GeofenceService
from app.satellite.models import FishAggregationZone
from app.satellite.schemas import (
    FISH_HINT_DISCLAIMER,
    FishZoneOut,
    FishZoneRouteOut,
    SafetyClearance,
)

logger = logging.getLogger(__name__)
_GEOD = Geod(ellps="WGS84")
_BOAT_SPEED_KNOTS = 8.0
_KNOT_TO_KMH = 1.852

router = APIRouter(prefix="/api/v1/fishing-zones", tags=["fishing-zones"])


def _confidence_label(confidence: str) -> Literal["High", "Medium", "Low"]:
    upper = confidence.upper()
    if upper == "HIGH":
        return "High"
    if upper == "MEDIUM":
        return "Medium"
    return "Low"


def _bearing_deg(orig_lat: float, orig_lon: float, dest_lat: float, dest_lon: float) -> float:
    fwd_az, _, _ = _GEOD.inv(orig_lon, orig_lat, dest_lon, dest_lat)
    return round((fwd_az + 360.0) % 360.0, 1)


def _distance_bearing(
    orig_lat: float, orig_lon: float, dest_lat: float, dest_lon: float
) -> tuple[float, float]:
    fwd_az, _, dist_m = _GEOD.inv(orig_lon, orig_lat, dest_lon, dest_lat)
    return round(dist_m / 1000.0, 2), round((fwd_az + 360.0) % 360.0, 1)


def _compute_safety_clearance(
    *,
    harbour_name: str,
    harbour_risk: str,
    in_restricted: bool,
    zone_names: list[str],
) -> tuple[SafetyClearance, str | None]:
    if in_restricted:
        joined = ", ".join(zone_names) if zone_names else "restricted waters"
        return (
            "RESTRICTED_NO_GO",
            f"Prohibited/Restricted zone ({joined}). Entry is not permitted.",
        )
    if harbour_risk == "NO_GO":
        return (
            "RESTRICTED_NO_GO",
            f"Sea weather hold at {harbour_name} (NO-GO). Do NOT sail to this zone.",
        )
    if harbour_risk == "CAUTION":
        return (
            "CAUTION_REQUIRED",
            f"Caution advisory at {harbour_name}. Small boats exercise extreme vigilance.",
        )
    if harbour_risk == "NO_DATA":
        return (
            "CAUTION_REQUIRED",
            f"Harbour forecast at {harbour_name} is stale/unavailable; check INCOIS warnings.",
        )
    return "SAFE_TO_FISH", None


class FishAggregationService:
    """Queries PFZ / FAD hotspots via PostGIS with harbour weather & geofence safety gating."""

    def __init__(
        self,
        *,
        advisory_service: AdvisoryService | None = None,
        geofence_service: GeofenceService | None = None,
        routing_service: SafeRoutingService | None = None,
    ) -> None:
        self._advisory = advisory_service or AdvisoryService()
        self._geofence = geofence_service or GeofenceService()
        self._routing = routing_service or SafeRoutingService()

    async def _site_status_cached(
        self,
        db: AsyncSession,
        site_id: UUID,
        fallback_name: str,
        cache: dict[UUID, tuple[str, str]],
    ) -> tuple[str, str]:
        if site_id in cache:
            return cache[site_id]
        try:
            status = await self._advisory.get_site_status(db, site_id, lang="en")
            result = (status.site.name, status.current_status.risk_level)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Harbour status fallback for site=%s: %s", site_id, exc)
            result = (fallback_name, "NO_DATA")
        cache[site_id] = result
        return result

    async def _hydrate_zone(
        self,
        db: AsyncSession,
        zone: FishAggregationZone,
        site_name: str,
        z_lat: float,
        z_lon: float,
        *,
        distance_km: float,
        bearing_deg: float,
        site_cache: dict[UUID, tuple[str, str]],
    ) -> FishZoneOut:
        harbour_name, harbour_risk = await self._site_status_cached(
            db, zone.site_id, site_name, site_cache
        )
        geofence = await self._geofence.check_point(db, z_lat, z_lon)
        zone_names = [str(z.get("name", "Restricted")) for z in geofence.zones]
        clearance, warning = _compute_safety_clearance(
            harbour_name=harbour_name,
            harbour_risk=harbour_risk,
            in_restricted=geofence.in_restricted_zone,
            zone_names=zone_names,
        )
        valid_risk = (
            harbour_risk if harbour_risk in ("GO", "CAUTION", "NO_GO", "NO_DATA") else "NO_DATA"
        )
        return FishZoneOut(
            id=zone.id,
            name=zone.name,
            zone_type=zone.zone_type,  # type: ignore[arg-type]
            site_id=zone.site_id,
            nearest_harbour=harbour_name,
            harbour_risk=valid_risk,  # type: ignore[arg-type]
            latitude=round(z_lat, 5),
            longitude=round(z_lon, 5),
            radius_km=float(zone.radius_km),
            target_species=list(zone.target_species or []),
            confidence=zone.confidence,  # type: ignore[arg-type]
            confidence_label=_confidence_label(zone.confidence),
            confidence_score=float(zone.index_score),
            sea_surface_temp_c=zone.sea_surface_temp_c,
            chlorophyll_mg_m3=zone.chlorophyll_mg_m3,
            depth_meters=zone.depth_meters,
            advisory_note=zone.advisory_note,
            valid_date=zone.valid_date,
            valid_until=zone.valid_until,
            distance_km=round(distance_km, 2),
            bearing_deg=round(bearing_deg, 1),
            safety_clearance=clearance,
            safety_warning=warning,
            in_restricted_zone=geofence.in_restricted_zone,
            is_official=False,
            disclaimer=FISH_HINT_DISCLAIMER,
        )

    @staticmethod
    def _matches_species(zone: FishAggregationZone, species: str | None) -> bool:
        if not species or not species.strip():
            return True
        needle = species.strip().casefold()
        return any(needle in sp.casefold() for sp in (zone.target_species or []))

    async def list_zones(
        self,
        db: AsyncSession,
        *,
        harbour_id: UUID | None = None,
        zone_type: Literal["PFZ", "FAD", "REEF"] | None = None,
        species: str | None = None,
    ) -> list[FishZoneOut]:
        """List active coastal fish aggregation zones with safety clearance metadata."""
        now = datetime.now(UTC)
        stmt = (
            select(
                FishAggregationZone,
                LandingSite.name_en.label("site_name"),
                func.ST_Y(FishAggregationZone.centroid).label("lat"),
                func.ST_X(FishAggregationZone.centroid).label("lon"),
            )
            .join(LandingSite, FishAggregationZone.site_id == LandingSite.id)
            .where(
                FishAggregationZone.is_active.is_(True),
                (FishAggregationZone.valid_until.is_(None))
                | (FishAggregationZone.valid_until >= now),
            )
            .order_by(FishAggregationZone.index_score.desc(), FishAggregationZone.name.asc())
        )
        if harbour_id is not None:
            stmt = stmt.where(FishAggregationZone.site_id == harbour_id)
        if zone_type is not None:
            stmt = stmt.where(FishAggregationZone.zone_type == zone_type)

        rows = (await db.execute(stmt.limit(100))).all()
        site_cache: dict[UUID, tuple[str, str]] = {}
        out: list[FishZoneOut] = []
        for zone, site_name, z_lat, z_lon in rows:
            if not self._matches_species(zone, species):
                continue
            lat_f = float(zone.latitude if zone.latitude is not None else z_lat)
            lon_f = float(zone.longitude if zone.longitude is not None else z_lon)
            out.append(
                await self._hydrate_zone(
                    db,
                    zone,
                    str(site_name),
                    lat_f,
                    lon_f,
                    distance_km=float(zone.distance_km),
                    bearing_deg=float(zone.bearing_deg),
                    site_cache=site_cache,
                )
            )
        return out

    async def find_nearby_zones(
        self,
        db: AsyncSession,
        *,
        lat: float,
        lon: float,
        radius_km: float = 50.0,
        zone_type: Literal["PFZ", "FAD", "REEF"] | None = None,
        species: str | None = None,
    ) -> list[FishZoneOut]:
        """Rank active fish aggregation zones within `radius_km` using PostGIS Geography."""
        now = datetime.now(UTC)
        origin_pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        dist_m_expr = func.ST_Distance(
            cast(FishAggregationZone.centroid, Geography),
            cast(origin_pt, Geography),
        )
        stmt = (
            select(
                FishAggregationZone,
                LandingSite.name_en.label("site_name"),
                func.ST_Y(FishAggregationZone.centroid).label("lat"),
                func.ST_X(FishAggregationZone.centroid).label("lon"),
                dist_m_expr.label("dist_m"),
            )
            .join(LandingSite, FishAggregationZone.site_id == LandingSite.id)
            .where(
                FishAggregationZone.is_active.is_(True),
                (FishAggregationZone.valid_until.is_(None))
                | (FishAggregationZone.valid_until >= now),
                func.ST_DWithin(
                    cast(FishAggregationZone.centroid, Geography),
                    cast(origin_pt, Geography),
                    radius_km * 1000.0,
                ),
            )
            .order_by(dist_m_expr.asc(), FishAggregationZone.index_score.desc())
        )
        if zone_type is not None:
            stmt = stmt.where(FishAggregationZone.zone_type == zone_type)

        rows = (await db.execute(stmt.limit(50))).all()
        site_cache: dict[UUID, tuple[str, str]] = {}
        out: list[FishZoneOut] = []
        for zone, site_name, z_lat, z_lon, dist_m in rows:
            if not self._matches_species(zone, species):
                continue
            lat_f = float(zone.latitude if zone.latitude is not None else z_lat)
            lon_f = float(zone.longitude if zone.longitude is not None else z_lon)
            dist_km = float(dist_m) / 1000.0
            bearing = _bearing_deg(lat, lon, lat_f, lon_f)
            out.append(
                await self._hydrate_zone(
                    db,
                    zone,
                    str(site_name),
                    lat_f,
                    lon_f,
                    distance_km=dist_km,
                    bearing_deg=bearing,
                    site_cache=site_cache,
                )
            )
        return out

    async def compute_zone_route(
        self,
        db: AsyncSession,
        *,
        zone_id: UUID,
        lat: float,
        lon: float,
    ) -> FishZoneRouteOut:
        """Compute safety-checked waypoint route from vessel `(lat, lon)` to target zone."""
        row = (
            await db.execute(
                select(
                    FishAggregationZone,
                    LandingSite.name_en.label("site_name"),
                    func.ST_Y(FishAggregationZone.centroid).label("lat"),
                    func.ST_X(FishAggregationZone.centroid).label("lon"),
                )
                .join(LandingSite, FishAggregationZone.site_id == LandingSite.id)
                .where(FishAggregationZone.id == zone_id)
            )
        ).first()
        if row is None:
            raise NotFoundError("Fishing zone not found.", code="FISHING_ZONE_NOT_FOUND")

        zone, site_name, z_lat, z_lon = row
        lat_f = float(zone.latitude if zone.latitude is not None else z_lat)
        lon_f = float(zone.longitude if zone.longitude is not None else z_lon)
        dist_km, bearing_deg = _distance_bearing(lat, lon, lat_f, lon_f)
        travel_minutes = round((dist_km / (_BOAT_SPEED_KNOTS * _KNOT_TO_KMH)) * 60.0, 1)

        site_cache: dict[UUID, tuple[str, str]] = {}
        zone_out = await self._hydrate_zone(
            db,
            zone,
            str(site_name),
            lat_f,
            lon_f,
            distance_km=dist_km,
            bearing_deg=bearing_deg,
            site_cache=site_cache,
        )
        hazards = await self._routing.evaluate_hazards(db, lat_f, lon_f)

        origin_geofence = await self._geofence.check_point(db, lat, lon)
        clearance = zone_out.safety_clearance
        warning = zone_out.safety_warning
        if origin_geofence.in_restricted_zone:
            clearance = "RESTRICTED_NO_GO"
            names = ", ".join(str(z.get("name", "Restricted")) for z in origin_geofence.zones)
            warning = f"Vessel currently inside restricted zone ({names}). Exit safely immediately."

        return FishZoneRouteOut(
            zone=zone_out,
            origin_lat=round(lat, 5),
            origin_lon=round(lon, 5),
            distance_km=dist_km,
            bearing_deg=bearing_deg,
            estimated_travel_minutes=travel_minutes,
            travel_speed_knots=_BOAT_SPEED_KNOTS,
            safety_clearance=clearance,
            safety_warning=warning,
            hazard_exposure=hazards,
            waypoints=[[round(lat, 5), round(lon, 5)], [round(lat_f, 5), round(lon_f, 5)]],
            disclaimer=(
                "Guidance only, not navigation. Always verify INCOIS/Coast Guard alerts (1554)."
            ),
        )


_service = FishAggregationService()


@router.get("", response_model=list[FishZoneOut])
async def list_fishing_zones(
    db: DbSession,
    harbour_id: UUID | None = Query(default=None),
    zone_type: Literal["PFZ", "FAD", "REEF"] | None = Query(default=None),
    species: str | None = Query(default=None, max_length=80),
) -> list[FishZoneOut]:
    """List active fish aggregation zones filtered by harbour, zone type, or species."""
    return await _service.list_zones(
        db, harbour_id=harbour_id, zone_type=zone_type, species=species
    )


@router.get("/nearby", response_model=list[FishZoneOut])
async def list_nearby_fishing_zones(
    db: DbSession,
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
    radius_km: float = Query(default=50.0, gt=0.0, le=500.0),
    zone_type: Literal["PFZ", "FAD", "REEF"] | None = Query(default=None),
    species: str | None = Query(default=None, max_length=80),
) -> list[FishZoneOut]:
    """Rank active fish aggregation zones within radius_km with harbour safety gating."""
    return await _service.find_nearby_zones(
        db,
        lat=lat,
        lon=lon,
        radius_km=radius_km,
        zone_type=zone_type,
        species=species,
    )


@router.get("/{zone_id}/route", response_model=FishZoneRouteOut)
async def get_fishing_zone_route(
    zone_id: UUID,
    db: DbSession,
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
) -> FishZoneRouteOut:
    """Compute distance, compass bearing, 8-knot ETA, and safety checks to a fishing zone."""
    return await _service.compute_zone_route(db, zone_id=zone_id, lat=lat, lon=lon)
