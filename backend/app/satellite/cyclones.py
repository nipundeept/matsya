# FILE:                  backend/app/satellite/cyclones.py
# PURPOSE:               Stores and serves official IMD cyclone warning bulletins, storm track GeoJSON, and satellite cloud-imagery overlays.
# FEATURES:              Cyclone & storm tracking (F13), Urgent alerts trigger input (F4)
# TECH:                  PostGIS `POINT`/`POLYGON` (`SRID 4326`), GeoJSON serializer, `imd_cyclone.py`, `nasa_gibs.py` cloud layer.
# CONTENTS TO IMPLEMENT:
#   - `class CycloneService`:
#     * `async def ingest_imd_bulletins(db, bulletins: Sequence[ImdCycloneBulletin]) -> list[OfficialWarning]`
#       (upserts `cyclones` and `cyclone_track_points`; emits `OfficialWarning` events for F4 urgent alerts and F1 `NO_GO` overrides)
#     * `async def get_active_cyclones(db) -> list[CycloneOut]` (includes storm track GeoJSON + NASA GIBS/MOSDAC cloud imagery overlay metadata)
#     * `async def point_in_cyclone_warning_zone(db, lat: float, lon: float) -> list[CycloneOut]` (used by F19 safe-route hazard check)
# INPUTS:                Official IMD bulletins from `ingestion/imd_cyclone.py` and cloud tile URLs from `nasa_gibs.py` / `isro_mosdac.py`.
# OUTPUTS:               `cyclones` & `cyclone_track_points` DB rows, GeoJSON map payloads, and official warning events.
# CONNECTS TO:           app/satellite/models.py, app/ingestion/imd_cyclone.py, app/advisory/rules.py, app/alerts/service.py, app/safety/routing.py, app/satellite/router.py.
# DATA NOTES:            Alert triggers MUST rely strictly on official IMD warnings (`is_official=True`), never on raw cloud imagery alone.
# GOTCHAS:               Handle forecast cone polygon validity and `SRID 4326` lon/lat ordering carefully; expire archived cyclones cleanly when IMD marks dissipation.
# TODO:                  1) Implement IMD bulletin upsert and track point ordering 2) Implement active cyclone GeoJSON + cloud overlay serializer 3) Implement spatial hazard check for F19.

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from geoalchemy2 import WKTElement
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.satellite.models import Cyclone, CycloneTrackPoint
from app.satellite.schemas import CycloneOut, GeoJsonFeatureCollectionOut
from app.satellite.service import SatelliteService


class OfficialWarning(BaseModel):
    """Official IMD cyclone warning event for urgent alerts and NO_GO overrides."""

    imd_id: str
    name: str
    category: str
    status: str
    advisory_text: str
    is_official: bool = True
    issued_at: datetime


class CycloneService:
    """Ingests and serves official IMD cyclone bulletins, tracks, and warning-zone checks."""

    def __init__(self) -> None:
        self._base = SatelliteService()

    async def ingest_imd_bulletins(
        self,
        db: AsyncSession,
        bulletins: Sequence[Any],
    ) -> list[OfficialWarning]:
        """Upsert official IMD cyclones and track points; emit OfficialWarning events."""
        warnings: list[OfficialWarning] = []
        for bulletin in bulletins:
            if not getattr(bulletin, "is_official", False):
                continue

            imd_id = str(bulletin.imd_id)
            cyc = await db.scalar(select(Cyclone).where(Cyclone.imd_id == imd_id))
            if cyc is None:
                cyc = Cyclone(
                    imd_id=imd_id,
                    name=bulletin.name,
                    category=bulletin.category,
                    status=bulletin.status,
                    advisory_text=bulletin.advisory_text,
                    is_official=True,
                    issued_at=bulletin.issued_at,
                )
                db.add(cyc)
                await db.flush()
            else:
                cyc.name = bulletin.name
                cyc.category = bulletin.category
                cyc.status = bulletin.status
                cyc.advisory_text = bulletin.advisory_text
                cyc.issued_at = bulletin.issued_at

            for pt in getattr(bulletin, "track_points", ()):
                pos_wkt = WKTElement(f"POINT({pt.lon:.6f} {pt.lat:.6f})", srid=4326)
                cone_wkt = (
                    WKTElement(pt.cone_wkt, srid=4326)
                    if getattr(pt, "cone_wkt", None)
                    else None
                )
                db.add(
                    CycloneTrackPoint(
                        cyclone_id=cyc.id,
                        point_time=pt.point_time,
                        category=pt.category,
                        wind_kt=getattr(pt, "wind_kt", None),
                        position=pos_wkt,
                        cone_geom=cone_wkt,
                    )
                )

            if cyc.status.upper() != "DISSIPATED":
                warnings.append(
                    OfficialWarning(
                        imd_id=cyc.imd_id,
                        name=cyc.name,
                        category=cyc.category,
                        status=cyc.status,
                        advisory_text=cyc.advisory_text,
                        is_official=True,
                        issued_at=cyc.issued_at,
                    )
                )

        await db.flush()
        return warnings

    async def get_active_cyclones(self, db: AsyncSession) -> list[CycloneOut]:
        """Return active IMD cyclones with track GeoJSON and cloud overlay URL."""
        all_cyclones = await self._base.get_cyclones(db)
        return [c for c in all_cyclones if c.status.upper() != "DISSIPATED"]

    async def point_in_cyclone_warning_zone(
        self, db: AsyncSession, lat: float, lon: float
    ) -> list[CycloneOut]:
        """Check whether a point falls inside any active cyclone's forecast warning cone."""
        pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        rows = (
            await db.scalars(
                select(Cyclone)
                .join(CycloneTrackPoint, CycloneTrackPoint.cyclone_id == Cyclone.id)
                .where(
                    Cyclone.status != "DISSIPATED",
                    CycloneTrackPoint.cone_geom.is_not(None),
                    func.ST_Intersects(CycloneTrackPoint.cone_geom, pt),
                )
                .distinct()
            )
        ).all()
        return [
            CycloneOut(
                imd_id=c.imd_id,
                name=c.name,
                category=c.category,
                status=c.status,
                advisory_text=c.advisory_text,
                is_official=c.is_official,
                track_geojson=GeoJsonFeatureCollectionOut(features=[]),
                cloud_overlay_url="/api/v1/satellite/layers/cloud/geojson",
                issued_at=c.issued_at,
            )
            for c in rows
        ]

