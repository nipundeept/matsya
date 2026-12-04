"""Pydantic v2 request and response schemas for safety, SOS, trips, and routing."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

SOS_DISCLAIMER = (
    "Cellular/WhatsApp SOS is an emergency aid only, not an EPIRB or marine VHF substitute."
)
SAFE_ROUTE_DISCLAIMER = (
    "Distance and bearing guidance only, not marine navigation. Follow official warnings."
)
CELLULAR_WARNING = "Requires cellular or internet connectivity at sea."


class _InputBase(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _OutputBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


class HelplineOut(_OutputBase):
    id: UUID
    name: str
    category: Literal[
        "COAST_GUARD",
        "COASTAL_POLICE",
        "DISASTER_CONTROL",
        "FISHERIES_DEPT",
        "AMBULANCE",
    ]
    phone_number: str
    whatsapp_number: str | None = None
    is_official: bool = True


class HelplineAdminIn(_InputBase):
    name_en: str = Field(min_length=1, max_length=150)
    name_kn: str | None = Field(default=None, max_length=150)
    name_hi: str | None = Field(default=None, max_length=150)
    category: Literal[
        "COAST_GUARD",
        "COASTAL_POLICE",
        "DISASTER_CONTROL",
        "FISHERIES_DEPT",
        "AMBULANCE",
    ]
    phone_number: str = Field(min_length=3, max_length=32)
    whatsapp_number: str | None = Field(default=None, max_length=32)
    display_order: int = 0
    is_official: bool = True
    is_active: bool = True


class SosTriggerIn(_InputBase):
    """`lat`/`lon` are omitted when the phone has no GPS fix. Never send a placeholder."""

    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    trip_id: UUID | None = None
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _both_or_neither(self) -> SosTriggerIn:
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Provide both lat and lon, or neither.")
        return self


class SosEventOut(_OutputBase):
    id: UUID
    status: Literal["ACTIVE", "CANCELLED", "RESOLVED"]
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    notified_contacts_count: int
    cancel_notified_contacts_count: int | None = None
    triggered_at: datetime
    cancelled_at: datetime | None = None
    cellular_warning: str = CELLULAR_WARNING
    disclaimer: str = SOS_DISCLAIMER


class SafeRouteIn(_InputBase):
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    prefer_type: Literal["HARBOUR", "LANDING_SITE", "RELIEF_SHELTER"] | None = None


class SafeLocationOut(_OutputBase):
    id: UUID
    name: str
    location_type: Literal["HARBOUR", "LANDING_SITE", "RELIEF_SHELTER"]
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    shelter_capacity: int | None = None
    contact_phone: str | None = None
    facilities: dict[str, Any] = Field(default_factory=dict)


class SafeRouteOut(_OutputBase):
    hazard_exposure: list[str] = Field(default_factory=list)
    nearest_safe_location: SafeLocationOut
    distance_km: float
    bearing_deg: float
    route_geojson: dict[str, Any] | None = None
    map_link: str
    helplines: list[HelplineOut] = Field(default_factory=list)
    disclaimer: str = SAFE_ROUTE_DISCLAIMER


class TripStartIn(_InputBase):
    site_id: UUID | None = None
    expected_return_site_id: UUID | None = None
    expected_return_at: datetime
    crew_count: int | None = Field(default=None, ge=1, le=200)
    vessel_info: str | None = Field(default=None, max_length=150)


class TripExtendIn(_InputBase):
    new_expected_return_at: datetime


class TripOut(_OutputBase):
    id: UUID
    user_id: UUID
    site_id: UUID | None = None
    expected_return_site_id: UUID | None = None
    crew_count: int | None = None
    vessel_info: str | None = None
    status: Literal[
        "ACTIVE",
        "EXTENDED",
        "SAFE",
        "COMPLETED",
        "OVERDUE",
        "OVERDUE_REMINDED",
        "ESCALATED",
        "SOS",
    ]
    started_at: datetime
    expected_return_at: datetime
    extended_until: datetime | None = None
    checked_in_at: datetime | None = None


class TripLocationPingIn(_InputBase):
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    speed_knots: float | None = Field(default=None, ge=0.0, le=100.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime | None = None


class TripLocationPingOut(_OutputBase):
    id: UUID
    trip_id: UUID
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    speed_knots: float | None = None
    heading_deg: float | None = None
    metadata_jsonb: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime


class OverdueCheckOut(_OutputBase):
    checked_at: datetime
    reminded_trip_ids: list[UUID] = Field(default_factory=list)
    escalated_trip_ids: list[UUID] = Field(default_factory=list)


class GeofenceCheckOut(_OutputBase):
    in_restricted_zone: bool
    zones: list[dict[str, Any]] = Field(default_factory=list)
    dataset_populated: bool
