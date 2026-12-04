# FILE:                  backend/app/satellite/fronts.py
# PURPOSE:               Detects ocean thermal fronts from 2D satellite SST grids using gradient edge detection and persists them as GeoJSON/PostGIS MultiLineStrings.
# FEATURES:              Ocean front detection (F9)
# TECH:                  `numpy`, `scikit-image` (`filters.sobel`, `measure.find_contours` / Cayula-Cornillon histogram edge step), `shapely` (`LineString`, `MultiLineString`).
# CONTENTS TO IMPLEMENT:
#   - `detect_sst_fronts_from_grid(sst_grid: np.ndarray, lats: np.ndarray, lons: np.ndarray, grad_threshold: float) -> list[FrontLineResult]`
#     (applies cloud/land mask, computes Sobel/Cayula-Cornillon SST gradient magnitude, vectorizes contiguous front lines into `SRID 4326` LineStrings)
#   - `class OceanFrontService`:
#     * `async def run_front_detection(db, sst_dataset, provenance_id: UUID) -> int`
#     * `async def get_latest_fronts_geojson(db) -> GeoJsonFeatureCollectionOut` (labels every feature strictly `"front detected"`, NEVER `"fish are here"`)
# INPUTS:                2D SST array + lat/lon coordinate vectors (`xarray.DataArray`) and `provenance_id`.
# OUTPUTS:               `ocean_fronts` PostGIS records and RFC 7946 GeoJSON FeatureCollection.
# CONNECTS TO:           app/satellite/models.py, app/satellite/fish_index.py, app/jobs/satellite_jobs.py, app/satellite/router.py.
# DATA NOTES:            Copy rule: output labels MUST say `"front detected"` and NEVER `"fish are here"`.
# GOTCHAS:               Mask out `NaN` cloud/land boundaries BEFORE running Sobel so artificial sharp edges at the coastline or cloud borders do not produce false ocean fronts.
# TODO:                  1) Implement NaN-safe coastal/cloud masking before gradient computation 2) Vectorize contours to `(lon, lat)` LineStrings 3) Persist to `ocean_fronts`.

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import numpy as np
from geoalchemy2 import WKTElement
from shapely.geometry import LineString, MultiLineString
from sqlalchemy.ext.asyncio import AsyncSession

from app.satellite.layers import normalize_lon
from app.satellite.models import OceanFront
from app.satellite.schemas import GeoJsonFeatureCollectionOut
from app.satellite.service import SatelliteService


@dataclass(slots=True)
class FrontLineResult:
    """Detected SST thermal front polyline in SRID 4326 coordinates."""

    coordinates: list[tuple[float, float]]
    strength: float
    method: str = "sobel"


def _erode_valid_mask(valid_mask: np.ndarray) -> np.ndarray:
    """Shrink valid ocean mask by 1 pixel so Sobel never fires on NaN/land borders."""
    if valid_mask.shape[0] < 3 or valid_mask.shape[1] < 3:
        return valid_mask
    eroded = valid_mask.copy()
    eroded[0, :] = False
    eroded[-1, :] = False
    eroded[:, 0] = False
    eroded[:, -1] = False
    eroded[1:-1, 1:-1] = (
        valid_mask[1:-1, 1:-1]
        & valid_mask[:-2, 1:-1]
        & valid_mask[2:, 1:-1]
        & valid_mask[1:-1, :-2]
        & valid_mask[1:-1, 2:]
    )
    return eroded


def detect_sst_fronts_from_grid(
    sst_grid: np.ndarray,
    lats: np.ndarray,
    lons: np.ndarray,
    grad_threshold: float = 0.2,
) -> list[FrontLineResult]:
    """Detect thermal ocean fronts from a 2D SST array while masking cloud/land NaNs."""
    grid = np.asarray(sst_grid, dtype=float)
    lat_vec = np.asarray(lats, dtype=float)
    lon_vec = np.asarray([normalize_lon(float(x)) for x in lons], dtype=float)

    if grid.ndim != 2 or grid.shape[0] < 3 or grid.shape[1] < 3:
        return []

    valid_mask = np.isfinite(grid)
    if not np.any(valid_mask):
        return []

    # Fill NaNs with local valid mean strictly after recording the valid mask,
    # then zero gradients on eroded mask boundaries to avoid false coastal/cloud fronts.
    filled = np.where(valid_mask, grid, float(np.nanmean(grid)))
    try:
        from skimage.filters import sobel
        from skimage.measure import find_contours

        grad = sobel(filled)
    except ImportError:
        gy, gx = np.gradient(filled)
        grad = np.hypot(gx, gy)
        find_contours = None  # type: ignore[assignment]

    safe_mask = _erode_valid_mask(valid_mask)
    grad = np.where(safe_mask, grad, 0.0)

    if float(np.max(grad)) < grad_threshold or find_contours is None:
        return []

    contours = find_contours(grad, level=grad_threshold)
    results: list[FrontLineResult] = []
    for contour in contours:
        if len(contour) < 2:
            continue
        coords: list[tuple[float, float]] = []
        strengths: list[float] = []
        for row_f, col_f in contour:
            r_idx = int(np.clip(round(float(row_f)), 0, len(lat_vec) - 1))
            c_idx = int(np.clip(round(float(col_f)), 0, len(lon_vec) - 1))
            coords.append((float(lon_vec[c_idx]), float(lat_vec[r_idx])))
            strengths.append(float(grad[r_idx, c_idx]))
        if len(coords) >= 2:
            results.append(
                FrontLineResult(
                    coordinates=coords,
                    strength=float(np.mean(strengths)),
                    method="sobel",
                )
            )
    return results


class OceanFrontService:
    """Runs SST front detection and serves GeoJSON strictly labeled 'front detected'."""

    def __init__(self) -> None:
        self._base = SatelliteService()

    async def run_front_detection(
        self,
        db: AsyncSession,
        sst_dataset: Any,
        provenance_id: UUID,
        grad_threshold: float = 0.2,
    ) -> int:
        """Detect SST fronts from an xarray Dataset and persist OceanFront rows."""
        if sst_dataset is None:
            return 0
        da = sst_dataset["sst"] if hasattr(sst_dataset, "data_vars") and "sst" in sst_dataset.data_vars else sst_dataset
        lat_name = "lat" if "lat" in da.coords else "latitude"
        lon_name = "lon" if "lon" in da.coords else "longitude"
        arr = np.asarray(da.values, dtype=float)
        if arr.ndim > 2:
            arr = arr[0]

        fronts = detect_sst_fronts_from_grid(
            arr,
            np.asarray(da.coords[lat_name].values, dtype=float),
            np.asarray(da.coords[lon_name].values, dtype=float),
            grad_threshold=grad_threshold,
        )
        if not fronts:
            return 0

        lines = [LineString(f.coordinates) for f in fronts if len(f.coordinates) >= 2]
        if not lines:
            return 0

        multi = MultiLineString(lines)
        avg_strength = float(np.mean([f.strength for f in fronts]))
        db.add(
            OceanFront(
                provenance_id=provenance_id,
                detected_at=datetime.now(UTC),
                method="sobel",
                strength=avg_strength,
                geom=WKTElement(multi.wkt, srid=4326),
            )
        )
        await db.flush()
        return 1

    async def get_latest_fronts_geojson(
        self, db: AsyncSession
    ) -> GeoJsonFeatureCollectionOut:
        """Return latest detected fronts labeled strictly 'front detected'."""
        return await self._base.get_fronts(db)

