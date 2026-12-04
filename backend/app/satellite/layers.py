# FILE:                  backend/app/satellite/layers.py
# PURPOSE:               Processes and serves SST and chlorophyll-a satellite raster tiles / GeoJSON grids and computes per-site seasonal baseline anomalies.
# FEATURES:              Satellite ocean layers (F8)
# TECH:                  `xarray`, `netCDF4`, `rasterio`, `numpy`, `pyproj`, `shapely`.
# CONTENTS TO IMPLEMENT:
#   - `class SatelliteLayersService`:
#     * `async def ingest_ocean_grids(db, sst_dataset, chl_dataset, provenance_id: UUID) -> int`
#       (samples SST & Chl-a near Karnataka `landing_sites`, computes anomaly vs seasonal baseline, handles cloud-masked NaNs, inserts `ocean_indicators`)
#     * `async def get_layer_metadata(db) -> list[LayerMetadataOut]` (SST, Chl-a, NASA GIBS cloud imagery)
#     * `async def get_site_indicators(db, site_id: UUID) -> OceanIndicatorOut`
#     * `async def get_layer_geojson_or_tile(db, parameter: str, bbox: tuple[float, float, float, float] | None) -> GeoJsonFeatureCollectionOut`
# INPUTS:                Normalized grids from `copernicus_marine.py`, `nasa_gibs.py`, `isro_mosdac.py`, and Karnataka `landing_sites` coordinates.
# OUTPUTS:               Persisted `ocean_indicators` rows and raster tile/GeoJSON layer payloads.
# CONNECTS TO:           app/satellite/models.py, app/satellite/provenance.py, app/ingestion/copernicus_marine.py, app/ingestion/nasa_gibs.py, app/satellite/router.py.
# DATA NOTES:            Coastal pixels can be masked by land-sea flags or clouds; query nearest valid offshore pixel within configured search radius while preserving `cloud_obscured=True` when obscured.
# GOTCHAS:               NetCDF lon conventions vary (`0..360` vs `-180..180`); normalize longitudes to `-180..180` (`SRID 4326`) before spatial matching.
# TODO:                  1) Implement seasonal baseline anomaly calculation 2) Implement cloud-mask aware site extraction 3) Implement layer metadata & GeoJSON/tile endpoint backing.

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.core.exceptions import NotFoundError
from app.satellite.models import OceanIndicator, SatelliteProvenance
from app.satellite.schemas import (
    GeoJsonFeatureCollectionOut,
    LayerMetadataOut,
    OceanIndicatorOut,
    SatelliteProvenanceOut,
)
from app.satellite.service import SatelliteService

# Seasonal baseline constants for coastal Karnataka (approx. climatological averages).
_SEASONAL_SST_BASELINE_C = 28.5
_SEASONAL_CHL_BASELINE_MG_M3 = 0.8


def normalize_lon(lon: float) -> float:
    """Normalize longitude from [0, 360] to [-180, 180] for SRID 4326."""
    return ((lon + 180.0) % 360.0) - 180.0


def _sample_nearest_valid(
    dataset: Any,
    var_names: tuple[str, ...],
    lat: float,
    lon: float,
    max_radius_deg: float = 0.25,
) -> tuple[float | None, bool]:
    """Sample nearest non-NaN value from an xarray Dataset/DataArray within search radius."""
    if dataset is None:
        return None, False

    da = None
    for name in var_names:
        if hasattr(dataset, "data_vars") and name in dataset.data_vars:
            da = dataset[name]
            break
    if da is None and hasattr(dataset, "values"):
        da = dataset
    if da is None:
        return None, False

    lat_name = "lat" if "lat" in da.coords else ("latitude" if "latitude" in da.coords else None)
    lon_name = "lon" if "lon" in da.coords else ("longitude" if "longitude" in da.coords else None)
    if lat_name is None or lon_name is None:
        return None, False

    lats = np.asarray(da.coords[lat_name].values, dtype=float)
    lons = np.asarray([normalize_lon(float(x)) for x in da.coords[lon_name].values], dtype=float)
    arr = np.asarray(da.values, dtype=float)
    if arr.ndim > 2:
        arr = arr[0]

    lat_idx = int(np.argmin(np.abs(lats - lat)))
    lon_idx = int(np.argmin(np.abs(lons - lon)))
    direct = float(arr[lat_idx, lon_idx])
    if not math.isnan(direct):
        return direct, False

    # Search nearby offshore pixels within max_radius_deg if coastal/cloud pixel is NaN.
    lat_mask = np.abs(lats - lat) <= max_radius_deg
    lon_mask = np.abs(lons - lon) <= max_radius_deg
    sub_lats = np.where(lat_mask)[0]
    sub_lons = np.where(lon_mask)[0]
    best_val: float | None = None
    best_dist = float("inf")
    for i in sub_lats:
        for j in sub_lons:
            val = float(arr[i, j])
            if math.isnan(val):
                continue
            d = math.hypot(float(lats[i]) - lat, float(lons[j]) - lon)
            if d < best_dist:
                best_dist = d
                best_val = val

    if best_val is not None:
        return best_val, True
    return None, True


