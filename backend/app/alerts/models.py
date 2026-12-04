"""SQLAlchemy 2.0 async ORM models for subscriptions, alert events, and delivery logs."""

from __future__ import annotations

import uuid
from datetime import datetime, time
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

__all__ = [
    "AlertChannel",
    "AlertType",
    "AlertDeliveryStatus",
    "AlertEventType",
    "AlertSeverity",
    "AlertEventStatus",
    "Subscription",
    "AlertEvent",
    "AlertLog",
]


class AlertChannel(StrEnum):
    WHATSAPP = "WHATSAPP"
    SMS = "SMS"
    PUSH = "PUSH"


class AlertType(StrEnum):
    DAILY = "DAILY"
    URGENT = "URGENT"
    SOS = "SOS"
    TRIP_OVERDUE = "TRIP_OVERDUE"


class AlertDeliveryStatus(StrEnum):
    SENT = "SENT"
    FAILED = "FAILED"
    FALLBACK_SMS = "FALLBACK_SMS"


class AlertEventType(StrEnum):
    SOS = "SOS"
    TRIP_OVERDUE = "TRIP_OVERDUE"
    SEVERE_WEATHER = "SEVERE_WEATHER"
    DAILY = "DAILY"
    URGENT = "URGENT"


class AlertSeverity(StrEnum):
    INFO = "INFO"
    CAUTION = "CAUTION"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertEventStatus(StrEnum):
    TRIGGERED = "TRIGGERED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    ESCALATED = "ESCALATED"
    RESOLVED = "RESOLVED"


def _in_check(column: str, enum_cls: type[StrEnum]) -> str:
    allowed = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({allowed})"


class Subscription(Base):
    """User daily/urgent alert subscription anchored in Asia/Kolkata IST time."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(_in_check("channel", AlertChannel), name="channel"),
        Index(
            "uq_subscriptions_active_user_site_channel",
            "user_id",
            "site_id",
            "channel",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    preferred_send_time_ist: Mapped[time] = mapped_column(Time, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class AlertEvent(Base):
    """Lifecycle event for SOS, overdue trip, or severe-weather alerts."""

    __tablename__ = "alert_events"
    __table_args__ = (
        CheckConstraint(_in_check("alert_type", AlertEventType), name="alert_type"),
        CheckConstraint(_in_check("severity", AlertSeverity), name="severity"),
        CheckConstraint(_in_check("status", AlertEventStatus), name="status"),
        Index("ix_alert_events_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trip_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("trips.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alert_type: Mapped[str] = mapped_column(String(24), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=AlertEventStatus.TRIGGERED.value,
        server_default=text("'TRIGGERED'"),
    )
    last_known_location: Mapped[Any | None] = mapped_column(
        Geometry("POINT", srid=4326), nullable=True
    )
    details_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    escalated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AlertLog(Base):
    """Idempotent audit log of outbound SMS/WhatsApp/voice alert deliveries."""

    __tablename__ = "alert_log"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_alert_log_idempotency_key"),
        CheckConstraint(_in_check("alert_type", AlertType), name="alert_type"),
        CheckConstraint(_in_check("status", AlertDeliveryStatus), name="status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alert_event_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("alert_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    emergency_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("emergency_contacts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alert_type: Mapped[str] = mapped_column(String(24), nullable=False)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    template_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
