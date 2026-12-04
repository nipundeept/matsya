"""Twilio accepting a message is not delivery: alerts that fail afterwards must not count.

These tests use the real Twilio service, adapter, provider and template catalog.
Only the Twilio network client is replaced.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import AlertLog
from app.safety.models import SosEvent
from app.safety.schemas import SosTriggerIn
from app.safety.service import SosService
from app.services.twilio_service import TwilioMessagingService
from app.users.models import EmergencyContact, OptInStatus, User
from app.users.schemas import EmergencyContactCreateIn
from app.users.service import UserService
from app.whatsapp import flows_safety
from app.whatsapp.client import (
    CompositeMessagingProvider,
    TwilioMessagingAdapter,
    TwilioSmsFallback,
)
from app.whatsapp.state_machine import WhatsAppMenuEngine
from app.whatsapp.state_store import ConversationStateStore
from app.whatsapp.templates import render_template_text


class _Messages:
    """Stands in for `Client.messages`: `create(...)` and `messages(sid).fetch()`."""

    def __init__(self, outcomes: dict[str, list[tuple[str, int | None]]]) -> None:
        self.outcomes = outcomes
        self.created: list[tuple[str, str, str]] = []
        self.events: list[str] = []
        self._by_sid: dict[str, list[tuple[str, int | None]]] = {}

    def create(self, *, from_: str, to: str, body: str, **_: Any) -> SimpleNamespace:
        channel = "wa" if to.startswith("whatsapp:") else "sms"
        sid = f"SM{channel}{len(self.created)}"
        self.created.append((channel, to, body))
        self.events.append("create")
        self._by_sid[sid] = list(self.outcomes.get(channel, [("delivered", None)]))
        return SimpleNamespace(sid=sid)

    def __call__(self, sid: str) -> SimpleNamespace:
        def fetch() -> SimpleNamespace:
            self.events.append("fetch")
            script = self._by_sid[sid]
            status, code = script.pop(0) if len(script) > 1 else script[0]
            if status == "unreadable":
                raise OSError("status lookup failed")
            return SimpleNamespace(status=status, error_code=code)

        return SimpleNamespace(fetch=fetch)


def _provider(
    monkeypatch: pytest.MonkeyPatch, **outcomes: list[tuple[str, int | None]]
) -> tuple[CompositeMessagingProvider, _Messages]:
    settings = SimpleNamespace(
        TWILIO_ACCOUNT_SID="AC_TEST",
        TWILIO_AUTH_TOKEN="test_token",
        TWILIO_SMS_FROM="+12080000000",
        TWILIO_FROM="+12080000000",
        TWILIO_WHATSAPP_FROM="whatsapp:+14150000000",
        TWILIO_SANDBOX_NUMBER=None,
        WHATSAPP_BUSINESS_NUMBER=None,
    )
    messages = _Messages(outcomes)
    client = SimpleNamespace(messages=messages)
    monkeypatch.setattr(TwilioMessagingService, "_build_client", lambda self: client)
    monkeypatch.setattr(TwilioMessagingService, "delivery_timeout_s", 0.2, raising=False)
    monkeypatch.setattr(TwilioMessagingService, "delivery_poll_s", 0.01, raising=False)
    provider = CompositeMessagingProvider(
        TwilioMessagingAdapter(TwilioMessagingService(settings)), TwilioSmsFallback(settings)
    )
    return provider, messages


async def _fisher(db: AsyncSession, tail: str, contacts: int = 1) -> User:
    user = User(phone_number=f"+9197000020{tail}", display_name="Ramesh", language="en")
    db.add(user)
    await db.flush()
    for n in range(contacts):
        db.add(
            EmergencyContact(
                user_id=user.id,
                name=f"Contact {n}",
                phone_number=f"+91970000{3 + n}0{tail}",
                opt_in_status=OptInStatus.ACTIVE.value,
                opted_in_at=datetime.now(UTC),
            )
        )
    await db.commit()
    return user


async def _until_first_send(messages: _Messages) -> None:
    for _ in range(400):
        if messages.created:
            return
        await asyncio.sleep(0.005)
    raise AssertionError("nothing was sent")


async def _sos(db: AsyncSession, user: User, provider: CompositeMessagingProvider) -> int:
    out = await SosService().trigger_sos(
        db, user, SosTriggerIn(lat=12.5, lon=74.5), messaging=provider
    )
    return out.notified_contacts_count


@pytest.mark.asyncio
async def test_failure_after_acceptance_is_not_counted(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _fisher(db_session, "01")
    provider, messages = _provider(
        monkeypatch,
        wa=[("queued", None), ("failed", 63015)],
        sms=[("undelivered", 30044)],
    )

    assert await _sos(db_session, user, provider) == 0
    assert [c[0] for c in messages.created][-1] == "sms"
    logs = list(await db_session.scalars(select(AlertLog).where(AlertLog.user_id == user.id)))
    assert [log.status for log in logs] == ["FAILED"]


@pytest.mark.asyncio
async def test_failed_whatsapp_falls_back_to_sms(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _fisher(db_session, "02")
    provider, messages = _provider(
        monkeypatch, wa=[("failed", 63016)], sms=[("sent", None), ("delivered", None)]
    )

    assert await _sos(db_session, user, provider) == 1
    assert [c[0] for c in messages.created] == ["wa", "sms"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tail", "script"),
    [
        ("03", [("queued", None), ("sent", None), ("delivered", None)]),
        ("04", [("sent", None)]),
        ("05", [("queued", None)]),
        ("06", [("unreadable", None)]),
    ],
)
async def test_message_without_a_failure_counts_and_sends_no_sms(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tail: str,
    script: list[tuple[str, int | None]],
) -> None:
    user = await _fisher(db_session, tail)
    provider, messages = _provider(monkeypatch, wa=script)

    assert await _sos(db_session, user, provider) == 1
    assert [c[0] for c in messages.created] == ["wa"]


@pytest.mark.asyncio
async def test_one_slow_confirmation_does_not_delay_other_contacts(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _fisher(db_session, "07", contacts=3)
    provider, messages = _provider(monkeypatch, wa=[("queued", None)])

    assert await _sos(db_session, user, provider) == 3
    assert messages.events[:3] == ["create", "create", "create"]


@pytest.mark.asyncio
async def test_repeated_yes_while_sos_is_sending_raises_one_sos(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _fisher(db_session, "08")
    provider, messages = _provider(monkeypatch, wa=[("queued", None)])
    store = ConversationStateStore()
    engine = WhatsAppMenuEngine(state_store=store)

    async def say(body: str) -> str:
        return await engine.handle_message(
            db_session, from_phone=user.phone_number, body=body, messaging=provider
        )

    for body in ("hi", "1", "4"):
        await say(body)
    first = asyncio.create_task(say("YES"))
    await _until_first_send(messages)
    # The second reply arrives while the first is still waiting for delivery status.
    # It must not touch the database session or start another SOS.
    second = await say("YES")
    await first

    assert "SOS" in second
    assert len(messages.created) == 1
    count = await db_session.scalar(
        select(func.count()).select_from(SosEvent).where(SosEvent.user_id == user.id)
    )
    assert count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tail", "followup", "sends", "status"),
    [("09", "pin", 2, "ACTIVE"), ("10", "cancel", 2, "CANCELLED")],
)
async def test_pin_or_cancel_sent_mid_send_is_not_lost(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tail: str,
    followup: str,
    sends: int,
    status: str,
) -> None:
    user = await _fisher(db_session, tail)
    provider, messages = _provider(monkeypatch, wa=[("queued", None)])
    engine = WhatsAppMenuEngine(state_store=ConversationStateStore())

    async def say(body: str = "", **pin: float) -> str:
        return await engine.handle_message(
            db_session, from_phone=user.phone_number, body=body, messaging=provider, **pin
        )

    for body in ("hi", "1", "4"):
        await say(body)
    first = asyncio.create_task(say("YES"))
    await _until_first_send(messages)
    if followup == "pin":
        await say(lat=13.25, lon=74.25)
        assert "13.25000,74.25000" in messages.created[-1][2]
    else:
        await say("cancel")
    await first

    assert len(messages.created) == sends
    rows = list(await db_session.scalars(select(SosEvent).where(SosEvent.user_id == user.id)))
    assert [row.status for row in rows] == [status]


@pytest.mark.parametrize(
    ("language", "yes_word", "no_word"),
    [("en", "YES", "NO"), ("hi", "हाँ", "नहीं"), ("kn", "ಹೌದು", "ಇಲ್ಲ")],
)
def test_invite_says_how_to_reply(language: str, yes_word: str, no_word: str) -> None:
    body = render_template_text("emergency_contact_opt_in", language, ["Sita", "Ramesh"])
    for word in (yes_word, no_word, "YES", "NO", "STOP"):
        assert word in body


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tail", "reply", "expected"),
    [
        ("11", "Yes.", "ACTIVE"),
        ("12", "हाँ", "ACTIVE"),
        ("13", "हां।", "ACTIVE"),
        ("14", " ಹೌದು ", "ACTIVE"),
        ("15", "नहीं", "DECLINED"),
        ("16", "ಇಲ್ಲ", "DECLINED"),
        ("17", "no", "DECLINED"),
        ("18", "maybe", "PENDING"),
        ("19", "yes but later", "PENDING"),
    ],
)
async def test_contact_replies_in_their_language(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tail: str,
    reply: str,
    expected: str,
) -> None:
    user = await _fisher(db_session, tail, contacts=0)
    provider, messages = _provider(monkeypatch)
    phone = f"+9197000060{tail}"
    await UserService().add_emergency_contact(
        db_session, user, EmergencyContactCreateIn(name="Sita", phone_number=phone), provider
    )

    handled = await flows_safety.handle_contact_opt_in_reply(db_session, phone, reply, provider)

    contact = await db_session.scalar(
        select(EmergencyContact).where(EmergencyContact.phone_number == phone)
    )
    assert contact.opt_in_status == expected
    assert handled is (expected != "PENDING")
    if expected == "ACTIVE":
        confirmation = messages.created[-1][2]
        assert "STOP" in confirmation
        if reply.strip().startswith("ह"):
            assert "आपातकालीन" in confirmation
        if reply.strip().startswith("ಹ"):
            assert "ತುರ್ತು" in confirmation


@pytest.mark.asyncio
async def test_invite_that_fails_after_acceptance_can_be_resent(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _fisher(db_session, "21", contacts=0)
    data = EmergencyContactCreateIn(name="Sita", phone_number="+919700006021")

    async def add(provider: CompositeMessagingProvider) -> datetime | None:
        await UserService().add_emergency_contact(db_session, user, data, provider)
        contact = await db_session.scalar(
            select(EmergencyContact).where(EmergencyContact.user_id == user.id)
        )
        return contact.opt_in_requested_at

    failing, first = _provider(monkeypatch, wa=[("failed", 63015)])
    assert await add(failing) is None
    assert [c[0] for c in first.created] == ["wa"]

    working, second = _provider(monkeypatch)
    assert await add(working) is not None
    assert len(second.created) == 1
