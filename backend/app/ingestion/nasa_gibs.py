"""NASA GIBS WMTS/tile metadata adapter for SST, chlorophyll-a, and cloud imagery."""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any

from app.ingestion.base import BaseDataAdapter, EoGridRecord


class NasaGibsAdapter(BaseDataAdapter):
    """NASA GIBS EO layer metadata adapter (`is_official=False`)."""

    source_name = "NASA_GIBS"
    is_official = False
    endpoint_url = "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/1.0.0/WMTSCapabilities.xml"
    layer_ids = {
        "sst": "GHRSST_L4_MUR_Sea_Surface_Temperature",
        "chlorophyll": "MODIS_Aqua_L3_Chlorophyll_a",
        "cloud": "VIIRS_SNPP_CorrectedReflectance_TrueColor",
    }
    # TODO: verify exact TileMatrixSet IDs against NASA GIBS WMTSCapabilities.xml.
    tile_matrix_sets = {
        "sst": "1km",
        "chlorophyll": "1km",
        "cloud": "250m",
    }

    async def fetch(
        self, target_date: date | None = None, **kwargs: Any
    ) -> list[EoGridRecord]:
        del kwargs
        return await self.fetch_daily_tile_metadata(target_date or datetime.now(UTC).date())

    async def fetch_daily_tile_metadata(self, target_date: date) -> list[EoGridRecord]:
        date_str = target_date.isoformat()
        pass_ts = datetime.combine(target_date, time(8, 0), tzinfo=UTC)
        records: list[EoGridRecord] = []
        for param, layer_id in self.layer_ids.items():
            matrix_set = self.tile_matrix_sets.get(param, "1km")
            tile_url = (
                "https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/"
                f"{layer_id}/default/{date_str}/{matrix_set}/{{z}}/{{y}}/{{x}}.png"
            )
            records.append(
                EoGridRecord(
                    parameter=param,
                    satellite_name="NASA-EOSDIS",
                    sensor_name="MODIS/VIIRS",
                    product_id=f"GIBS-{layer_id}-{date_str}",
                    pass_timestamp=pass_ts,
                    spatial_resolution_m=1000.0 if param == "sst" else 500.0,
                    cloud_cover_pct=None,
                    source_url=tile_url,
                    source=self.source_name,
                    is_official=False,
                )
            )
        return records
