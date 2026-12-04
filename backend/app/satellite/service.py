"""Service layer for Earth Observation layers, PFZ, fronts, blooms, and cyclones."""

from __future__ import annotations

import json
from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.core.exceptions import NotFoundError
from app.satellite.models import (
    BloomAlert,
    Cyclone,
    CycloneTrackPoint,
    FishAggregationZone,
    HazardDetection,
    OceanFront,
    OceanIndicator,
    PfzAdvisory,
    SatelliteProvenance,
)
from app.satellite.schemas import (
    FISH_HINT_DISCLAIMER,
    BloomAlertOut,
    CycloneOut,
    FishAggregationZoneOut,
    GeoJsonFeatureCollectionOut,
    GeoJsonFeatureOut,
    HazardDetectionOut,
    LayerMetadataOut,
    OceanIndicatorOut,
    PfzAdvisoryItemOut,
    PfzResponseOut,
    SatelliteProvenanceOut,
)

_OFFICIAL_PFZ_NOTE = (
    "Official Potential Fishing Zone (PFZ) bulletins are issued by INCOIS. "
    "Consult https://incois.gov.in/portal/pfz/pfz.jsp when local feed data is unavailable."
)
_BLOOM_CAVEAT = (
    "Satellite chlorophyll/bloom watch is informational only and never alters safety risk status."
)


def _parse_bbox(bbox_str: str | None) -> list[float] | None:
    if not bbox_str:
        return None
    parts = [float(p.strip()) for p in bbox_str.split(",") if p.strip()]
    if len(parts) != 4:
        return None
    return parts


def _bbox_envelope(bbox: list[float]) -> Any:
    min_lon, min_lat, max_lon, max_lat = bbox
    return func.ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326)


def _spatial_filter(
    geom_col: Any,
    *,
    bbox: list[float] | None = None,
    lat: float | None = None,
    lon: float | None = None,
    radius_km: float | None = None,
) -> list[Any]:
    clauses: list[Any] = []
    if bbox is not None:
        clauses.append(func.ST_Intersects(geom_col, _bbox_envelope(bbox)))
    if lat is not None and lon is not None:
        radius_m = (radius_km if radius_km is not None else 50.0) * 1000.0
        pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        clauses.append(func.ST_DWithin(cast(geom_col, Geography), cast(pt, Geography), radius_m))
    return clauses


