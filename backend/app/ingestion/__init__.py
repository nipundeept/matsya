"""Public exports for external marine, meteorological, EO, and OSM data adapters."""

from app.ingestion.base import (
    BaseDataAdapter,
    EoGridRecord,
    NormalizedForecastRecord,
    OfficialWarningRecord,
)
from app.ingestion.copernicus_marine import CopernicusMarineAdapter
from app.ingestion.fallback_marine import FallbackMarineAdapter
from app.ingestion.imd_cyclone import ImdCycloneAdapter, ImdCycloneBulletin
from app.ingestion.incois_bloom import IncoisBloomAdapter, IncoisBloomBulletin
from app.ingestion.incois_ocean import IncoisOceanAdapter
from app.ingestion.incois_pfz import IncoisPfzAdapter, PfzBulletinItem, PfzIngestionResult
from app.ingestion.isro_mosdac import IsroMosdacAdapter
from app.ingestion.nasa_gibs import NasaGibsAdapter
from app.ingestion.osm_places import OsmPlacesAdapter, SafeLocationCandidate

__all__ = [
    "BaseDataAdapter",
    "NormalizedForecastRecord",
    "OfficialWarningRecord",
    "EoGridRecord",
    "IncoisOceanAdapter",
    "FallbackMarineAdapter",
    "ImdCycloneAdapter",
    "ImdCycloneBulletin",
    "OsmPlacesAdapter",
    "SafeLocationCandidate",
    "IncoisPfzAdapter",
    "PfzBulletinItem",
    "PfzIngestionResult",
    "IncoisBloomAdapter",
    "IncoisBloomBulletin",
    "CopernicusMarineAdapter",
    "IsroMosdacAdapter",
    "NasaGibsAdapter",
]
