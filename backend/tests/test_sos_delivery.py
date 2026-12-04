"""SOS must only report contacts that an alert was really handed over for.

These tests use the real messaging provider and the real template catalog; only the
Twilio network client is replaced, so a missing or mismatched template fails here.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import AlertLog
from app.core.protocols import SendResult
from app.core.security import create_access_token
from app.safety.models import SosEvent
from app.safety.schemas import SosTriggerIn
from app.safety.service import SosService
from app.users.models import EmergencyContact, OptInStatus, User
from app.whatsapp.client import CompositeMessagingProvider, TwilioMessagingAdapter
from app.whatsapp.state_machine import WhatsAppMenuEngine
from app.whatsapp.state_store import MENU_STATE_SOS_ACTIVE, ConversationStateStore


class FakeTwilio:
    """Records outbound alerts. `mode` is "ok", "fail" or "dry" (Twilio not configured)."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.sent: list[tuple[str, str]] = []

    async def send_alert(self, to: str, body: str, channel: str = "both") -> dict[str, Any]:
        if self.mode == "fail":
            raise RuntimeError("twilio down")
        if self.mode == "dry":
            return {"sid": "dry-run-wa-0000"}
        self.sent.append((to, body))
        return {"sid": "SMfake"}

    async def find_delivery_failure(self, sid: str) -> str | None:
        return None


class FailingSms:
    async def send_sms(self, to: str, body: str) -> SendResult:
        return SendResult(provider="fake_sms", accepted=False, error="down")


def _provider(twilio: FakeTwilio) -> CompositeMessagingProvider:
    return CompositeMessagingProvider(TwilioMessagingAdapter(twilio), FailingSms())


async def _fisher_with_contact(
    db: AsyncSession, phone: str, contact_phone: str, language: str = "en"
) -> User:
    user = User(phone_number=phone, display_name="Ramesh", language=language)
    db.add(user)
    await db.flush()
    db.add(
        EmergencyContact(
            user_id=user.id,
            name="Sita",
            phone_number=contact_phone,
            opt_in_status=OptInStatus.ACTIVE.value,
            opted_in_at=datetime.now(UTC),
        )
    )
    await db.commit()
    return user


async def _log_statuses(db: AsyncSession, user: User) -> list[str]:
    rows = await db.scalars(select(AlertLog).where(AlertLog.user_id == user.id))
    return [row.status for row in rows]


@pytest.mark.asyncio
@pytest.mark.parametrize(("language", "phone_tail"), [("en", "01"), ("hi", "02"), ("kn", "03")])
async def test_sos_and_cancel_reach_contact(
    db_session: AsyncSession, language: str, phone_tail: str
) -> None:
    contact = f"+9197000001{phone_tail}"
    user = await _fisher_with_contact(db_session, f"+9197000000{phone_tail}", contact, language)
    twilio = FakeTwilio()

    out = await SosService().trigger_sos(
        db_session, user, SosTriggerIn(lat=12.5, lon=74.5), messaging=_provider(twilio)
    )

    assert out.notified_contacts_count == 1
    assert twilio.sent[0][0] == contact
    assert "Ramesh" in twilio.sent[0][1]
    assert "12.50000,74.50000" in twilio.sent[0][1]
    assert "1554" in twilio.sent[0][1]

    cancelled = await SosService().cancel_sos(
        db_session, user, out.id, messaging=_provider(twilio)
    )

    assert cancelled.status == "CANCELLED"
    assert cancelled.cancel_notified_contacts_count == 1
    assert len(twilio.sent) == 2
    assert "Ramesh" in twilio.sent[1][1]


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "phone_tail"), [("fail", "11"), ("dry", "12"), ("none", "13")])
async def test_sos_does_not_claim_undelivered_alerts(
    db_session: AsyncSession, mode: str, phone_tail: str
) -> None:
    user = await _fisher_with_contact(
        db_session, f"+9197000000{phone_tail}", f"+9197000001{phone_tail}"
    )
    messaging = None if mode == "none" else _provider(FakeTwilio(mode))

    out = await SosService().trigger_sos(
        db_session, user, SosTriggerIn(lat=12.5, lon=74.5), messaging=messaging
    )

    assert out.status == "ACTIVE"
    assert out.notified_contacts_count == 0
    assert await _log_statuses(db_session, user) == ["FAILED"]

    cancelled = await SosService().cancel_sos(db_session, user, out.id, messaging=messaging)

    assert cancelled.status == "CANCELLED"
    assert cancelled.cancel_notified_contacts_count == 0


@pytest.mark.asyncio
async def test_sos_without_location_never_invents_one(
    db_session: AsyncSession, async_client: AsyncClient, app: FastAPI
) -> None:
    user = await _fisher_with_contact(db_session, "+919700000021", "+919700000121")
    twilio = FakeTwilio()
    app.state.messaging = _provider(twilio)
    headers = {"Authorization": f"Bearer {create_access_token(user.id)}"}

    resp = await async_client.post("/api/v1/safety/sos", json={}, headers=headers)

    assert resp.status_code == 201
    assert resp.json()["lat"] is None
    assert resp.json()["lon"] is None
    assert resp.json()["notified_contacts_count"] == 1
    assert "unknown" in twilio.sent[0][1].lower()
    assert "maps.google" not in twilio.sent[0][1]
    stored = await db_session.scalar(
        select(func.ST_AsText(SosEvent.location)).where(SosEvent.user_id == user.id)
    )
    assert stored is None

    half = await async_client.post("/api/v1/safety/sos", json={"lat": 12.5}, headers=headers)
    assert half.status_code == 422


@pytest.mark.asyncio
async def test_whatsapp_sos_without_pin_then_pin_sends_location(db_session: AsyncSession) -> None:
    phone = "+919700000031"
    await _fisher_with_contact(db_session, phone, "+919700000131")
    twilio = FakeTwilio()
    messaging = _provider(twilio)
    store = ConversationStateStore()
    engine = WhatsAppMenuEngine(state_store=store)

    async def say(**kwargs: Any) -> str:
        return await engine.handle_message(
            db_session, from_phone=phone, messaging=messaging, **kwargs
        )

    await say(body="hi")
    await say(body="1")
    await say(body="4")
    reply = await say(body="YES")

    assert "unknown" in twilio.sent[0][1].lower()
    assert "12.85" not in twilio.sent[0][1] + reply
    assert "Location pin" in reply
    state = await store.get(phone)
    assert state is not None and state.state == MENU_STATE_SOS_ACTIVE

    pinned = await say(body="", lat=13.25, lon=74.25)

    assert len(twilio.sent) == 2
    assert "13.25000,74.25000" in twilio.sent[1][1]
    assert "13.2500" in pinned


@pytest.mark.asyncio
async def test_whatsapp_sos_says_when_nobody_was_reached(db_session: AsyncSession) -> None:
    phone = "+919700000041"
    await _fisher_with_contact(db_session, phone, "+919700000141")
    messaging = _provider(FakeTwilio("fail"))
    engine = WhatsAppMenuEngine(state_store=ConversationStateStore())

    for body in ("hi", "1", "4"):
        await engine.handle_message(db_session, from_phone=phone, body=body, messaging=messaging)
    reply = await engine.handle_message(
        db_session, from_phone=phone, body="YES", messaging=messaging
    )

    assert "NOT" in reply and "1554" in reply
    assert "ACTIVATED" not in reply
