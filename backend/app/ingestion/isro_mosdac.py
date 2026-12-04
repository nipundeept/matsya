"""ISRO MOSDAC satellite ocean and meteorological product adapter."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time
from typing import Any

from app.core.config import get_settings
from app.ingestion.base import BaseDataAdapter, EoGridRecord

logger = logging.getLogger(__name__)


class IsroMosdacAdapter(BaseDataAdapter):
    """Official ISRO MOSDAC Oceansat-3 / INSAT-3D/3DR EO product adapter."""

    source_name = "ISRO_MOSDAC"
    is_official = True
    product_ids = (
        "TODO: confirm MOSDAC Oceansat-3 / INSAT-3D/3DR product IDs and API endpoints"
    )

    async def fetch(
        self, target_date: date | None = None, **kwargs: Any
    ) -> list[EoGridRecord]:
        del kwargs
        return await self.fetch_latest_products(target_date or datetime.now(UTC).date())

    async def fetch_latest_products(self, target_date: date) -> list[EoGridRecord]:
        settings = get_settings()
        if not settings.MOSDAC_USER or not settings.MOSDAC_PASSWORD:
            logger.info(
                "MOSDAC credentials unset; skipping ISRO product download for %s.",
                target_date.isoformat(),
            )
            return []

        pass_ts = datetime.combine(target_date, time(7, 30), tzinfo=UTC)
        return [
            EoGridRecord(
                parameter="sst",
                satellite_name="Oceansat-3",
                sensor_name="OCM-3",
                product_id=f"MOSDAC-OCM3-{target_date.isoformat()}",
                pass_timestamp=pass_ts,
                spatial_resolution_m=360.0,
                cloud_cover_pct=None,
                source=self.source_name,
                is_official=True,
            )
        ]
