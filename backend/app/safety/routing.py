"""Hazard evaluation and safe-harbour routing via PostGIS and optional OSRM."""

from __future__ import annotations

import logging
from uuid import UUID

import httpx
from geoalchemy2 import Geography, WKTElement
from pyproj import Geod
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite, RiskLevel, StatusCache
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.protocols import LandRouterProvider, RouteGeometryResult
from app.safety.models import Helpline, RestrictedZone, SafeLocation, SafeRouteRequest
from app.safety.schemas import (
    SAFE_ROUTE_DISCLAIMER,
    HelplineOut,
    SafeLocationOut,
    SafeRouteOut,
)
from app.satellite.models import CycloneTrackPoint

logger = logging.getLogger(__name__)
_GEOD = Geod(ellps="WGS84")


def _geodesic_summary(
    origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float
) -> tuple[float, float]:
    """Return (distance_km, forward_bearing_deg in [0, 360))."""
    fwd_az, _back_az, dist_m = _GEOD.inv(origin_lon, origin_lat, dest_lon, dest_lat)
    bearing = (fwd_az + 360.0) % 360.0
    return round(dist_m / 1000.0, 3), round(bearing, 1)


class OsrmLandRouter:
    """Async OSRM client implementing LandRouterProvider with geodesic fallback."""

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url if base_url is not None else get_settings().OSRM_BASE_URL) or ""

    async def compute_route(
        self,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
    ) -> RouteGeometryResult:
        dist_km, _ = _geodesic_summary(origin_lat, origin_lon, dest_lat, dest_lon)
        fallback = RouteGeometryResult(
            coordinates=[(origin_lon, origin_lat), (dest_lon, dest_lat)],
            distance_m=dist_km * 1000.0,
            duration_s=dist_km * 180.0,
            provider="geodesic_fallback",
        )
        if not self.base_url.strip():
            return fallback

        url = (
            f"{self.base_url.rstrip('/')}/route/v1/driving/"
            f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
        )
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    url, params={"overview": "full", "geometries": "geojson"}
                )
                resp.raise_for_status()
                data = resp.json()
                route = data["routes"][0]
                coords = [(float(lon), float(lat)) for lon, lat in route["geometry"]["coordinates"]]
                return RouteGeometryResult(
                    coordinates=coords,
                    distance_m=float(route["distance"]),
                    duration_s=float(route["duration"]),
                    provider="osrm",
                )
        except Exception as exc:
            logger.warning("OSRM routing fallback triggered: %s", type(exc).__name__)
            return fallback


def _localized_name(obj: SafeLocation | Helpline, lang: str) -> str:
    if lang == "kn" and obj.name_kn:
        return obj.name_kn
    if lang == "hi" and obj.name_hi:
        return obj.name_hi
    return obj.name_en


