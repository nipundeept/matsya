"""Pydantic v2 request and response schemas for the advisory module."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

OFFICIAL_WARNING_DISCLAIMER = (
    "Advisory summary only; always follow official INCOIS and IMD warnings."
)
RATING_DISCLAIMER = (
    "Sea conditions today, not a safety guarantee. Always follow official warnings."
)


class _SchemaBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


class LandingSiteOut(_SchemaBase):
    id: UUID
    code: str
    name: str
    name_en: str | None = None
    name_kn: str | None = None
    name_hi: str | None = None
    district: str
    state: str = "Karnataka"
    harbor_type: str | None = None
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    exposure_factor: float
    hazard_radius_m: float | None = None
    is_active: bool = True


class StatusSlotOut(_SchemaBase):
    slot_start: datetime
    slot_end: datetime
    risk_level: Literal["GO", "CAUTION", "NO_GO", "NO_DATA"]
    reasons_localized: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    source: str
    is_official: bool
    last_updated: datetime
    disclaimer: str = OFFICIAL_WARNING_DISCLAIMER


class SiteStatusResponse(_SchemaBase):
    site: LandingSiteOut
    current_status: StatusSlotOut
    slots_3day: list[StatusSlotOut] = Field(default_factory=list)
    last_updated: datetime
    disclaimer: str = OFFICIAL_WARNING_DISCLAIMER


class CompactSiteSummaryOut(_SchemaBase):
    """Minimal low-bandwidth payload for 2G/edge coastal connectivity."""

    site_code: str
    site_name: str
    risk_level: Literal["GO", "CAUTION", "NO_GO", "NO_DATA"]
    short_reason: str
    rating: Literal["Calm", "Moderate", "Rough"] | None = None
    source: str
    is_official: bool
    last_updated: datetime
    disclaimer: str = OFFICIAL_WARNING_DISCLAIMER


class ForecastSlotOut(_SchemaBase):
    slot_start: datetime
    slot_end: datetime
    wave_height_m: float | None = None
    wave_period_s: float | None = None
    swell_height_m: float | None = None
    wind_speed_ms: float | None = None
    wind_direction_deg: float | None = None
    current_speed_ms: float | None = None
    tide_height_m: float | None = None
    cyclone_warning_flag: bool = False
    incois_warning_flag: bool = False
    source: str
    is_official: bool
    fetched_at: datetime


class SiteRatingOut(_SchemaBase):
    site_id: UUID
    slot_start: datetime
    rating: Literal["Calm", "Moderate", "Rough"]
    score: float | None = None
    disclaimer: str = RATING_DISCLAIMER
    computed_at: datetime


class DataSourceHealthOut(_SchemaBase):
    source_name: str
    status: Literal["HEALTHY", "STALE", "ANOMALOUS", "ERROR"]
    freshness_age_s: int | None = None
    anomaly_flag: bool
    checked_at: datetime
    details_jsonb: dict[str, Any] = Field(default_factory=dict)
