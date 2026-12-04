# FILE:                  backend/app/satellite/__init__.py
# PURPOSE:               Public exports and Track 2 boundary marker for Space/EO and GIS ocean layers, fronts, fish zones, PFZ, blooms, cyclones, and provenance.
# FEATURES:              Satellite layers (F8), Ocean fronts (F9), Fish index (F10), PFZ (F11), Cyclones (F13), Provenance (F14), Bloom watch (F15)
# TECH:                  Python package exports.
# CONTENTS TO IMPLEMENT:
#   - Re-export `router`, `SatelliteLayersService`, `OceanFrontDetector`, `FishIndexService`, `BloomWatchService`, `CycloneService`, `ProvenanceService`
#   - `__all__` list
# INPUTS:                Submodules in `app/satellite/`.
# OUTPUTS:               Clean import surface for `app/main.py`, `app/jobs/satellite_jobs.py`, `app/alerts/service.py`, `app/whatsapp/`, and `app/voice_rag/`.
# CONNECTS TO:           app/satellite/*.py.
# DATA NOTES:            Asymmetric Satellite Rule: Track 2 indicators are informational or may only raise caution; bloom watch NEVER alters `GO`/`CAUTION`/`NO_GO`.
# GOTCHAS:               Keep heavy scientific imports (`xarray`, `rasterio`, `scikit-image`) inside module functions or submodules, not package `__init__.py`.
# TODO:                  1) Export `router` and Track 2 service classes cleanly.

from app.satellite.bloom import BloomWatchService
from app.satellite.cyclones import CycloneService
from app.satellite.fish_index import FishIndexService
from app.satellite.fronts import OceanFrontService
from app.satellite.layers import SatelliteLayersService
from app.satellite.provenance import ProvenanceService
from app.satellite.router import router
from app.satellite.service import SatelliteService

OceanFrontDetector = OceanFrontService

__all__ = [
    "router",
    "SatelliteService",
    "SatelliteLayersService",
    "OceanFrontService",
    "OceanFrontDetector",
    "FishIndexService",
    "BloomWatchService",
    "CycloneService",
    "ProvenanceService",
]

