"""Copernicus Marine Service SST and Chlorophyll-a EO adapter."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time
from typing import Any

from app.core.config import get_settings
from app.ingestion.base import BaseDataAdapter, EoGridRecord

logger = logging.getLogger(__name__)


class CopernicusMarineAdapter(BaseDataAdapter):
    """Non-official Copernicus Marine gridded SST and Chl-a EO adapter."""

    source_name = "COPERNICUS_MARINE"
    is_official = False
    dataset_ids = {
        "sst": "TODO: confirm Copernicus SST product/dataset ID",
        "chl_a": "TODO: confirm Copernicus Chl-a product/dataset ID",
    }
    karnataka_bbox = (73.5, 12.2, 75.2, 15.2)

    async def fetch(
        self, target_date: date | None = None, **kwargs: Any
    ) -> list[EoGridRecord]:
        del kwargs
        sst_rec, chl_rec = await self.fetch_ocean_grids(target_date or datetime.now(UTC).date())
        return [r for r in (sst_rec, chl_rec) if r is not None]

    async def fetch_ocean_grids(
        self, target_date: date
    ) -> tuple[EoGridRecord | None, EoGridRecord | None]:
        settings = get_settings()
        if not settings.COPERNICUS_MARINE_USER or not settings.COPERNICUS_MARINE_PASSWORD:
            logger.info(
                "Copernicus Marine credentials unset; skipping grid download for %s.",
                target_date.isoformat(),
            )
            return None, None

        pass_ts = datetime.combine(target_date, time(6, 0), tzinfo=UTC)
        sst_rec = EoGridRecord(
            parameter="sst",
            satellite_name="Copernicus-CMEMS",
            sensor_name="OLCI/SLSTR",
            product_id=f"CMEMS-SST-{target_date.isoformat()}",
            pass_timestamp=pass_ts,
            spatial_resolution_m=1000.0,
            cloud_cover_pct=None,
            source=self.source_name,
            is_official=False,
        )
        chl_rec = EoGridRecord(
            parameter="chlorophyll",
            satellite_name="Copernicus-CMEMS",
            sensor_name="OLCI",
            product_id=f"CMEMS-CHLA-{target_date.isoformat()}",
            pass_timestamp=pass_ts,
            spatial_resolution_m=300.0,
            cloud_cover_pct=None,
            source=self.source_name,
            is_official=False,
        )
        return sst_rec, chl_rec
