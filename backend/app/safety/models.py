"""SQLAlchemy 2.0 async ORM models for safety, trips, GPS telemetry, SOS, and routing."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

__all__ = [
    "SafeLocationType",
    "RestrictedZoneType",
    "HelplineCategory",
    "TripStatus",
    "SosStatus",
    "SafeLocation",
    "RestrictedZone",
    "Helpline",
    "Trip",
    "TripLocationPing",
    "SosEvent",
    "SafeRouteRequest",
]


class SafeLocationType(StrEnum):
    HARBOUR = "HARBOUR"
    LANDING_SITE = "LANDING_SITE"
    RELIEF_SHELTER = "RELIEF_SHELTER"


class RestrictedZoneType(StrEnum):
    DEFENCE = "DEFENCE"
    MARINE_PROTECTED_AREA = "MARINE_PROTECTED_AREA"
    PORT_APPROACH = "PORT_APPROACH"
    SEASONAL_CLOSURE = "SEASONAL_CLOSURE"


class HelplineCategory(StrEnum):
    COAST_GUARD = "COAST_GUARD"
    COASTAL_POLICE = "COASTAL_POLICE"
    DISASTER_CONTROL = "DISASTER_CONTROL"
    FISHERIES_DEPT = "FISHERIES_DEPT"
    AMBULANCE = "AMBULANCE"


class TripStatus(StrEnum):
    ACTIVE = "ACTIVE"
    EXTENDED = "EXTENDED"
    SAFE = "SAFE"
    COMPLETED = "COMPLETED"
    OVERDUE = "OVERDUE"
    OVERDUE_REMINDED = "OVERDUE_REMINDED"
    ESCALATED = "ESCALATED"
    SOS = "SOS"


class SosStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CANCELLED = "CANCELLED"
    RESOLVED = "RESOLVED"


def _in_check(column: str, enum_cls: type[StrEnum]) -> str:
    allowed = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({allowed})"


class SafeLocation(Base):
    """Sheltered harbour, safe landing site, or coastal relief shelter (SRID 4326)."""

    __tablename__ = "safe_locations"
    __table_args__ = (
        CheckConstraint(_in_check("location_type", SafeLocationType), name="location_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(150), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(150), nullable=True)
    location_type: Mapped[str] = mapped_column(String(24), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    geom: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    shelter_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    facilities_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class RestrictedZone(Base):
    """Official gazetted marine exclusion or protected zone polygon (SRID 4326)."""

    __tablename__ = "restricted_zones"
    __table_args__ = (
        CheckConstraint(_in_check("zone_type", RestrictedZoneType), name="zone_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False)
    authority: Mapped[str] = mapped_column(String(120), nullable=False)
    geom: Mapped[Any] = mapped_column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)
    active_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class Helpline(Base):
    """Verified official emergency helpline numbers."""

    __tablename__ = "helplines"
    __table_args__ = (
        CheckConstraint(_in_check("category", HelplineCategory), name="category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name_en: Mapped[str] = mapped_column(String(150), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(150), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(150), nullable=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    whatsapp_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    display_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class Trip(Base):
    """Fishing trip / float-plan check-in record for overdue safety monitoring."""

    __tablename__ = "trips"
    __table_args__ = (
        CheckConstraint(_in_check("status", TripStatus), name="status"),
        Index("ix_trips_status_expected_return", "status", "expected_return_at"),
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
    expected_return_site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    crew_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vessel_info: Mapped[str | None] = mapped_column(String(150), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expected_return_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    extended_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    checked_in_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default=TripStatus.ACTIVE.value,
        server_default=text("'ACTIVE'"),
    )
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    escalated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    pings: Mapped[list[TripLocationPing]] = relationship(
        back_populates="trip", cascade="all, delete-orphan", passive_deletes=True
    )


class TripLocationPing(Base):
    """GPS telemetry breadcrumb ping recorded during an active fishing trip."""

    __tablename__ = "trip_location_pings"
    __table_args__ = (
        Index("ix_trip_location_pings_trip_recorded", "trip_id", "recorded_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    trip_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("trips.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    geom: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    speed_knots: Mapped[float | None] = mapped_column(Float, nullable=True)
    heading_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    trip: Mapped[Trip] = relationship(back_populates="pings")


class SosEvent(Base):
    """Emergency SOS trigger event with last known coordinates."""

    __tablename__ = "sos_events"
    __table_args__ = (CheckConstraint(_in_check("status", SosStatus), name="status"),)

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
    location: Mapped[Any | None] = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=SosStatus.ACTIVE.value,
        server_default=text("'ACTIVE'"),
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notified_contacts_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )


class SafeRouteRequest(Base):
    """Audit log of safe-harbour routing guidance requests."""

    __tablename__ = "safe_route_requests"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    origin: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    target_safe_location_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("safe_locations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hazard_detected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    route_geom: Mapped[Any | None] = mapped_column(
        Geometry("LINESTRING", srid=4326), nullable=True
    )
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    bearing_deg: Mapped[float] = mapped_column(Float, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
