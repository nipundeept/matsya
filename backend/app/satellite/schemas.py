"""Pydantic v2 schemas for Earth Observation layers, PFZ, blooms, and cyclones."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

FISH_HINT_DISCLAIMER = (
    "Satellite-derived heuristic hint only, not an official PFZ or catch guarantee."
)


class _SchemaBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


class SpatialQueryIn(BaseModel):
    """Spatial query by center+radius_km or [min_lon, min_lat, max_lon, max_lat] bbox."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_km: float | None = Field(default=None, gt=0.0, le=1000.0)
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)

    @model_validator(mode="after")
    def _validate_spatial_params(self) -> SpatialQueryIn:
        has_point = self.lat is not None or self.lon is not None
        if has_point and (self.lat is None or self.lon is None):
            raise ValueError("Both lat and lon must be provided together.")
        if self.bbox is not None:
            min_lon, min_lat, max_lon, max_lat = self.bbox
            if not (-180.0 <= min_lon <= max_lon <= 180.0):
                raise ValueError("Invalid bbox longitude bounds.")
            if not (-90.0 <= min_lat <= max_lat <= 90.0):
                raise ValueError("Invalid bbox latitude bounds.")
        return self


class SatelliteProvenanceOut(_SchemaBase):
    satellite_name: str
    sensor_name: str
    product_id: str
    parameter: str
    pass_timestamp: datetime
    spatial_resolution_m: float | None = None
    processing_timestamp: datetime
    cloud_cover_pct: float | None = None
    source_url: str | None = None


class LayerMetadataOut(_SchemaBase):
    parameter: Literal["sst", "chlorophyll", "cloud"]
    tile_url_template: str
    geojson_available: bool
    provenance: SatelliteProvenanceOut


class OceanIndicatorOut(_SchemaBase):
    site_id: UUID
    sst_c: float | None = None
    sst_anomaly_c: float | None = None
    chl_a_mg_m3: float | None = None
    chl_anomaly: float | None = None
    cloud_obscured: bool
    observed_at: datetime
    provenance: SatelliteProvenanceOut


class GeoJsonFeatureOut(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any] = Field(default_factory=dict)


class GeoJsonFeatureCollectionOut(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GeoJsonFeatureOut] = Field(default_factory=list)
    properties: dict[str, Any] = Field(default_factory=dict)


class FishAggregationZoneOut(_SchemaBase):
    centroid_lat: float = Field(ge=-90.0, le=90.0)
    centroid_lon: float = Field(ge=-180.0, le=180.0)
    distance_km: float
    bearing_deg: float
    confidence: Literal["LOW", "MEDIUM", "HIGH"]
    index_score: float
    is_official: Literal[False] = False
    disclaimer: str = FISH_HINT_DISCLAIMER


class PfzAdvisoryItemOut(_SchemaBase):
    id: UUID
    site_id: UUID | None = None
    source: str
    is_official: bool
    bulletin_date: date
    advisory_text: str
    geojson: dict[str, Any] | None = None
    portal_url: str | None = None


class PfzResponseOut(_SchemaBase):
    available: bool
    advisories: list[PfzAdvisoryItemOut] = Field(default_factory=list)
    official_portal_note: str
    source: str


class BloomAlertOut(_SchemaBase):
    severity: str
    cloud_obscured: bool
    copy_label: Literal["possible bloom detected by satellite", "no clear pass"]
    source: str
    pass_timestamp: datetime
    cloud_cover_caveat: str
    never_alters_risk_status: Literal[True] = True


class CycloneOut(_SchemaBase):
    imd_id: str
    name: str
    category: str
    status: str
    advisory_text: str
    is_official: bool
    track_geojson: GeoJsonFeatureCollectionOut
    cloud_overlay_url: str | None = None
    issued_at: datetime


class HazardDetectionOut(_SchemaBase):
    id: UUID
    hazard_type: Literal["OIL_SPILL", "VESSEL_ANOMALY", "DEBRIS", "OTHER"]
    confidence_score: float = Field(ge=0.0, le=1.0)
    sensor_source: str
    geojson: dict[str, Any]
    observed_at: datetime
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)


SafetyClearance = Literal["SAFE_TO_FISH", "CAUTION_REQUIRED", "RESTRICTED_NO_GO"]


class FishZoneOut(_SchemaBase):
    id: UUID
    name: str
    zone_type: Literal["PFZ", "FAD", "REEF"]
    site_id: UUID
    nearest_harbour: str
    harbour_risk: Literal["GO", "CAUTION", "NO_GO", "NO_DATA"]
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    radius_km: float = Field(gt=0.0)
    target_species: list[str] = Field(default_factory=list)
    confidence: Literal["LOW", "MEDIUM", "HIGH"]
    confidence_label: Literal["High", "Medium", "Low"]
    confidence_score: float = Field(ge=0.0, le=1.0)
    sea_surface_temp_c: float | None = None
    chlorophyll_mg_m3: float | None = None
    depth_meters: float | None = None
    advisory_note: str | None = None
    valid_date: date
    valid_until: datetime | None = None
    distance_km: float
    bearing_deg: float
    safety_clearance: SafetyClearance
    safety_warning: str | None = None
    in_restricted_zone: bool = False
    is_official: Literal[False] = False
    disclaimer: str = FISH_HINT_DISCLAIMER


class FishZoneRouteOut(_SchemaBase):
    zone: FishZoneOut
    origin_lat: float = Field(ge=-90.0, le=90.0)
    origin_lon: float = Field(ge=-180.0, le=180.0)
    distance_km: float
    bearing_deg: float
    estimated_travel_minutes: float
    travel_speed_knots: float = 8.0
    safety_clearance: SafetyClearance
    safety_warning: str | None = None
    hazard_exposure: list[str] = Field(default_factory=list)
    waypoints: list[list[float]] = Field(default_factory=list)
    disclaimer: str = FISH_HINT_DISCLAIMER