class SafeRoutingService:
    """Evaluates coastal hazards and computes nearest valid safe-location guidance."""

    async def evaluate_hazards(
        self, db: AsyncSession, lat: float, lon: float
    ) -> list[str]:
        hazards: list[str] = []
        pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)

        # 1. Nearby landing sites currently at NO_GO.
        no_go_sites = (
            await db.execute(
                select(LandingSite.name_en)
                .join(StatusCache, StatusCache.site_id == LandingSite.id)
                .where(
                    LandingSite.is_active.is_(True),
                    StatusCache.risk_level == RiskLevel.NO_GO.value,
                    func.ST_DWithin(
                        cast(LandingSite.location, Geography),
                        cast(pt, Geography),
                        LandingSite.hazard_radius_m,
                    ),
                )
                .distinct()
            )
        ).scalars().all()
        for site_name in no_go_sites:
            hazards.append(f"NO_GO_SITE:{site_name}")

        # 2. Restricted marine zones containing this point.
        zones = (
            await db.execute(
                select(RestrictedZone.name).where(
                    RestrictedZone.is_active.is_(True),
                    func.ST_Intersects(RestrictedZone.geom, pt),
                )
            )
        ).scalars().all()
        for zone_name in zones:
            hazards.append(f"RESTRICTED_ZONE:{zone_name}")

        # 3. Cyclone warning cones intersecting this point.
        cones = (
            await db.execute(
                select(CycloneTrackPoint.id).where(
                    CycloneTrackPoint.cone_geom.is_not(None),
                    func.ST_Intersects(CycloneTrackPoint.cone_geom, pt),
                )
            )
        ).scalars().all()
        if cones:
            hazards.append("CYCLONE_CONE")

        return hazards

    async def list_safe_locations(
        self, db: AsyncSession, lang: str = "en"
    ) -> list[SafeLocationOut]:
        stmt = (
            select(
                SafeLocation,
                func.ST_Y(SafeLocation.geom).label("lat"),
                func.ST_X(SafeLocation.geom).label("lon"),
            )
            .where(SafeLocation.is_active.is_(True))
            .order_by(SafeLocation.name_en.asc())
        )
        rows = (await db.execute(stmt)).all()
        return [
            SafeLocationOut(
                id=loc.id,
                name=_localized_name(loc, lang),
                location_type=loc.location_type,  # type: ignore[arg-type]
                lat=float(loc_lat),
                lon=float(loc_lon),
                shelter_capacity=loc.shelter_capacity,
                contact_phone=loc.contact_phone,
                facilities=loc.facilities_jsonb,
            )
            for loc, loc_lat, loc_lon in rows
        ]

    async def compute_safe_route(
        self,
        db: AsyncSession,
        *,
        user_id: UUID | None,
        lat: float,
        lon: float,
        prefer_type: str | None = None,
        lang: str = "en",
        land_router: LandRouterProvider | None = None,
    ) -> SafeRouteOut:
        origin_pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        hazards = await self.evaluate_hazards(db, lat, lon)

        # Exclude safe locations linked to NO_GO landing sites or inside restricted zones.
        no_go_site_ids = select(StatusCache.site_id).where(
            StatusCache.risk_level == RiskLevel.NO_GO.value
        )
        in_restricted = (
            select(RestrictedZone.id)
            .where(
                RestrictedZone.is_active.is_(True),
                func.ST_Intersects(RestrictedZone.geom, SafeLocation.geom),
            )
            .exists()
        )

        stmt = (
            select(
                SafeLocation,
                func.ST_Y(SafeLocation.geom).label("dest_lat"),
                func.ST_X(SafeLocation.geom).label("dest_lon"),
            )
            .where(
                SafeLocation.is_active.is_(True),
                (SafeLocation.site_id.is_(None)) | (~SafeLocation.site_id.in_(no_go_site_ids)),
                ~in_restricted,
            )
            .order_by(
                func.ST_Distance(cast(SafeLocation.geom, Geography), cast(origin_pt, Geography))
            )
        )
        if prefer_type is not None:
            preferred_stmt = stmt.where(SafeLocation.location_type == prefer_type).limit(1)
            row = (await db.execute(preferred_stmt)).first()
            if row is None:
                row = (await db.execute(stmt.limit(1))).first()
        else:
            row = (await db.execute(stmt.limit(1))).first()

        if row is None:
            raise NotFoundError(
                "No safe harbour or shelter currently available.",
                code="NO_SAFE_LOCATION",
            )

        target, dest_lat, dest_lon = row
        dest_lat_f = float(dest_lat)
        dest_lon_f = float(dest_lon)

        dist_km, bearing_deg = _geodesic_summary(lat, lon, dest_lat_f, dest_lon_f)
        router_impl = land_router or OsrmLandRouter()
        route_res = await router_impl.compute_route(lat, lon, dest_lat_f, dest_lon_f)

        coords_list = [[c_lon, c_lat] for c_lon, c_lat in route_res.coordinates]
        route_geojson = {"type": "LineString", "coordinates": coords_list}
        line_wkt = (
            "LINESTRING("
            + ", ".join(f"{c_lon} {c_lat}" for c_lon, c_lat in route_res.coordinates)
            + ")"
        )

        helpline_rows = list(
            await db.scalars(
                select(Helpline)
                .where(Helpline.is_active.is_(True))
                .order_by(Helpline.display_order.asc())
                .limit(10)
            )
        )
        helplines = [
            HelplineOut(
                id=h.id,
                name=_localized_name(h, lang),
                category=h.category,  # type: ignore[arg-type]
                phone_number=h.phone_number,
                whatsapp_number=h.whatsapp_number,
                is_official=h.is_official,
            )
            for h in helpline_rows
        ]

        db.add(
            SafeRouteRequest(
                user_id=user_id,
                origin=WKTElement(f"POINT({lon} {lat})", srid=4326),
                target_safe_location_id=target.id,
                hazard_detected=bool(hazards),
                route_geom=WKTElement(line_wkt, srid=4326),
                distance_km=dist_km,
                bearing_deg=bearing_deg,
            )
        )
        await db.commit()

        return SafeRouteOut(
            hazard_exposure=hazards,
            nearest_safe_location=SafeLocationOut(
                id=target.id,
                name=_localized_name(target, lang),
                location_type=target.location_type,  # type: ignore[arg-type]
                lat=dest_lat_f,
                lon=dest_lon_f,
                shelter_capacity=target.shelter_capacity,
                contact_phone=target.contact_phone,
                facilities=target.facilities_jsonb,
            ),
            distance_km=dist_km,
            bearing_deg=bearing_deg,
            route_geojson=route_geojson,
            map_link=f"https://www.openstreetmap.org/?mlat={dest_lat_f:.5f}&mlon={dest_lon_f:.5f}#map=14/{dest_lat_f:.5f}/{dest_lon_f:.5f}",
            helplines=helplines,
            disclaimer=SAFE_ROUTE_DISCLAIMER,
        )
