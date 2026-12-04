"""SQLAlchemy 2.0 async ORM models for landing sites, forecasts, and advisories."""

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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

__all__ = [
    "RiskLevel",
    "RatingBand",
    "SourceHealthStatus",
    "LandingSite",
    "Forecast",
    "StatusCache",
    "SiteRating",
    "DataSourceHealth",
]


class RiskLevel(StrEnum):
    GO = "GO"
    CAUTION = "CAUTION"
    NO_GO = "NO_GO"
    NO_DATA = "NO_DATA"


class RatingBand(StrEnum):
    CALM = "Calm"
    MODERATE = "Moderate"
    ROUGH = "Rough"


class SourceHealthStatus(StrEnum):
    HEALTHY = "HEALTHY"
    STALE = "STALE"
    ANOMALOUS = "ANOMALOUS"
    ERROR = "ERROR"


def _in_check(column: str, enum_cls: type[StrEnum]) -> str:
    allowed = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({allowed})"


class LandingSite(Base):
    """Coastal fish landing centre or harbour in SRID 4326."""

    __tablename__ = "landing_sites"
    __table_args__ = (UniqueConstraint("code", name="uq_landing_sites_code"),)

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(120), nullable=True)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Karnataka", server_default=text("'Karnataka'")
    )
    harbor_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    exposure_factor: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0, server_default=text("1.0")
    )
    location: Mapped[Any] = mapped_column(
        Geometry("POINT", srid=4326), nullable=False
    )
    hazard_radius_m: Mapped[float] = mapped_column(
        Float, nullable=False, default=5000.0, server_default=text("5000.0")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    forecasts: Mapped[list[Forecast]] = relationship(
        back_populates="site", cascade="all, delete-orphan", passive_deletes=True
    )
    status_slots: Mapped[list[StatusCache]] = relationship(
        back_populates="site", cascade="all, delete-orphan", passive_deletes=True
    )
    ratings: Mapped[list[SiteRating]] = relationship(
        back_populates="site", cascade="all, delete-orphan", passive_deletes=True
    )


class Forecast(Base):
    """Normalized 3-hourly marine forecast slot per landing site and data source."""

    __tablename__ = "forecasts"
    __table_args__ = (Index("ix_forecasts_site_slot", "site_id", "slot_start"),)

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    wave_height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    wave_period_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    swell_height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_speed_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_direction_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_speed_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    tide_height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    cyclone_warning_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    incois_warning_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_valid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    site: Mapped[LandingSite] = relationship(back_populates="forecasts")


class StatusCache(Base):
    """Deterministic Go/Caution/No-Go/No-Data advisory status per 3-hour slot."""

    __tablename__ = "status_cache"
    __table_args__ = (
        UniqueConstraint("site_id", "slot_start", name="uq_status_cache_site_slot"),
        CheckConstraint(_in_check("risk_level", RiskLevel), name="risk_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    risk_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default=RiskLevel.NO_DATA.value
    )
    reason_codes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    site: Mapped[LandingSite] = relationship(back_populates="status_slots")


class SiteRating(Base):
    """Deterministic sea-condition rating (Calm/Moderate/Rough) per site slot."""

    __tablename__ = "site_ratings"
    __table_args__ = (
        UniqueConstraint("site_id", "slot_start", name="uq_site_ratings_site_slot"),
        CheckConstraint(_in_check("rating", RatingBand), name="rating"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rating: Mapped[str] = mapped_column(String(16), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    factors_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    site: Mapped[LandingSite] = relationship(back_populates="ratings")


class DataSourceHealth(Base):
    """Freshness and anomaly health check history for external forecast sources."""

    __tablename__ = "data_source_health"
    __table_args__ = (
        CheckConstraint(_in_check("status", SourceHealthStatus), name="status"),
        Index("ix_data_source_health_source_checked", "source_name", "checked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    freshness_age_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anomaly_flag: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    details_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
