"""Tests for PostGIS satellite EO queries, PFZ fallback, bloom isolation, and GeoJSON."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from geoalchemy2 import WKTElement
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite, StatusCache
from app.satellite.models import (
    BloomAlert,
    FishAggregationZone,
    HazardDetection,
    OceanFront,
    PfzAdvisory,
    SatelliteProvenance,
)


@pytest.mark.asyncio
async def test_pfz_unavailable_returns_empty_with_official_portal_note(
    async_client: AsyncClient,
) -> None:
    resp = await async_client.get("/api/v1/satellite/pfz")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is False
    assert data["advisories"] == []
    assert "INCOIS" in data["official_portal_note"]


@pytest.mark.asyncio
async def test_pfz_spatial_bbox_and_radius_queries(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    pfz_inside = PfzAdvisory(
        source="INCOIS_PFZ",
        is_official=True,
        bulletin_date=date.today(),
        advisory_text="PFZ off Malpe coast",
        geom=WKTElement("POINT(74.65 13.35)", srid=4326),
        portal_url="https://incois.gov.in/portal/pfz/pfz.jsp",
    )
    pfz_far = PfzAdvisory(
        source="INCOIS_PFZ",
        is_official=True,
        bulletin_date=date.today(),
        advisory_text="PFZ far south",
        geom=WKTElement("POINT(76.50 8.50)", srid=4326),
    )
    db_session.add_all([pfz_inside, pfz_far])
    await db_session.commit()

    bbox_resp = await async_client.get(
        "/api/v1/satellite/pfz", params={"bbox": "74.0,13.0,75.0,14.0"}
    )
    assert bbox_resp.status_code == 200
    bbox_data = bbox_resp.json()
    assert bbox_data["available"] is True
    assert len(bbox_data["advisories"]) == 1
    assert bbox_data["advisories"][0]["advisory_text"] == "PFZ off Malpe coast"

    rad_resp = await async_client.get(
        "/api/v1/satellite/pfz", params={"lat": 13.35, "lon": 74.70, "radius_km": 30.0}
    )
    assert rad_resp.status_code == 200
    assert len(rad_resp.json()["advisories"]) == 1


@pytest.mark.asyncio
async def test_bloom_alerts_copy_rules_and_never_alter_status(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    now = datetime.now(UTC)
    site = LandingSite(
        code="KAR_KARWAR_EO",
        name_en="Karwar",
        district="Uttara Kannada",
        location=WKTElement("POINT(74.12 14.81)", srid=4326),
    )
    prov = SatelliteProvenance(
        satellite_name="MODIS-Aqua",
        sensor_name="MODIS",
        product_id=f"MODIS-CHL-{now.timestamp()}",
        parameter="chlorophyll",
        pass_timestamp=now,
        cloud_cover_pct=40.0,
    )
    db_session.add_all([site, prov])
    await db_session.flush()

    db_session.add(
        StatusCache(
            site_id=site.id,
            slot_start=now,
            slot_end=now + timedelta(hours=3),
            risk_level="GO",
            reason_codes=[],
            source="INCOIS_OSF",
            is_official=True,
            last_updated=now,
        )
    )
    db_session.add_all(
        [
            BloomAlert(
                site_id=site.id,
                provenance_id=prov.id,
                severity="MODERATE",
                cloud_obscured=True,
                notice_text="Cloud covered pass",
                area_geom=WKTElement(
                    "POLYGON((74.0 14.7, 74.2 14.7, 74.2 14.9, 74.0 14.9, 74.0 14.7))",
                    srid=4326,
                ),
                detected_at=now,
            ),
            BloomAlert(
                site_id=site.id,
                provenance_id=prov.id,
                severity="HIGH",
                cloud_obscured=False,
                notice_text="High chlorophyll-a",
                area_geom=WKTElement(
                    "POLYGON((74.0 14.7, 74.2 14.7, 74.2 14.9, 74.0 14.9, 74.0 14.7))",
                    srid=4326,
                ),
                detected_at=now - timedelta(hours=1),
            ),
        ]
    )
    await db_session.commit()

    resp = await async_client.get("/api/v1/satellite/blooms", params={"site_id": str(site.id)})
    assert resp.status_code == 200
    blooms = resp.json()
    assert len(blooms) == 2
    assert {b["copy_label"] for b in blooms} == {
        "no clear pass",
        "possible bloom detected by satellite",
    }
    assert all(b["never_alters_risk_status"] is True for b in blooms)

    # Confirm status_cache risk_level remains untouched.
    risk = await db_session.scalar(
        select(StatusCache.risk_level).where(StatusCache.site_id == site.id)
    )
    assert risk == "GO"


@pytest.mark.asyncio
async def test_fronts_geojson_fish_zones_and_hazards(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    now = datetime.now(UTC)
    site = LandingSite(
        code="KAR_MANGALURU_EO",
        name_en="Mangaluru",
        district="Dakshina Kannada",
        location=WKTElement("POINT(74.83 12.85)", srid=4326),
    )
    prov = SatelliteProvenance(
        satellite_name="Sentinel-1",
        sensor_name="SAR",
        product_id=f"S1-SAR-{now.timestamp()}",
        parameter="sst",
        pass_timestamp=now,
    )
    db_session.add_all([site, prov])
    await db_session.flush()

    db_session.add(
        OceanFront(
            provenance_id=prov.id,
            detected_at=now,
            method="sobel",
            strength=0.85,
            geom=WKTElement("MULTILINESTRING((74.6 12.8, 74.7 12.9))", srid=4326),
        )
    )
    db_session.add(
        FishAggregationZone(
            site_id=site.id,
            provenance_id=prov.id,
            centroid=WKTElement("POINT(74.60 12.85)", srid=4326),
            distance_km=25.0,
            bearing_deg=270.0,
            confidence="MEDIUM",
            index_score=0.72,
            valid_date=date.today(),
        )
    )
    db_session.add(
        HazardDetection(
            provenance_id=prov.id,
            hazard_type="OIL_SPILL",
            confidence_score=0.81,
            sensor_source="Sentinel-1",
            geom=WKTElement("POINT(74.62 12.86)", srid=4326),
            observed_at=now,
        )
    )
    await db_session.commit()

    fronts_resp = await async_client.get(
        "/api/v1/satellite/fronts", params={"bbox": "74.0,12.5,75.0,13.5"}
    )
    assert fronts_resp.status_code == 200
    fc = fronts_resp.json()
    assert fc["type"] == "FeatureCollection"
    assert len(fc["features"]) == 1
    assert fc["features"][0]["properties"]["label"] == "front detected"

    fz_resp = await async_client.get(f"/api/v1/satellite/fish-zones/{site.id}")
    assert fz_resp.status_code == 200
    zones = fz_resp.json()
    assert len(zones) == 1
    assert zones[0]["is_official"] is False

    haz_resp = await async_client.get(
        "/api/v1/satellite/hazards", params={"lat": 12.85, "lon": 74.62, "radius_km": 10.0}
    )
    assert haz_resp.status_code == 200
    assert len(haz_resp.json()) == 1
    assert haz_resp.json()[0]["hazard_type"] == "OIL_SPILL"
