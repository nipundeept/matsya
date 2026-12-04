"""SQLAlchemy 2.0 async ORM models for Earth Observation and cyclone tracking."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

__all__ = [
    "ConfidenceLevel",
    "HazardType",
    "ZoneType",
    "SatelliteProvenance",
    "OceanIndicator",
    "OceanFront",
    "FishAggregationZone",
    "PfzAdvisory",
    "BloomAlert",
    "Cyclone",
    "CycloneTrackPoint",
    "HazardDetection",
]


class ConfidenceLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ZoneType(StrEnum):
    PFZ = "PFZ"
    FAD = "FAD"
    REEF = "REEF"


class HazardType(StrEnum):
    OIL_SPILL = "OIL_SPILL"
    VESSEL_ANOMALY = "VESSEL_ANOMALY"
    DEBRIS = "DEBRIS"
    OTHER = "OTHER"


def _in_check(column: str, enum_cls: type[StrEnum]) -> str:
    allowed = ", ".join(f"'{member.value}'" for member in enum_cls)
    return f"{column} IN ({allowed})"


class SatelliteProvenance(Base):
    """Satellite pass and sensor provenance metadata for EO products."""

    __tablename__ = "satellite_provenance"
    __table_args__ = (
        UniqueConstraint("product_id", name="uq_satellite_provenance_product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    satellite_name: Mapped[str] = mapped_column(String(64), nullable=False)
    sensor_name: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[str] = mapped_column(String(160), nullable=False)
    parameter: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    pass_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    spatial_resolution_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    processing_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    cloud_cover_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class OceanIndicator(Base):
    """Per-site Sea Surface Temperature (SST) and Chlorophyll-a anomalies."""

    __tablename__ = "ocean_indicators"
    __table_args__ = (
        Index("ix_ocean_indicators_site_observed", "site_id", "observed_at"),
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
    provenance_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("satellite_provenance.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sst_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    sst_anomaly_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    chl_a_mg_m3: Mapped[float | None] = mapped_column(Float, nullable=True)
    chl_anomaly: Mapped[float | None] = mapped_column(Float, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cloud_obscured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    provenance: Mapped[SatelliteProvenance] = relationship()


class OceanFront(Base):
    """Detected SST / Chlorophyll thermal or productivity fronts."""

    __tablename__ = "ocean_fronts"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provenance_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("satellite_provenance.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    method: Mapped[str] = mapped_column(String(64), nullable=False)
    strength: Mapped[float | None] = mapped_column(Float, nullable=True)
    geom: Mapped[Any] = mapped_column(
        Geometry("MULTILINESTRING", srid=4326), nullable=False
    )

    provenance: Mapped[SatelliteProvenance] = relationship()


class FishAggregationZone(Base):
    """Heuristic satellite-derived PFZ, FAD, and reef fish aggregation zones."""

    __tablename__ = "fish_aggregation_zones"
    __table_args__ = (
        CheckConstraint(_in_check("confidence", ConfidenceLevel), name="confidence"),
        CheckConstraint(_in_check("zone_type", ZoneType), name="zone_type"),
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
    provenance_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("satellite_provenance.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        default="Offshore PFZ Sector",
        server_default=text("'Offshore PFZ Sector'"),
    )
    zone_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ZoneType.PFZ.value,
        server_default=text("'PFZ'"),
    )
    centroid: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    radius_km: Mapped[float] = mapped_column(
        Float, nullable=False, default=5.0, server_default=text("5.0")
    )
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    bearing_deg: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    index_score: Mapped[float] = mapped_column(Float, nullable=False)
    target_species: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    sea_surface_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    chlorophyll_mg_m3: Mapped[float | None] = mapped_column(Float, nullable=True)
    depth_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    advisory_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true"), index=True
    )

    provenance: Mapped[SatelliteProvenance] = relationship()


class PfzAdvisory(Base):
    """Official or ingested Potential Fishing Zone (PFZ) bulletin geometry."""

    __tablename__ = "pfz_advisories"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    bulletin_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    advisory_text: Mapped[str] = mapped_column(Text, nullable=False)
    geom: Mapped[Any | None] = mapped_column(
        Geometry("GEOMETRY", srid=4326), nullable=True
    )
    portal_url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class BloomAlert(Base):
    """Satellite algal bloom watch notice (informational only)."""

    __tablename__ = "bloom_alerts"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("landing_sites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provenance_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("satellite_provenance.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    cloud_obscured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notice_text: Mapped[str] = mapped_column(Text, nullable=False)
    area_geom: Mapped[Any | None] = mapped_column(
        Geometry("POLYGON", srid=4326), nullable=True
    )
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    provenance: Mapped[SatelliteProvenance] = relationship()


class Cyclone(Base):
    """Official IMD cyclone bulletin and lifecycle record."""

    __tablename__ = "cyclones"
    __table_args__ = (UniqueConstraint("imd_id", name="uq_cyclones_imd_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    imd_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    advisory_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_official: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    track_points: Mapped[list[CycloneTrackPoint]] = relationship(
        back_populates="cyclone", cascade="all, delete-orphan", passive_deletes=True
    )


class CycloneTrackPoint(Base):
    """Individual observed or forecast cyclone track point and cone of uncertainty."""

    __tablename__ = "cyclone_track_points"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    cyclone_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("cyclones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    point_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    wind_kt: Mapped[float | None] = mapped_column(Float, nullable=True)
    position: Mapped[Any] = mapped_column(Geometry("POINT", srid=4326), nullable=False)
    cone_geom: Mapped[Any | None] = mapped_column(
        Geometry("POLYGON", srid=4326), nullable=True
    )

    cyclone: Mapped[Cyclone] = relationship(back_populates="track_points")


class HazardDetection(Base):
    """SAR/optical oil-spill or anomalous vessel hazard detection."""

    __tablename__ = "eo_hazard_detections"
    __table_args__ = (
        CheckConstraint(_in_check("hazard_type", HazardType), name="hazard_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    provenance_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("satellite_provenance.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hazard_type: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    sensor_source: Mapped[str] = mapped_column(String(64), nullable=False)
    geom: Mapped[Any] = mapped_column(Geometry("GEOMETRY", srid=4326), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metadata_jsonb: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    provenance: Mapped[SatelliteProvenance] = relationship()