class SatelliteLayersService:
    """Processes and serves SST/Chl-a satellite grids and per-site indicators."""

    def __init__(self) -> None:
        self._base = SatelliteService()

    async def ingest_ocean_grids(
        self,
        db: AsyncSession,
        sst_dataset: Any,
        chl_dataset: Any,
        provenance_id: UUID,
    ) -> int:
        """Sample SST and Chl-a near active landing sites and persist OceanIndicator rows."""
        sites = (
            await db.execute(
                select(
                    LandingSite.id,
                    func.ST_Y(LandingSite.location).label("lat"),
                    func.ST_X(LandingSite.location).label("lon"),
                ).where(LandingSite.is_active.is_(True))
            )
        ).all()

        now = datetime.now(UTC)
        inserted = 0
        for site_id, lat, lon in sites:
            sst_val, sst_obscured = _sample_nearest_valid(
                sst_dataset, ("sst", "analysed_sst", "thetao"), float(lat), float(lon)
            )
            chl_val, chl_obscured = _sample_nearest_valid(
                chl_dataset, ("chl", "chl_a", "CHL"), float(lat), float(lon)
            )
            sst_anom = (sst_val - _SEASONAL_SST_BASELINE_C) if sst_val is not None else None
            chl_anom = (chl_val - _SEASONAL_CHL_BASELINE_MG_M3) if chl_val is not None else None

            db.add(
                OceanIndicator(
                    site_id=site_id,
                    provenance_id=provenance_id,
                    sst_c=sst_val,
                    sst_anomaly_c=sst_anom,
                    chl_a_mg_m3=chl_val,
                    chl_anomaly=chl_anom,
                    observed_at=now,
                    cloud_obscured=sst_obscured or chl_obscured,
                )
            )
            inserted += 1

        await db.flush()
        return inserted

    async def get_layer_metadata(self, db: AsyncSession) -> list[LayerMetadataOut]:
        """Return latest layer metadata for SST, chlorophyll, and cloud imagery."""
        return await self._base.list_layers(db)

    async def get_site_indicators(
        self, db: AsyncSession, site_id: UUID
    ) -> OceanIndicatorOut:
        """Return latest SST and chlorophyll-a indicators for a landing site."""
        row = (
            await db.execute(
                select(OceanIndicator, SatelliteProvenance)
                .join(
                    SatelliteProvenance,
                    OceanIndicator.provenance_id == SatelliteProvenance.id,
                )
                .where(OceanIndicator.site_id == site_id)
                .order_by(OceanIndicator.observed_at.desc())
                .limit(1)
            )
        ).first()
        if row is None:
            raise NotFoundError("No ocean indicator found for site.", code="INDICATOR_NOT_FOUND")
        ind, prov = row
        return OceanIndicatorOut(
            site_id=ind.site_id,
            sst_c=ind.sst_c,
            sst_anomaly_c=ind.sst_anomaly_c,
            chl_a_mg_m3=ind.chl_a_mg_m3,
            chl_anomaly=ind.chl_anomaly,
            cloud_obscured=ind.cloud_obscured,
            observed_at=ind.observed_at,
            provenance=SatelliteProvenanceOut.model_validate(prov),
        )

    async def get_layer_geojson_or_tile(
        self,
        db: AsyncSession,
        parameter: str,
        bbox: tuple[float, float, float, float] | None = None,
    ) -> GeoJsonFeatureCollectionOut:
        """Return GeoJSON features for an EO parameter optionally filtered by bbox."""
        bbox_list = list(bbox) if bbox is not None else None
        return await self._base.get_layer_geojson(db, parameter, bbox=bbox_list)

