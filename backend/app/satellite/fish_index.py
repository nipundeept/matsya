# FILE:                  backend/app/satellite/fish_index.py
# PURPOSE:               Computes heuristic fish-aggregation candidate zones (F10) and serves official INCOIS Potential Fishing Zone (PFZ) advisories with fallback (F11).
# FEATURES:              Fish aggregation index (F10), Official PFZ display (F11)
# TECH:                  `numpy`, `pyproj.Geod` (WGS84 geodesic distance & forward compass bearing), PostGIS, `shapely`.
# CONTENTS TO IMPLEMENT:
#   - `compute_habitat_suitability(sst_c, sst_anomaly_c, chl_a_mg_m3, front_distance_km) -> tuple[float, ConfidenceBand]`
#   - `class FishIndexService`:
#     * `async def compute_and_store_zones(db, site_id: UUID, provenance_id: UUID) -> list[FishAggregationZone]`
#       (scores candidate grid cells off landing site, computes centroid `SRID 4326`, geodesic distance km, compass bearing deg, confidence `LOW`/`MEDIUM`/`HIGH`)
#     * `async def get_site_fish_zones(db, site_id: UUID) -> list[FishAggregationZoneOut]` (explicitly labeled non-official advisory, never catch guarantee)
#     * `async def get_official_pfz(db, site_id: UUID | None = None) -> PfzResponseOut`
#       (returns INCOIS PFZ advisories when available; if unavailable/non-ingestible, returns empty list + official INCOIS portal reference note)
# INPUTS:                `ocean_indicators`, `ocean_fronts`, `landing_sites`, and `pfz_advisories` from `incois_pfz.py`.
# OUTPUTS:               Persisted `fish_aggregation_zones` and combined F10 + F11 DTOs for Web Map, Daily Messages (F3), and WhatsApp Q&A.
# CONNECTS TO:           app/satellite/models.py, app/satellite/layers.py, app/satellite/fronts.py, app/ingestion/incois_pfz.py, app/alerts/service.py, app/satellite/router.py.
# DATA NOTES:            Use WGS84 geodesic (`pyproj.Geod(ellps="WGS84")`) for accurate distance (km) and azimuth bearing (`0-360` deg).
# GOTCHAS:               NEVER present F10 as an official INCOIS PFZ or a guaranteed catch; always keep F10 and F11 visually and semantically distinct.
# TODO:                  1) Implement heuristic habitat suitability function (weights marked `TODO` for validation)
#                        2) Compute geodesic distance & bearing from landing site 3) Implement F11 PFZ query with graceful unavailable fallback.

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from geoalchemy2 import WKTElement
from pyproj import Geod
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.satellite.models import ConfidenceLevel, FishAggregationZone, OceanIndicator
from app.satellite.schemas import (
    FishAggregationZoneOut,
    PfzResponseOut,
)
from app.satellite.service import SatelliteService

_GEOD = Geod(ellps="WGS84")


def compute_habitat_suitability(
    sst_c: float | None,
    sst_anomaly_c: float | None,
    chl_a_mg_m3: float | None,
    front_distance_km: float | None,
) -> tuple[float, ConfidenceLevel]:
    """Heuristic habitat suitability score in [0, 1] (weights TODO: validate with domain team)."""
    score = 0.0
    signals = 0

    # TODO: confirm operational Karnataka coastal SST/Chl-a suitability weights.
    if sst_c is not None:
        signals += 1
        sst_score = max(0.0, 1.0 - abs(sst_c - 28.5) / 4.0)
        score += 0.30 * sst_score
    if sst_anomaly_c is not None:
        signals += 1
        anom_score = max(0.0, 1.0 - abs(sst_anomaly_c) / 2.5)
        score += 0.15 * anom_score
    if chl_a_mg_m3 is not None:
        signals += 1
        chl_score = min(1.0, max(0.0, chl_a_mg_m3 / 2.0))
        score += 0.30 * chl_score
    if front_distance_km is not None:
        signals += 1
        front_score = max(0.0, 1.0 - front_distance_km / 50.0)
        score += 0.25 * front_score

    clamped = min(1.0, max(0.0, round(score, 3)))
    if signals >= 3 and clamped >= 0.65:
        band = ConfidenceLevel.HIGH
    elif signals >= 2 and clamped >= 0.35:
        band = ConfidenceLevel.MEDIUM
    else:
        band = ConfidenceLevel.LOW
    return clamped, band


class FishIndexService:
    """Computes heuristic fish aggregation hints (F10) and serves official PFZ (F11)."""

    def __init__(self) -> None:
        self._base = SatelliteService()

    async def compute_and_store_zones(
        self,
        db: AsyncSession,
        site_id: UUID,
        provenance_id: UUID,
    ) -> list[FishAggregationZone]:
        """Score offshore candidate zone for a landing site using WGS84 geodesic distance/bearing."""
        site_row = (
            await db.execute(
                select(
                    LandingSite.id,
                    func.ST_Y(LandingSite.location).label("lat"),
                    func.ST_X(LandingSite.location).label("lon"),
                ).where(LandingSite.id == site_id)
            )
        ).first()
        if site_row is None:
            return []

        ind = await db.scalar(
            select(OceanIndicator)
            .where(OceanIndicator.site_id == site_id)
            .order_by(OceanIndicator.observed_at.desc())
            .limit(1)
        )
        if ind is None:
            return []

        score, confidence = compute_habitat_suitability(
            ind.sst_c, ind.sst_anomaly_c, ind.chl_a_mg_m3, front_distance_km=15.0
        )
        site_lat = float(site_row.lat)
        site_lon = float(site_row.lon)
        # Candidate offshore point ~20 km west-southwest of landing site.
        cand_lon, cand_lat, _ = _GEOD.fwd(site_lon, site_lat, 250.0, 20_000.0)
        fwd_az, _, dist_m = _GEOD.inv(site_lon, site_lat, cand_lon, cand_lat)
        bearing_deg = (fwd_az + 360.0) % 360.0

        zone = FishAggregationZone(
            site_id=site_id,
            provenance_id=provenance_id,
            centroid=WKTElement(f"POINT({cand_lon:.6f} {cand_lat:.6f})", srid=4326),
            distance_km=round(dist_m / 1000.0, 2),
            bearing_deg=round(bearing_deg, 1),
            confidence=confidence.value,
            index_score=score,
            valid_date=datetime.now(UTC).date(),
        )
        db.add(zone)
        await db.flush()
        return [zone]

    async def get_site_fish_zones(
        self, db: AsyncSession, site_id: UUID
    ) -> list[FishAggregationZoneOut]:
        """Return non-official heuristic fish aggregation hints for a site."""
        return await self._base.get_fish_zones(db, site_id)

    async def get_official_pfz(
        self, db: AsyncSession, site_id: UUID | None = None
    ) -> PfzResponseOut:
        """Return official INCOIS PFZ advisories with portal fallback note when unavailable."""
        return await self._base.get_pfz_advisories(db, site_id=site_id)

