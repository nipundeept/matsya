"""Tests for Fish Aggregation & PFZ spatial endpoints, safety gating, RAG, and WhatsApp."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from geoalchemy2 import WKTElement
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite, StatusCache
from app.safety.models import RestrictedZone
from app.satellite.models import (
    ConfidenceLevel,
    FishAggregationZone,
    SatelliteProvenance,
    ZoneType,
)
from app.voice_rag.service import VoiceRagAssistantService
from app.whatsapp.state_machine import WhatsAppMenuEngine
from app.whatsapp.state_store import MENU_STATE_AWAITING_FISHING_ZONES, ConversationStateStore


async def _seed_test_harbour_and_zones(
    db: AsyncSession,
    *,
    risk_level: str = "GO",
) -> tuple[LandingSite, FishAggregationZone, FishAggregationZone]:
    now = datetime.now(UTC)
    uid = uuid4().hex[:8]
    site = LandingSite(
        code=f"PFZ_TEST_{uid}",
        name_en="Test Mangaluru Port",
        name_kn="ಟೆಸ್ಟ್ ಮಂಗಳೂರು ಬಂದರು",
        name_hi="टेस्ट मंगलुरु पोर्ट",
        district="Dakshina Kannada",
        location=WKTElement("POINT(74.8300 12.8500)", srid=4326),
        exposure_factor=1.0,
    )
    prov = SatelliteProvenance(
        satellite_name="MODIS-Aqua",
        sensor_name="MODIS",
        product_id=f"PFZ-TEST-{uid}",
        parameter="pfz",
        pass_timestamp=now,
    )
    db.add_all([site, prov])
    await db.flush()

    db.add(
        StatusCache(
            site_id=site.id,
            slot_start=now,
            slot_end=now + timedelta(hours=3),
            risk_level=risk_level,
            reason_codes=["HIGH_WAVE"] if risk_level == "NO_GO" else [],
            source="INCOIS_OSF",
            is_official=True,
            last_updated=now,
        )
    )

    near_zone = FishAggregationZone(
        site_id=site.id,
        provenance_id=prov.id,
        name="Near Reef Mackerel FAD",
        zone_type=ZoneType.FAD.value,
        centroid=WKTElement("POINT(74.8100 12.8500)", srid=4326),
        latitude=12.8500,
        longitude=74.8100,
        radius_km=3.0,
        distance_km=2.2,
        bearing_deg=270.0,
        confidence=ConfidenceLevel.HIGH.value,
        index_score=0.92,
        target_species=["Indian Mackerel (Bangude)", "Trevally"],
        sea_surface_temp_c=28.2,
        chlorophyll_mg_m3=1.85,
        depth_meters=21.0,
        advisory_note="Anchored shallow FAD close to port channel.",
        valid_date=now.date(),
        valid_until=now + timedelta(hours=48),
        is_active=True,
    )
    far_zone = FishAggregationZone(
        site_id=site.id,
        provenance_id=prov.id,
        name="Far Shelf Tuna PFZ",
        zone_type=ZoneType.PFZ.value,
        centroid=WKTElement("POINT(74.6000 12.8500)", srid=4326),
        latitude=12.8500,
        longitude=74.6000,
        radius_km=7.0,
        distance_km=24.9,
        bearing_deg=270.0,
        confidence=ConfidenceLevel.MEDIUM.value,
        index_score=0.77,
        target_species=["Yellowfin Tuna", "Seer Fish"],
        sea_surface_temp_c=28.6,
        chlorophyll_mg_m3=1.40,
        depth_meters=46.0,
        advisory_note="Thermal gradient on outer shelf.",
        valid_date=now.date(),
        valid_until=now + timedelta(hours=48),
        is_active=True,
    )
    db.add_all([near_zone, far_zone])
    await db.commit()
    return site, near_zone, far_zone


@pytest.mark.asyncio
async def test_fishing_zones_nearby_ranking_filters_and_route(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    site, near_zone, _far_zone = await _seed_test_harbour_and_zones(db_session, risk_level="GO")

    # 1. Nearby PostGIS ranking orders closest zone first with computed bearing & clearance.
    nearby_resp = await async_client.get(
        "/api/v1/fishing-zones/nearby",
        params={"lat": 12.8500, "lon": 74.8300, "radius_km": 35.0},
    )
    assert nearby_resp.status_code == 200
    items = nearby_resp.json()
    assert len(items) >= 2
    assert items[0]["id"] == str(near_zone.id)
    assert items[0]["name"] == "Near Reef Mackerel FAD"
    assert items[0]["distance_km"] < 4.0
    assert items[0]["safety_clearance"] == "SAFE_TO_FISH"
    assert items[0]["harbour_risk"] == "GO"

    # 2. List endpoint filters cleanly by harbour, zone_type, and species.
    filtered_resp = await async_client.get(
        "/api/v1/fishing-zones",
        params={"harbour_id": str(site.id), "zone_type": "FAD", "species": "mackerel"},
    )
    assert filtered_resp.status_code == 200
    filtered = filtered_resp.json()
    assert len(filtered) == 1
    assert filtered[0]["id"] == str(near_zone.id)

    # 3. Route endpoint computes bearing, 8-knot ETA, and Leaflet polyline waypoints.
    route_resp = await async_client.get(
        f"/api/v1/fishing-zones/{near_zone.id}/route",
        params={"lat": 12.8500, "lon": 74.8300},
    )
    assert route_resp.status_code == 200
    route_data = route_resp.json()
    assert route_data["safety_clearance"] == "SAFE_TO_FISH"
    assert route_data["travel_speed_knots"] == 8.0
    assert route_data["estimated_travel_minutes"] > 0
    assert len(route_data["waypoints"]) == 2
    assert route_data["waypoints"][0] == [12.85, 74.83]


@pytest.mark.asyncio
async def test_fishing_zones_safety_gating_no_go_and_restricted_zone(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    _site, near_zone, far_zone = await _seed_test_harbour_and_zones(
        db_session, risk_level="NO_GO"
    )

    resp = await async_client.get(
        "/api/v1/fishing-zones/nearby",
        params={"lat": 12.8500, "lon": 74.8300, "radius_km": 35.0},
    )
    assert resp.status_code == 200
    items = resp.json()
    by_id = {z["id"]: z for z in items}
    assert by_id[str(near_zone.id)]["safety_clearance"] == "RESTRICTED_NO_GO"
    assert "NO-GO" in (by_id[str(near_zone.id)]["safety_warning"] or "")
    assert by_id[str(far_zone.id)]["safety_clearance"] == "RESTRICTED_NO_GO"

    # Also test restricted zone geofence override even if harbour were GO.
    site_go, near_go, _ = await _seed_test_harbour_and_zones(db_session, risk_level="GO")
    del site_go
    db_session.add(
        RestrictedZone(
            name="Naval Exclusion Box",
            zone_type="DEFENCE",
            authority="Indian Navy",
            geom=WKTElement(
                "MULTIPOLYGON(((74.79 12.83, 74.82 12.83, 74.82 12.87, 74.79 12.87, 74.79 12.83)))",
                srid=4326,
            ),
            is_active=True,
        )
    )
    await db_session.commit()

    route_resp = await async_client.get(
        f"/api/v1/fishing-zones/{near_go.id}/route",
        params={"lat": 12.8500, "lon": 74.8300},
    )
    assert route_resp.status_code == 200
    route_data = route_resp.json()
    assert route_data["safety_clearance"] == "RESTRICTED_NO_GO"
    assert route_data["zone"]["in_restricted_zone"] is True
    assert "Naval Exclusion Box" in (route_data["zone"]["safety_warning"] or "")


@pytest.mark.asyncio
async def test_voice_rag_includes_fishing_zones_and_whatsapp_menu_option_6(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    site, _near_zone, _far_zone = await _seed_test_harbour_and_zones(
        db_session, risk_level="GO"
    )

    rag = VoiceRagAssistantService()
    captured_prompts: list[str] = []

    async def _fake_chat(
        *, system_prompt: str, user_prompt: str, **_kw: Any
    ) -> str:
        del system_prompt
        captured_prompts.append(user_prompt)
        return "ಮಂಗಳೂರಿನ ಹತ್ತಿರ ಮ್ಯಾಕೆರೆಲ್ ಮೀನುಗಾರಿಕೆಗೆ ನಿಯರ್ ರೀಫ್ FAD ಸೂಕ್ತವಾಗಿದೆ."

    monkeypatch.setattr(rag._sarvam, "chat_completion", _fake_chat)
    rag_res = await rag.handle_text_query(
        db_session,
        "Where can I find mackerel near Test Mangaluru Port today?",
        lang="kn",
        site_id=site.id,
        lat=12.8500,
        lon=74.8300,
        with_tts=False,
    )
    assert rag_res.answer
    assert len(captured_prompts) == 1
    assert "Near Reef Mackerel FAD" in captured_prompts[0]
    assert "SAFE_TO_FISH" in captured_prompts[0]

    # WhatsApp Option 6 flow (select language -> reply 6 -> reply location pin)
    store = ConversationStateStore()
    engine = WhatsAppMenuEngine(state_store=store)
    phone = "+919800000806"

    await engine.handle_message(db_session, from_phone=phone, body="hi")
    menu_msg = await engine.handle_message(db_session, from_phone=phone, body="1")
    assert "6. 🐟 Fish Aggregation Zones" in menu_msg

    opt6_prompt = await engine.handle_message(db_session, from_phone=phone, body="6")
    assert "Fish Aggregation Zones" in opt6_prompt
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_FISHING_ZONES

    zones_reply = await engine.handle_message(
        db_session, from_phone=phone, body="", lat=12.8500, lon=74.8300
    )
    assert "Near Reef Mackerel FAD" in zones_reply
    assert "Indian Mackerel" in zones_reply
    assert "SAFE" in zones_reply
