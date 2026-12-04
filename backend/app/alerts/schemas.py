"""Pydantic v2 schemas for alert subscriptions, events, and notification logs."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class _InputBase(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class _OutputBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)


class SubscriptionCreate(_InputBase):
    site_id: UUID
    channel: Literal["WHATSAPP", "SMS", "PUSH"]
    preferred_send_time_ist: time


class SubscriptionUpdate(_InputBase):
    site_id: UUID | None = None
    preferred_send_time_ist: time | None = None
    is_active: bool | None = None


class SubscriptionOut(_OutputBase):
    id: UUID
    site_id: UUID
    channel: Literal["WHATSAPP", "SMS", "PUSH"]
    preferred_send_time_ist: time
    is_active: bool
    updated_at: datetime


class AlertEventCreateIn(_InputBase):
    trip_id: UUID | None = None
    site_id: UUID | None = None
    alert_type: Literal["SOS", "TRIP_OVERDUE", "SEVERE_WEATHER", "DAILY", "URGENT"]
    severity: Literal["INFO", "CAUTION", "HIGH", "CRITICAL"] = "HIGH"
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    details_jsonb: dict[str, Any] = Field(default_factory=dict)


class AlertEventStatusUpdateIn(_InputBase):
    status: Literal["TRIGGERED", "ACKNOWLEDGED", "ESCALATED", "RESOLVED"]


class AlertEventOut(_OutputBase):
    id: UUID
    user_id: UUID
    trip_id: UUID | None = None
    site_id: UUID | None = None
    alert_type: Literal["SOS", "TRIP_OVERDUE", "SEVERE_WEATHER", "DAILY", "URGENT"]
    severity: Literal["INFO", "CAUTION", "HIGH", "CRITICAL"]
    status: Literal["TRIGGERED", "ACKNOWLEDGED", "ESCALATED", "RESOLVED"]
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    details_jsonb: dict[str, Any] = Field(default_factory=dict)
    triggered_at: datetime
    acknowledged_at: datetime | None = None
    escalated_at: datetime | None = None
    resolved_at: datetime | None = None


class AlertLogOut(_OutputBase):
    id: UUID
    site_id: UUID | None = None
    alert_event_id: UUID | None = None
    emergency_contact_id: UUID | None = None
    alert_type: Literal["DAILY", "URGENT", "SOS", "TRIP_OVERDUE"]
    channel: str
    template_name: str
    status: Literal["SENT", "FAILED", "FALLBACK_SMS"]
    sent_at: datetime


class EmergencyContactNotificationOut(_OutputBase):
    id: UUID
    emergency_contact_id: UUID | None = None
    alert_event_id: UUID | None = None
    channel: str
    status: Literal["SENT", "FAILED", "FALLBACK_SMS"]
    template_name: str
    sent_at: datetime