class SatelliteService:
    """PostGIS-backed EO, PFZ, bloom, cyclone, and provenance service."""

    async def get_today_provenance(
        self, db: AsyncSession
    ) -> list[SatelliteProvenanceOut]:
        ist = ZoneInfo("Asia/Kolkata")
        today_ist = datetime.now(ist).date()
        start_utc = datetime.combine(today_ist, time.min, tzinfo=ist).astimezone(UTC)
        end_utc = start_utc + timedelta(days=1)
        rows = list(
            await db.scalars(
                select(SatelliteProvenance)
                .where(
                    SatelliteProvenance.pass_timestamp >= start_utc,
                    SatelliteProvenance.pass_timestamp < end_utc,
                )
                .order_by(SatelliteProvenance.pass_timestamp.desc())
                .limit(50)
            )
        )
        return [SatelliteProvenanceOut.model_validate(r) for r in rows]

    async def list_layers(self, db: AsyncSession) -> list[LayerMetadataOut]:
        provs = list(
            await db.scalars(
                select(SatelliteProvenance)
                .order_by(SatelliteProvenance.pass_timestamp.desc())
                .limit(20)
            )
        )
        by_param: dict[str, SatelliteProvenance] = {}
        for p in provs:
            key = p.parameter.lower()
            if key not in by_param:
                by_param[key] = p

        out: list[LayerMetadataOut] = []
        for param in ("sst", "chlorophyll", "cloud"):
            prov = by_param.get(param)
            if prov is None:
                continue
            out.append(
                LayerMetadataOut(
                    parameter=param,  # type: ignore[arg-type]
                    tile_url_template=f"/api/v1/satellite/layers/{param}/geojson",
                    geojson_available=True,
                    provenance=SatelliteProvenanceOut.model_validate(prov),
                )
            )
        return out

    async def get_layer_geojson(
        self,
        db: AsyncSession,
        parameter: str,
        *,
        bbox: list[float] | None = None,
        lat: float | None = None,
        lon: float | None = None,
        radius_km: float | None = None,
    ) -> GeoJsonFeatureCollectionOut:
        if parameter == "sst":
            return await self.get_fronts(db, bbox=bbox)
        if parameter == "chlorophyll":
            stmt = (
                select(
                    OceanIndicator,
                    LandingSite.code,
                    func.ST_AsGeoJSON(LandingSite.location).label("geojson"),
                )
                .join(LandingSite, OceanIndicator.site_id == LandingSite.id)
                .order_by(OceanIndicator.observed_at.desc())
            )
            for clause in _spatial_filter(
                LandingSite.location, bbox=bbox, lat=lat, lon=lon, radius_km=radius_km
            ):
                stmt = stmt.where(clause)
            rows = (await db.execute(stmt.limit(100))).all()
            features = [
                GeoJsonFeatureOut(
                    geometry=json.loads(gj),
                    properties={
                        "parameter": parameter,
                        "site_code": code,
                        "chl_a_mg_m3": ind.chl_a_mg_m3,
                        "chl_anomaly": ind.chl_anomaly,
                        "cloud_obscured": ind.cloud_obscured,
                        "observed_at": ind.observed_at.isoformat(),
                    },
                )
                for ind, code, gj in rows
                if gj
            ]
            return GeoJsonFeatureCollectionOut(
                features=features,
                properties={"parameter": parameter, "count": len(features)},
            )
        stmt = select(
            CycloneTrackPoint,
            func.ST_AsGeoJSON(CycloneTrackPoint.position).label("geojson"),
        )
        for clause in _spatial_filter(
            CycloneTrackPoint.position, bbox=bbox, lat=lat, lon=lon, radius_km=radius_km
        ):
            stmt = stmt.where(clause)
        rows = (await db.execute(stmt)).all()
        features = [
            GeoJsonFeatureOut(
                geometry=json.loads(gj),
                properties={
                    "parameter": parameter,
                    "point_time": pt.point_time.isoformat(),
                    "category": pt.category,
                    "wind_kt": pt.wind_kt,
                },
            )
            for pt, gj in rows
            if gj
        ]
        return GeoJsonFeatureCollectionOut(
            features=features,
            properties={"parameter": parameter, "count": len(features)},
        )

    async def get_ocean_indicator(
        self, db: AsyncSession, site_id: UUID
    ) -> OceanIndicatorOut:
        row = (
            await db.execute(
                select(OceanIndicator, SatelliteProvenance)
                .join(
                    SatelliteProvenance,
                    OceanIndicator.provenance_id == SatelliteProvenance.id,
                )
                .where(OceanIndicator.site_id == site_id)
                .order_by(OceanIndicator.observed_at.desc())
                .limit(1)
            )
        ).first()
        if row is None:
            raise NotFoundError("No ocean indicator found for site.", code="INDICATOR_NOT_FOUND")
        ind, prov = row
        return OceanIndicatorOut(
            site_id=ind.site_id,
            sst_c=ind.sst_c,
            sst_anomaly_c=ind.sst_anomaly_c,
            chl_a_mg_m3=ind.chl_a_mg_m3,
            chl_anomaly=ind.chl_anomaly,
            cloud_obscured=ind.cloud_obscured,
            observed_at=ind.observed_at,
            provenance=SatelliteProvenanceOut.model_validate(prov),
        )

    async def get_fronts(
        self,
        db: AsyncSession,
        *,
        bbox: list[float] | None = None,
    ) -> GeoJsonFeatureCollectionOut:
        stmt = (
            select(
                OceanFront,
                SatelliteProvenance,
                func.ST_AsGeoJSON(OceanFront.geom).label("geojson"),
            )
            .join(SatelliteProvenance, OceanFront.provenance_id == SatelliteProvenance.id)
            .order_by(OceanFront.detected_at.desc())
        )
        for clause in _spatial_filter(OceanFront.geom, bbox=bbox):
            stmt = stmt.where(clause)
        rows = (await db.execute(stmt.limit(100))).all()
        features = [
            GeoJsonFeatureOut(
                geometry=json.loads(gj),
                properties={
                    "label": "front detected",
                    "method": front.method,
                    "strength": front.strength,
                    "detected_at": front.detected_at.isoformat(),
                    "satellite": prov.satellite_name,
                    "sensor": prov.sensor_name,
                },
            )
            for front, prov, gj in rows
            if gj
        ]
        return GeoJsonFeatureCollectionOut(
            features=features,
            properties={"label": "front detected", "count": len(features)},
        )

    async def get_fish_zones(
        self, db: AsyncSession, site_id: UUID
    ) -> list[FishAggregationZoneOut]:
        stmt = (
            select(
                FishAggregationZone,
                func.ST_Y(FishAggregationZone.centroid).label("lat"),
                func.ST_X(FishAggregationZone.centroid).label("lon"),
            )
            .where(FishAggregationZone.site_id == site_id)
            .order_by(FishAggregationZone.valid_date.desc(), FishAggregationZone.index_score.desc())
            .limit(20)
        )
        rows = (await db.execute(stmt)).all()
        return [
            FishAggregationZoneOut(
                centroid_lat=float(z_lat),
                centroid_lon=float(z_lon),
                distance_km=zone.distance_km,
                bearing_deg=zone.bearing_deg,
                confidence=zone.confidence,  # type: ignore[arg-type]
                index_score=zone.index_score,
                is_official=False,
                disclaimer=FISH_HINT_DISCLAIMER,
            )
            for zone, z_lat, z_lon in rows
        ]

    async def get_pfz_advisories(
        self,
        db: AsyncSession,
        *,
        site_id: UUID | None = None,
        bbox: list[float] | None = None,
        lat: float | None = None,
        lon: float | None = None,
        radius_km: float | None = None,
    ) -> PfzResponseOut:
        stmt = select(
            PfzAdvisory,
            func.ST_AsGeoJSON(PfzAdvisory.geom).label("geojson"),
        ).order_by(PfzAdvisory.bulletin_date.desc())
        if site_id is not None:
            stmt = stmt.where(PfzAdvisory.site_id == site_id)
        for clause in _spatial_filter(
            PfzAdvisory.geom, bbox=bbox, lat=lat, lon=lon, radius_km=radius_km
        ):
            stmt = stmt.where(clause)

        rows = (await db.execute(stmt.limit(50))).all()
        items = [
            PfzAdvisoryItemOut(
                id=adv.id,
                site_id=adv.site_id,
                source=adv.source,
                is_official=adv.is_official,
                bulletin_date=adv.bulletin_date,
                advisory_text=adv.advisory_text,
                geojson=json.loads(gj) if gj else None,
                portal_url=adv.portal_url,
            )
            for adv, gj in rows
        ]
        return PfzResponseOut(
            available=bool(items),
            advisories=items,
            official_portal_note=_OFFICIAL_PFZ_NOTE,
            source=items[0].source if items else "INCOIS_PFZ",
        )

    async def get_bloom_alerts(
        self,
        db: AsyncSession,
        *,
        site_id: UUID | None = None,
        bbox: list[float] | None = None,
    ) -> list[BloomAlertOut]:
        stmt = (
            select(BloomAlert, SatelliteProvenance)
            .join(SatelliteProvenance, BloomAlert.provenance_id == SatelliteProvenance.id)
            .order_by(BloomAlert.detected_at.desc())
        )
        if site_id is not None:
            stmt = stmt.where(BloomAlert.site_id == site_id)
        if bbox is not None:
            stmt = stmt.where(func.ST_Intersects(BloomAlert.area_geom, _bbox_envelope(bbox)))

        rows = (await db.execute(stmt.limit(50))).all()
        return [
            BloomAlertOut(
                severity=alert.severity,
                cloud_obscured=alert.cloud_obscured,
                copy_label=(
                    "no clear pass"
                    if alert.cloud_obscured
                    else "possible bloom detected by satellite"
                ),
                source=prov.satellite_name,
                pass_timestamp=prov.pass_timestamp,
                cloud_cover_caveat=_BLOOM_CAVEAT,
                never_alters_risk_status=True,
            )
            for alert, prov in rows
        ]

    async def get_cyclones(self, db: AsyncSession) -> list[CycloneOut]:
        cyclones = list(
            await db.scalars(
                select(Cyclone)
                .where(func.upper(Cyclone.status) != "DISSIPATED")
                .order_by(Cyclone.issued_at.desc())
                .limit(20)
            )
        )
        if not cyclones:
            return []

        cyclone_ids = [c.id for c in cyclones]
        pts_rows = (
            await db.execute(
                select(
                    CycloneTrackPoint,
                    func.ST_AsGeoJSON(CycloneTrackPoint.position).label("pt_json"),
                )
                .where(CycloneTrackPoint.cyclone_id.in_(cyclone_ids))
                .order_by(CycloneTrackPoint.point_time.asc())
            )
        ).all()

        pts_by_cyclone: dict[UUID, list[GeoJsonFeatureOut]] = {cid: [] for cid in cyclone_ids}
        for pt, pt_json in pts_rows:
            if not pt_json:
                continue
            pts_by_cyclone[pt.cyclone_id].append(
                GeoJsonFeatureOut(
                    geometry=json.loads(pt_json),
                    properties={
                        "point_time": pt.point_time.isoformat(),
                        "category": pt.category,
                        "wind_kt": pt.wind_kt,
                    },
                )
            )

        return [
            CycloneOut(
                imd_id=cyc.imd_id,
                name=cyc.name,
                category=cyc.category,
                status=cyc.status,
                advisory_text=cyc.advisory_text,
                is_official=cyc.is_official,
                track_geojson=GeoJsonFeatureCollectionOut(
                    features=pts_by_cyclone.get(cyc.id, [])
                ),
                cloud_overlay_url="/api/v1/satellite/layers/cloud/geojson",
                issued_at=cyc.issued_at,
            )
            for cyc in cyclones
        ]

    async def get_hazard_detections(
        self,
        db: AsyncSession,
        *,
        bbox: list[float] | None = None,
        lat: float | None = None,
        lon: float | None = None,
        radius_km: float | None = None,
    ) -> list[HazardDetectionOut]:
        stmt = select(
            HazardDetection,
            func.ST_AsGeoJSON(HazardDetection.geom).label("geojson"),
        ).order_by(HazardDetection.observed_at.desc())
        for clause in _spatial_filter(
            HazardDetection.geom, bbox=bbox, lat=lat, lon=lon, radius_km=radius_km
        ):
            stmt = stmt.where(clause)
        rows = (await db.execute(stmt.limit(50))).all()
        return [
            HazardDetectionOut(
                id=det.id,
                hazard_type=det.hazard_type,  # type: ignore[arg-type]
                confidence_score=det.confidence_score,
                sensor_source=det.sensor_source,
                geojson=json.loads(gj),
                observed_at=det.observed_at,
                metadata_jsonb=det.metadata_jsonb,
            )
            for det, gj in rows
            if gj
        ]
