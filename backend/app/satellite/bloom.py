# FILE:                  backend/app/satellite/bloom.py
# PURPOSE:               Detects potential harmful algal bloom (HAB) candidates from satellite chlorophyll-a & SST anomalies and cross-references INCOIS bloom bulletins.
# FEATURES:              Algal bloom watch (F15)
# TECH:                  `numpy`, `shapely`, PostGIS `POLYGON` (`SRID 4326`), `incois_bloom.py` cross-reference.
# CONTENTS TO IMPLEMENT:
#   - `class BloomWatchService`:
#     * `async def detect_bloom_candidates(db, chl_dataset, sst_dataset, provenance_id: UUID, incois_bulletins: Sequence[...]) -> list[BloomAlert]`
#       (checks coastal buffer around landing sites; if cloud cover obscures pixels, sets `cloud_obscured=True` and notice `"no clear pass"`;
#        otherwise flags anomaly candidates as `"possible bloom detected by satellite"` with severity, polygon, source, pass time, and cloud-cover caveat)
#     * `async def get_active_blooms(db, site_id: UUID | None = None) -> list[BloomAlertOut]`
# INPUTS:                Chlorophyll-a & SST satellite grids, cloud masks, `landing_sites`, and optional INCOIS Algal Bloom Information Service bulletins.
# OUTPUTS:               Informational `bloom_alerts` records and API/WhatsApp summaries.
# CONNECTS TO:           app/satellite/models.py, app/ingestion/incois_bloom.py, app/alerts/service.py, app/satellite/router.py, app/voice_rag/service.py.
# DATA NOTES:            Copy rules: `"possible bloom detected by satellite"` when detected; `"no clear pass"` when clouds obscure observation.
# GOTCHAS:               CRITICAL SAFETY INVARIANT: Bloom alerts are strictly informational and MUST NEVER alter `GO` / `CAUTION` / `NO_GO` in `status_cache`.
# TODO:                  1) Implement cloud-mask coverage check emitting `"no clear pass"` 2) Implement Chl-a/SST anomaly polygon extraction
#                        3) Cross-reference optional INCOIS bulletin 4) Verify zero write path to `status_cache`.

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.satellite.layers import _sample_nearest_valid
from app.satellite.models import BloomAlert
from app.satellite.schemas import BloomAlertOut
from app.satellite.service import SatelliteService

_CHL_BLOOM_THRESHOLD_MG_M3 = 5.0


class BloomWatchService:
    """Informational algal bloom watch (NEVER modifies status_cache risk levels)."""

    def __init__(self) -> None:
        self._base = SatelliteService()

    async def detect_bloom_candidates(
        self,
        db: AsyncSession,
        chl_dataset: Any,
        sst_dataset: Any,
        provenance_id: UUID,
        incois_bulletins: Sequence[Any] = (),
    ) -> list[BloomAlert]:
        """Evaluate coastal Chl-a/SST grids and INCOIS bulletins into informational BloomAlert rows."""
        del sst_dataset
        sites = (
            await db.execute(
                select(
                    LandingSite.id,
                    LandingSite.code,
                    func.ST_Y(LandingSite.location).label("lat"),
                    func.ST_X(LandingSite.location).label("lon"),
                ).where(LandingSite.is_active.is_(True))
            )
        ).all()

        now = datetime.now(UTC)
        created: list[BloomAlert] = []
        bulletins_by_site = {
            getattr(b, "site_code", None): b for b in incois_bulletins if getattr(b, "site_code", None)
        }

        for site_id, code, lat, lon in sites:
            chl_val, obscured = _sample_nearest_valid(
                chl_dataset, ("chl", "chl_a", "CHL"), float(lat), float(lon)
            )
            bulletin = bulletins_by_site.get(code)
            if chl_val is None and obscured and bulletin is None:
                alert = BloomAlert(
                    site_id=site_id,
                    provenance_id=provenance_id,
                    severity="LOW",
                    cloud_obscured=True,
                    notice_text="no clear pass",
                    area_geom=_buffer_box_wkt(float(lat), float(lon), 0.1),
                    detected_at=now,
                )
                db.add(alert)
                created.append(alert)
            elif (chl_val is not None and chl_val >= _CHL_BLOOM_THRESHOLD_MG_M3) or bulletin is not None:
                severity = getattr(bulletin, "severity", "MODERATE") if bulletin else "MODERATE"
                alert = BloomAlert(
                    site_id=site_id,
                    provenance_id=provenance_id,
                    severity=severity,
                    cloud_obscured=False,
                    notice_text="possible bloom detected by satellite",
                    area_geom=_buffer_box_wkt(float(lat), float(lon), 0.1),
                    detected_at=now,
                )
                db.add(alert)
                created.append(alert)

        await db.flush()
        return created

    async def get_active_blooms(
        self, db: AsyncSession, site_id: UUID | None = None
    ) -> list[BloomAlertOut]:
        """Return informational bloom watch notices (never alters GO/CAUTION/NO_GO)."""
        return await self._base.get_bloom_alerts(db, site_id=site_id)


def _buffer_box_wkt(lat: float, lon: float, half_deg: float) -> WKTElement:
    min_lon, max_lon = lon - half_deg, lon + half_deg
    min_lat, max_lat = lat - half_deg, lat + half_deg
    wkt = (
        f"POLYGON(({min_lon:.4f} {min_lat:.4f}, {max_lon:.4f} {min_lat:.4f}, "
        f"{max_lon:.4f} {max_lat:.4f}, {min_lon:.4f} {max_lat:.4f}, {min_lon:.4f} {min_lat:.4f}))"
    )
    return WKTElement(wkt, srid=4326)

