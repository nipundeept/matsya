"""Tests for safe routing, geofence checks, trip escalation, SOS, and alerts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from geoalchemy2 import WKTElement
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite, StatusCache
from app.alerts.models import AlertEvent, AlertLog, Subscription
from app.core.protocols import SendResult
from app.core.security import create_access_token
from app.safety.models import Helpline, RestrictedZone, SafeLocation, Trip, TripLocationPing
from app.safety.service import TripService
from app.users.models import EmergencyContact, OptInStatus, User


@pytest.mark.asyncio
async def test_restricted_zone_empty_and_populated_geofence(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    empty_resp = await async_client.get(
        "/api/v1/safety/geofence/check", params={"lat": 13.35, "lon": 74.70}
    )
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {
        "in_restricted_zone": False,
        "zones": [],
        "dataset_populated": False,
    }

    db_session.add(
        RestrictedZone(
            name="Karwar Naval Approach",
            zone_type="DEFENCE",
            authority="Indian Navy",
            geom=WKTElement(
                "MULTIPOLYGON(((74.0 14.7, 74.2 14.7, 74.2 14.9, 74.0 14.9, 74.0 14.7)))",
                srid=4326,
            ),
            is_active=True,
        )
    )
    await db_session.commit()

    inside_resp = await async_client.get(
        "/api/v1/safety/geofence/check", params={"lat": 14.80, "lon": 74.10}
    )
    assert inside_resp.status_code == 200
    assert inside_resp.json()["in_restricted_zone"] is True
    assert inside_resp.json()["dataset_populated"] is True


@pytest.mark.asyncio
async def test_safe_route_avoids_no_go_and_uses_geodesic_fallback(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    await db_session.execute(delete(SafeLocation))
    await db_session.execute(delete(Helpline))
    now = datetime.now(UTC)
    no_go_site = LandingSite(
        code="KAR_NOGO_TEST",
        name_en="Rough Cove",
        district="Udupi",
        location=WKTElement("POINT(74.70 13.35)", srid=4326),
        hazard_radius_m=5000.0,
    )
    go_site = LandingSite(
        code="KAR_GO_TEST",
        name_en="Sheltered Bay",
        district="Udupi",
        location=WKTElement("POINT(74.74 13.50)", srid=4326),
        hazard_radius_m=2000.0,
    )
    db_session.add_all([no_go_site, go_site])
    await db_session.flush()

    db_session.add_all(
        [
            StatusCache(
                site_id=no_go_site.id,
                slot_start=now,
                slot_end=now + timedelta(hours=3),
                risk_level="NO_GO",
                reason_codes=["HIGH_WAVE"],
                source="INCOIS_OSF",
                is_official=True,
                last_updated=now,
            ),
            StatusCache(
                site_id=go_site.id,
                slot_start=now,
                slot_end=now + timedelta(hours=3),
                risk_level="GO",
                reason_codes=[],
                source="INCOIS_OSF",
                is_official=True,
                last_updated=now,
            ),
            SafeLocation(
                name_en="Unsafe Harbour",
                location_type="HARBOUR",
                site_id=no_go_site.id,
                geom=WKTElement("POINT(74.70 13.35)", srid=4326),
                is_active=True,
            ),
            SafeLocation(
                name_en="Safe Harbour",
                location_type="HARBOUR",
                site_id=go_site.id,
                geom=WKTElement("POINT(74.74 13.50)", srid=4326),
                is_active=True,
            ),
            Helpline(
                name_en="Coast Guard",
                category="COAST_GUARD",
                phone_number="1554",
                display_order=1,
                is_official=True,
                is_active=True,
            ),
        ]
    )
    await db_session.commit()

    resp = await async_client.post(
        "/api/v1/safety/route", json={"lat": 13.35, "lon": 74.68}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["nearest_safe_location"]["name"] == "Safe Harbour"
    assert data["distance_km"] > 0
    assert data["route_geojson"]["type"] == "LineString"
    assert len(data["helplines"]) == 1
    assert "not marine navigation" in data["disclaimer"]


@pytest.mark.asyncio
async def test_trip_ping_overdue_escalation_and_sos_opt_in_gating(
    db_session: AsyncSession, async_client: AsyncClient, app: FastAPI
) -> None:
    class AcceptingMessaging:
        async def send_template(self, *_args: object) -> SendResult:
            return SendResult(provider="fake", message_id="SMfake")

    app.state.messaging = AcceptingMessaging()
    user = User(phone_number="+919876543210", display_name="Ramesh", language="kn")
    db_session.add(user)
    await db_session.flush()

    active_contact = EmergencyContact(
        user_id=user.id,
        name="Sita",
        phone_number="+919876543211",
        opt_in_status=OptInStatus.ACTIVE.value,
        opted_in_at=datetime.now(UTC),
    )
    pending_contact = EmergencyContact(
        user_id=user.id,
        name="Pending Friend",
        phone_number="+919876543212",
        opt_in_status=OptInStatus.PENDING.value,
    )
    db_session.add_all([active_contact, pending_contact])
    await db_session.commit()

    token = create_access_token(user.id)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start trip and record GPS ping via API.
    expected_return = datetime.now(UTC) - timedelta(hours=1)
    trip_resp = await async_client.post(
        "/api/v1/safety/trips",
        json={"expected_return_at": expected_return.isoformat(), "crew_count": 3},
        headers=headers,
    )
    assert trip_resp.status_code == 201
    trip_id = trip_resp.json()["id"]

    ping_resp = await async_client.post(
        f"/api/v1/safety/trips/{trip_id}/pings",
        json={"lat": 13.35, "lon": 74.70, "speed_knots": 6.5, "heading_deg": 90.0},
        headers=headers,
    )
    assert ping_resp.status_code == 201
    pings = list(
        await db_session.scalars(
            select(TripLocationPing).where(TripLocationPing.trip_id == trip_id)
        )
    )
    assert len(pings) == 1

    # 2. Overdue stage 1 (reminder) -> stage 2 (escalation to ACTIVE contacts only).
    svc = TripService()
    stage1 = await svc.process_overdue_trips(
        db_session, now=datetime.now(UTC), grace_minutes=30, escalation_delay_minutes=30
    )
    assert len(stage1.reminded_trip_ids) == 1
    assert len(stage1.escalated_trip_ids) == 0

    stage2 = await svc.process_overdue_trips(
        db_session,
        now=datetime.now(UTC) + timedelta(minutes=40),
        grace_minutes=30,
        escalation_delay_minutes=30,
    )
    assert len(stage2.escalated_trip_ids) == 1

    trip_row = await db_session.get(Trip, trip_id)
    assert trip_row is not None and trip_row.status == "ESCALATED"

    # 3. Trigger SOS -> only ACTIVE contact receives AlertLog entry.
    sos_resp = await async_client.post(
        "/api/v1/safety/sos",
        json={"lat": 13.36, "lon": 74.69, "note": "Engine failure"},
        headers=headers,
    )
    assert sos_resp.status_code == 201
    sos_data = sos_resp.json()
    assert sos_data["notified_contacts_count"] == 1
    assert "EPIRB" in sos_data["disclaimer"]

    logs = list(
        await db_session.scalars(select(AlertLog).where(AlertLog.user_id == user.id))
    )
    assert all(log.emergency_contact_id == active_contact.id for log in logs)

    # Cancel SOS.
    cancel_resp = await async_client.post(
        f"/api/v1/safety/sos/{sos_data['id']}/cancel", headers=headers
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_subscription_upsert_and_alert_event_lifecycle(
    db_session: AsyncSession, async_client: AsyncClient
) -> None:
    user = User(phone_number="+919876543220", display_name="Kavya", language="en")
    site = LandingSite(
        code="KAR_HONNAVAR_SUB",
        name_en="Honnavar",
        district="Uttara Kannada",
        location=WKTElement("POINT(74.44 14.28)", srid=4326),
    )
    db_session.add_all([user, site])
    await db_session.commit()

    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}
    sub1 = await async_client.post(
        "/api/v1/subscriptions",
        json={
            "site_id": str(site.id),
            "channel": "WHATSAPP",
            "preferred_send_time_ist": "06:00:00",
        },
        headers=headers,
    )
    assert sub1.status_code == 201
    sub2 = await async_client.post(
        "/api/v1/subscriptions",
        json={
            "site_id": str(site.id),
            "channel": "WHATSAPP",
            "preferred_send_time_ist": "06:30:00",
        },
        headers=headers,
    )
    assert sub2.status_code == 201
    assert sub1.json()["id"] == sub2.json()["id"]
    assert sub2.json()["preferred_send_time_ist"] == "06:30:00"

    active_subs = list(
        await db_session.scalars(
            select(Subscription).where(
                Subscription.user_id == user.id,
                Subscription.is_active.is_(True),
            )
        )
    )
    assert len(active_subs) == 1

    ev_resp = await async_client.post(
        "/api/v1/alerts/events",
        json={"site_id": str(site.id), "alert_type": "SEVERE_WEATHER", "severity": "HIGH"},
        headers=headers,
    )
    assert ev_resp.status_code == 201
    ev_id = ev_resp.json()["id"]

    ack_resp = await async_client.patch(
        f"/api/v1/alerts/events/{ev_id}",
        json={"status": "ACKNOWLEDGED"},
        headers=headers,
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "ACKNOWLEDGED"

    res_resp = await async_client.patch(
        f"/api/v1/alerts/events/{ev_id}",
        json={"status": "RESOLVED"},
        headers=headers,
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "RESOLVED"
    ev_row = await db_session.get(AlertEvent, ev_id)
    assert ev_row is not None and ev_row.resolved_at is not None
