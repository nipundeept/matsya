# FILE:                  backend/app/satellite/provenance.py
# PURPOSE:               Records full satellite/sensor lineage for every ingested EO artifact and serves the `"satellite data used today"` transparency endpoint.
# FEATURES:              Satellite data provenance (F14)
# TECH:                  SQLAlchemy async queries over `satellite_provenance`.
# CONTENTS TO IMPLEMENT:
#   - `class ProvenanceService`:
#     * `async def record_provenance(db, satellite_name, sensor_name, product_id, parameter, pass_timestamp, spatial_resolution_m, cloud_cover_pct, source_url) -> SatelliteProvenance`
#     * `async def get_today_provenance(db, now_ist: datetime) -> list[SatelliteProvenanceOut]` (returns all EO artifacts used on current `Asia/Kolkata` calendar date)
# INPUTS:                Metadata emitted by `nasa_gibs.py`, `copernicus_marine.py`, `isro_mosdac.py`, `incois_pfz.py`, `incois_bloom.py`.
# OUTPUTS:               `SatelliteProvenance` DB records and `"satellite data used today"` DTO list.
# CONNECTS TO:           app/satellite/models.py, app/satellite/layers.py, app/satellite/fronts.py, app/satellite/bloom.py, app/satellite/router.py.
# DATA NOTES:            Filter "today" using `Asia/Kolkata` midnight-to-midnight boundaries converted to UTC `TIMESTAMPTZ`.
# GOTCHAS:               Every EO output shown to fishermen (F8-F11, F13, F15) must reference a valid `provenance_id` so claims remain auditable.
# TODO:                  1) Implement `record_provenance` helper 2) Implement `get_today_provenance` anchored in `Asia/Kolkata`.

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.satellite.models import SatelliteProvenance
from app.satellite.schemas import SatelliteProvenanceOut

IST_ZONE = ZoneInfo("Asia/Kolkata")


class ProvenanceService:
    """Records and queries satellite/sensor lineage for EO products."""

    async def record_provenance(
        self,
        db: AsyncSession,
        *,
        satellite_name: str,
        sensor_name: str,
        product_id: str,
        parameter: str,
        pass_timestamp: datetime,
        spatial_resolution_m: float | None = None,
        cloud_cover_pct: float | None = None,
        source_url: str | None = None,
    ) -> SatelliteProvenance:
        """Insert or update a SatelliteProvenance record keyed by product_id."""
        existing = await db.scalar(
            select(SatelliteProvenance).where(SatelliteProvenance.product_id == product_id)
        )
        if existing is not None:
            existing.satellite_name = satellite_name
            existing.sensor_name = sensor_name
            existing.parameter = parameter
            existing.pass_timestamp = pass_timestamp
            existing.spatial_resolution_m = spatial_resolution_m
            existing.cloud_cover_pct = cloud_cover_pct
            existing.source_url = source_url
            await db.flush()
            return existing

        record = SatelliteProvenance(
            satellite_name=satellite_name,
            sensor_name=sensor_name,
            product_id=product_id,
            parameter=parameter,
            pass_timestamp=pass_timestamp,
            spatial_resolution_m=spatial_resolution_m,
            cloud_cover_pct=cloud_cover_pct,
            source_url=source_url,
        )
        db.add(record)
        await db.flush()
        return record

    async def get_today_provenance(
        self,
        db: AsyncSession,
        now_ist: datetime | None = None,
    ) -> list[SatelliteProvenanceOut]:
        """Return all EO provenance records for the current Asia/Kolkata calendar date."""
        ref_ist = (now_ist or datetime.now(IST_ZONE)).astimezone(IST_ZONE)
        start_ist = datetime.combine(ref_ist.date(), time.min, tzinfo=IST_ZONE)
        end_ist = start_ist + timedelta(days=1)

        start_utc = start_ist.astimezone(UTC)
        end_utc = end_ist.astimezone(UTC)

        rows = list(
            await db.scalars(
                select(SatelliteProvenance)
                .where(
                    SatelliteProvenance.pass_timestamp >= start_utc,
                    SatelliteProvenance.pass_timestamp < end_utc,
                )
                .order_by(SatelliteProvenance.pass_timestamp.desc())
            )
        )
        return [SatelliteProvenanceOut.model_validate(row) for row in rows]

