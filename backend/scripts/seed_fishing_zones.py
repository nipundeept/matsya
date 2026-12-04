"""Idempotent seed script for coastal Fish Aggregation & Potential Fishing Zones (PFZ / FAD)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from geoalchemy2 import WKTElement
from pyproj import Geod
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.core.database import async_session_factory, dispose_engine
from app.satellite.models import ConfidenceLevel, FishAggregationZone, SatelliteProvenance, ZoneType

logger = logging.getLogger(__name__)
_GEOD = Geod(ellps="WGS84")

_SEED_PRODUCT_ID = "MATSYA-PFZ-SEED-V1"

COASTAL_FISHING_ZONES: list[dict[str, Any]] = [
    # --- Mangaluru Sector ---
    {
        "site_code": "KAR_MANGALURU",
        "name": "Netravati Thermal Front",
        "zone_type": ZoneType.PFZ.value,
        "lat": 12.8150,
        "lon": 74.7150,
        "radius_km": 6.5,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.89,
        "target_species": ["Indian Mackerel (Bangude)", "Oil Sardine", "Seer Fish"],
        "sea_surface_temp_c": 28.1,
        "chlorophyll_mg_m3": 1.95,
        "depth_meters": 26.0,
        "advisory_note": (
            "Strong thermal gradient 13 km WSW of Netravati bar mouth; "
            "high pelagic bait density."
        ),
    },
    {
        "site_code": "KAR_MANGALURU",
        "name": "Panambur Natural Shoal Reef",
        "zone_type": ZoneType.REEF.value,
        "lat": 12.9250,
        "lon": 74.7450,
        "radius_km": 4.5,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.84,
        "target_species": ["Red Snapper", "Grouper (Kallu)", "Trevally"],
        "sea_surface_temp_c": 28.4,
        "chlorophyll_mg_m3": 1.45,
        "depth_meters": 22.0,
        "advisory_note": "Rocky shoal aggregation ideal for hook-and-line reef fish.",
    },
    {
        "site_code": "KAR_MANGALURU",
        "name": "Suratkal DeepFAD-1",
        "zone_type": ZoneType.FAD.value,
        "lat": 12.9850,
        "lon": 74.6600,
        "radius_km": 3.5,
        "confidence": ConfidenceLevel.MEDIUM.value,
        "index_score": 0.76,
        "target_species": ["Yellowfin Tuna", "Sailfish", "Dorado (Mahi-Mahi)"],
        "sea_surface_temp_c": 27.9,
        "chlorophyll_mg_m3": 1.20,
        "depth_meters": 48.0,
        "advisory_note": "Sub-surface moored FAD at 48m contour; maintain lookout for cargo lanes.",
    },
    {
        "site_code": "KAR_MANGALURU",
        "name": "Ullal Sardine Upwelling Belt",
        "zone_type": ZoneType.PFZ.value,
        "lat": 12.7600,
        "lon": 74.7600,
        "radius_km": 6.0,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.87,
        "target_species": ["Oil Sardine", "Silver Belly", "Anchovy"],
        "sea_surface_temp_c": 27.8,
        "chlorophyll_mg_m3": 2.10,
        "depth_meters": 20.0,
        "advisory_note": "Chlorophyll-a plankton bloom front feeding small pelagic shoals.",
    },
    # --- Malpe Sector ---
    {
        "site_code": "KAR_MALPE",
        "name": "St. Mary's Island Reef FAD",
        "zone_type": ZoneType.FAD.value,
        "lat": 13.3750,
        "lon": 74.6450,
        "radius_km": 3.0,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.91,
        "target_species": ["Indian Mackerel (Bangude)", "Queenfish", "Cobia"],
        "sea_surface_temp_c": 28.3,
        "chlorophyll_mg_m3": 1.80,
        "depth_meters": 19.0,
        "advisory_note": (
            "Sheltered reef buoy West of St. Mary's Island; short run from Malpe Harbour."
        ),
    },
    {
        "site_code": "KAR_MALPE",
        "name": "Malpe Chlorophyll Upwelling",
        "zone_type": ZoneType.PFZ.value,
        "lat": 13.3300,
        "lon": 74.5400,
        "radius_km": 7.0,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.88,
        "target_species": ["Oil Sardine", "Indian Mackerel (Bangude)", "Black Pomfret"],
        "sea_surface_temp_c": 27.6,
        "chlorophyll_mg_m3": 2.25,
        "depth_meters": 38.0,
        "advisory_note": "Active coastal upwelling band spotted on MODIS-Aqua pass.",
    },
    {
        "site_code": "KAR_MALPE",
        "name": "Kaup Bank Tuna Shelf",
        "zone_type": ZoneType.PFZ.value,
        "lat": 13.2100,
        "lon": 74.5950,
        "radius_km": 6.0,
        "confidence": ConfidenceLevel.MEDIUM.value,
        "index_score": 0.79,
        "target_species": ["Yellowfin Tuna", "Seer Fish", "Kingfish (Surmai)"],
        "sea_surface_temp_c": 28.5,
        "chlorophyll_mg_m3": 1.35,
        "depth_meters": 44.0,
        "advisory_note": "Outer shelf break with warm eddy edge favourable for large pelagics.",
    },
    {
        "site_code": "KAR_MALPE",
        "name": "Kundapura Shoal Ridge",
        "zone_type": ZoneType.REEF.value,
        "lat": 13.5900,
        "lon": 74.5800,
        "radius_km": 4.5,
        "confidence": ConfidenceLevel.MEDIUM.value,
        "index_score": 0.74,
        "target_species": ["Red Snapper", "Silver Pomfret", "Ribbon Fish"],
        "sea_surface_temp_c": 28.2,
        "chlorophyll_mg_m3": 1.50,
        "depth_meters": 28.0,
        "advisory_note": "Demersal feeding bank south of Kundapura estuary plume.",
    },
    # --- Karwar Sector ---
    {
        "site_code": "KAR_KARWAR",
        "name": "Karwar Offshore Upwelling",
        "zone_type": ZoneType.PFZ.value,
        "lat": 14.7950,
        "lon": 74.0200,
        "radius_km": 6.5,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.90,
        "target_species": ["Indian Mackerel (Bangude)", "Seer Fish", "Silver Pomfret"],
        "sea_surface_temp_c": 27.7,
        "chlorophyll_mg_m3": 2.15,
        "depth_meters": 32.0,
        "advisory_note": (
            "Cool nutrient-rich water plume 11 km west of Baithkol "
            "inside safe territorial waters."
        ),
    },
    {
        "site_code": "KAR_KARWAR",
        "name": "Devgad Island Moored FAD",
        "zone_type": ZoneType.FAD.value,
        "lat": 14.8250,
        "lon": 74.0600,
        "radius_km": 3.2,
        "confidence": ConfidenceLevel.HIGH.value,
        "index_score": 0.85,
        "target_species": ["Trevally", "Kingfish (Surmai)", "Barracuda"],
        "sea_surface_temp_c": 28.0,
        "chlorophyll_mg_m3": 1.68,
        "depth_meters": 24.0,
        "advisory_note": "High-visibility anchored FAD near Devgad lighthouse channel.",
    },
]


async def _ensure_seed_provenance(db: AsyncSession) -> SatelliteProvenance:
    prov = await db.scalar(
        select(SatelliteProvenance).where(SatelliteProvenance.product_id == _SEED_PRODUCT_ID)
    )
    if prov is not None:
        return prov
    prov = SatelliteProvenance(
        satellite_name="MODIS-Aqua / Oceansat-3",
        sensor_name="OCM / MODIS",
        product_id=_SEED_PRODUCT_ID,
        parameter="pfz",
        pass_timestamp=datetime.now(UTC),
        spatial_resolution_m=1000.0,
        cloud_cover_pct=8.0,
        source_url="https://incois.gov.in/portal/pfz/pfz.jsp",
    )
    db.add(prov)
    await db.flush()
    return prov


async def seed_fishing_zones(db: AsyncSession) -> int:
    """Idempotently upsert coastal PFZ / FAD / REEF hotspots linked to seeded harbours."""
    prov = await _ensure_seed_provenance(db)
    site_rows = (
        await db.execute(
            select(
                LandingSite.id,
                LandingSite.code,
                func.ST_Y(LandingSite.location).label("lat"),
                func.ST_X(LandingSite.location).label("lon"),
            )
        )
    ).all()
    sites_by_code = {code: (sid, float(lat), float(lon)) for sid, code, lat, lon in site_rows}
    if not sites_by_code:
        logger.warning("No landing_sites found; skipping fishing zone seed.")
        return 0

    now = datetime.now(UTC)
    today = now.date()
    expires_at = now + timedelta(hours=48)
    upserted = 0

    for item in COASTAL_FISHING_ZONES:
        site_info = sites_by_code.get(item["site_code"]) or next(iter(sites_by_code.values()))
        site_id, site_lat, site_lon = site_info
        z_lat = float(item["lat"])
        z_lon = float(item["lon"])
        fwd_az, _, dist_m = _GEOD.inv(site_lon, site_lat, z_lon, z_lat)
        dist_km = round(dist_m / 1000.0, 2)
        bearing_deg = round((fwd_az + 360.0) % 360.0, 1)

        existing = await db.scalar(
            select(FishAggregationZone).where(
                FishAggregationZone.site_id == site_id,
                FishAggregationZone.name == item["name"],
            )
        )
        point_wkt = f"POINT({z_lon} {z_lat})"
        if existing is None:
            db.add(
                FishAggregationZone(
                    site_id=site_id,
                    provenance_id=prov.id,
                    name=item["name"],
                    zone_type=item["zone_type"],
                    centroid=WKTElement(point_wkt, srid=4326),
                    latitude=z_lat,
                    longitude=z_lon,
                    radius_km=float(item["radius_km"]),
                    distance_km=dist_km,
                    bearing_deg=bearing_deg,
                    confidence=item["confidence"],
                    index_score=float(item["index_score"]),
                    target_species=list(item["target_species"]),
                    sea_surface_temp_c=float(item["sea_surface_temp_c"]),
                    chlorophyll_mg_m3=float(item["chlorophyll_mg_m3"]),
                    depth_meters=float(item["depth_meters"]),
                    advisory_note=item["advisory_note"],
                    valid_date=today,
                    valid_until=expires_at,
                    is_active=True,
                )
            )
        else:
            existing.zone_type = item["zone_type"]
            existing.centroid = WKTElement(point_wkt, srid=4326)
            existing.latitude = z_lat
            existing.longitude = z_lon
            existing.radius_km = float(item["radius_km"])
            existing.distance_km = dist_km
            existing.bearing_deg = bearing_deg
            existing.confidence = item["confidence"]
            existing.index_score = float(item["index_score"])
            existing.target_species = list(item["target_species"])
            existing.sea_surface_temp_c = float(item["sea_surface_temp_c"])
            existing.chlorophyll_mg_m3 = float(item["chlorophyll_mg_m3"])
            existing.depth_meters = float(item["depth_meters"])
            existing.advisory_note = item["advisory_note"]
            existing.valid_date = today
            existing.valid_until = expires_at
            existing.is_active = True
        upserted += 1

    await db.flush()
    return upserted


async def _cli_main() -> None:
    async with async_session_factory() as session:
        count = await seed_fishing_zones(session)
        await session.commit()
        print(f"Seeded {count} coastal Fish Aggregation Zones.")
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_cli_main())
