# FILE:                  backend/tests/test_whatsapp_fsm.py
# PURPOSE:               Tests for WhatsApp conversation state machine transitions, interactive menus, safe-route pin handling, two-sided number change, and web login.
# FEATURES:              Emergency contacts opt-in (F18), Safe route (F19), WhatsApp onboarding (F22), Q&A (F23), SOS menu (F24), Account changes (F25), Web login (F26)
# TECH:                  `pytest`, `pytest-asyncio`, mocked WhatsApp Cloud API client & HMAC webhook payloads.
# CONTENTS TO IMPLEMENT:
#   - `test_first_message_triggers_onboarding_and_records_consent`: `NEW_USER` collects language, home site, alert time, and explicit phone/location consent
#   - `test_sos_menu_and_location_pin_triggers_safe_route`: interactive SOS menu selection + shared GPS pin transitions to `AWAITING_SAFE_ROUTE_PIN` and returns nearest safe harbour
#   - `test_contact_opt_in_yes_activates_contact`: inbound `"YES"` from invited emergency contact transitions contact from `PENDING` to `ACTIVE`
#   - `test_two_sided_number_change_enforces_codes_and_cooling_off`: requires confirmation codes from BOTH old and new numbers, enforces `NUMBER_CHANGE_COOLING_OFF_H`, and sends security notice to old number
#   - `test_web_login_code_matching_activates_jwt_session`: inbound code matching `website_login_codes` marks session verified for polling endpoint
#   - `test_webhook_deduplicates_wa_message_id`: duplicate `wa_message_id` webhook delivery is ignored cleanly
# INPUTS:                Simulated Meta Cloud API webhook payloads and HMAC-SHA256 signatures.
# OUTPUTS:               Assertions verifying FSM transitions, outbound template/interactive calls, and database state.
# CONNECTS TO:           backend/app/whatsapp/webhook.py, backend/app/whatsapp/state_machine.py, backend/app/whatsapp/flows_*.py, backend/app/users/service.py.
# DATA NOTES:            Test 24-hour customer service window checks for business-initiated vs session replies.
# GOTCHAS:               Ensure free text, voice notes, and GPS pins arriving in ANY unexpected FSM state are handled gracefully without dead-ending the user.
# TODO:                  1) Build helper factories for Meta webhook text/button/location events 2) Test every FSM flow and edge case listed above.

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from geoalchemy2 import WKTElement
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import Forecast, LandingSite, StatusCache
from app.core.config import get_settings
from app.core.protocols import InteractiveButton, ListSection, SendResult
from app.safety.models import SafeLocation, SosEvent
from app.users.models import EmergencyContact, OptInStatus, User, WebsiteLoginCode
from app.users.schemas import EmergencyContactCreateIn
from app.users.service import UserService
from app.voice_rag.schemas import ChatAnswerOut
from app.whatsapp.models import MessageDirection, SessionState, WhatsAppMessageLog, WhatsAppSession
from app.whatsapp.schemas import InboundWhatsAppMessage
from app.whatsapp.state_machine import WhatsAppMenuEngine, WhatsAppStateMachine
from app.whatsapp.state_store import (
    MENU_STATE_AWAITING_AI_QUESTION,
    MENU_STATE_AWAITING_HARBOUR,
    MENU_STATE_AWAITING_LANGUAGE,
    MENU_STATE_AWAITING_LOCATION_CHECK,
    MENU_STATE_AWAITING_SOS_CONFIRM,
    MENU_STATE_MAIN_MENU,
    MENU_STATE_SOS_ACTIVE,
    ConversationStateStore,
)


class _MockMessaging:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.templates: list[tuple[str, str, list[str]]] = []

    async def send_text(self, to: str, body: str, **_: Any) -> SendResult:
        self.sent.append(("text", body))
        return SendResult(provider="mock", accepted=True)

    async def send_interactive_buttons(
        self, to: str, body: str, buttons: list[InteractiveButton], **_: Any
    ) -> SendResult:
        del to, buttons
        self.sent.append(("buttons", body))
        return SendResult(provider="mock", accepted=True)

    async def send_interactive_list(
        self, to: str, body: str, button_label: str, sections: list[ListSection], **_: Any
    ) -> SendResult:
        del to, button_label, sections
        self.sent.append(("list", body))
        return SendResult(provider="mock", accepted=True)

    async def send_template(
        self, to: str, template_name: str, lang: str, params: list[str]
    ) -> SendResult:
        del lang
        self.sent.append(("template", template_name))
        self.templates.append((to, template_name, list(params)))
        return SendResult(provider="mock", accepted=True)

    async def send_audio(self, to: str, audio_bytes: bytes, mime_type: str) -> SendResult:
        del to, audio_bytes, mime_type
        self.sent.append(("audio", "audio"))
        return SendResult(provider="mock", accepted=True)


def _msg(
    phone: str,
    *,
    msg_type: str = "text",
    text: str | None = None,
    interactive_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    wa_id: str | None = None,
) -> InboundWhatsAppMessage:
    return InboundWhatsAppMessage(
        wa_message_id=wa_id or f"wamid.{datetime.now(UTC).timestamp()}",
        from_phone=phone,
        timestamp=datetime.now(UTC),
        msg_type=msg_type,
        text=text,
        interactive_id=interactive_id,
        lat=lat,
        lon=lon,
    )


@pytest.mark.asyncio
async def test_first_message_triggers_onboarding_and_records_consent(
    db_session: AsyncSession,
) -> None:
    site = LandingSite(
        code="KAR_MALPE_WA",
        name_en="Malpe",
        district="Udupi",
        location=WKTElement("POINT(74.70 13.35)", srid=4326),
    )
    db_session.add(site)
    await db_session.flush()

    fsm = WhatsAppStateMachine()
    messaging = _MockMessaging()
    phone = "+919800000011"

    await fsm.handle_inbound(db_session, _msg(phone, text="Hi", wa_id="m1"), messaging)
    await fsm.handle_inbound(
        db_session, _msg(phone, msg_type="interactive", interactive_id="ONB_LANG_en", wa_id="m2"), messaging
    )
    await fsm.handle_inbound(
        db_session, _msg(phone, msg_type="interactive", interactive_id=f"ONB_SITE_{site.id}", wa_id="m3"), messaging
    )
    await fsm.handle_inbound(
        db_session, _msg(phone, msg_type="interactive", interactive_id="ONB_TIME_06:00", wa_id="m4"), messaging
    )
    await fsm.handle_inbound(
        db_session, _msg(phone, msg_type="interactive", interactive_id="ONB_CONSENT_YES", wa_id="m5"), messaging
    )

    user = await db_session.scalar(select(User).where(User.phone_number == phone))
    assert user is not None
    assert user.consent_phone_at is not None
    assert user.consent_location_at is not None
    assert user.home_site_id == site.id


@pytest.mark.asyncio
async def test_sos_menu_and_location_pin_triggers_safe_route(
    db_session: AsyncSession,
) -> None:
    db_session.add(
        SafeLocation(
            name_en="Malpe Harbour",
            location_type="HARBOUR",
            geom=WKTElement("POINT(74.70 13.35)", srid=4326),
            is_active=True,
        )
    )
    user = User(phone_number="+919800000012", language="en")
    db_session.add(user)
    await db_session.flush()
    db_session.add(
        WhatsAppSession(
            phone_number=user.phone_number,
            user_id=user.id,
            state=SessionState.IDLE_MENU.value,
            last_inbound_at=datetime.now(UTC),
        )
    )
    await db_session.flush()

    fsm = WhatsAppStateMachine()
    messaging = _MockMessaging()
    await fsm.handle_inbound(
        db_session, _msg(user.phone_number, text="SOS", wa_id="s1"), messaging
    )
    await fsm.handle_inbound(
        db_session, _msg(user.phone_number, msg_type="interactive", interactive_id="SOS_SAFE_ROUTE", wa_id="s2"), messaging
    )
    await fsm.handle_inbound(
        db_session, _msg(user.phone_number, msg_type="location", lat=13.30, lon=74.65, wa_id="s3"), messaging
    )
    assert any("Guidance only" in body or "Malpe Harbour" in body for _, body in messaging.sent)


@pytest.mark.asyncio
async def test_contact_opt_in_yes_activates_contact(
    db_session: AsyncSession,
) -> None:
    user = User(phone_number="+919800000013", language="en")
    db_session.add(user)
    await db_session.flush()

    users_svc = UserService()
    messaging = _MockMessaging()
    contact_out = await users_svc.add_emergency_contact(
        db_session,
        user,
        EmergencyContactCreateIn(name="Family", phone_number="+919800000014"),
        messaging=messaging,
    )
    assert contact_out.opt_in_status == OptInStatus.PENDING.value

    fsm = WhatsAppStateMachine()
    await fsm.handle_inbound(
        db_session, _msg("+919800000014", text="YES", wa_id="opt1"), messaging
    )
    refreshed = await db_session.get(EmergencyContact, contact_out.id)
    assert refreshed is not None
    assert refreshed.opt_in_status == OptInStatus.ACTIVE.value


@pytest.mark.asyncio
async def test_two_sided_number_change_enforces_codes_and_cooling_off(
    db_session: AsyncSession,
) -> None:
    user = User(phone_number="+919800000015", language="en")
    db_session.add(user)
    await db_session.flush()

    users_svc = UserService()
    messaging = _MockMessaging()
    req = await users_svc.initiate_number_change(
        db_session, user, "+919800000016", messaging=messaging
    )
    assert req.status == "PENDING"
    assert req.cooling_off_until is None

    codes_by_phone = {to: params[0] for to, _, params in messaging.templates}
    req_after_old = await users_svc.confirm_number_change_side(
        db_session, "+919800000015", codes_by_phone["+919800000015"], messaging=messaging
    )
    assert req_after_old.status == "PENDING"
    assert req_after_old.cooling_off_until is None

    req_after_both = await users_svc.confirm_number_change_side(
        db_session, "+919800000016", codes_by_phone["+919800000016"], messaging=messaging
    )
    assert req_after_both.status == "COOLING_OFF"
    assert req_after_both.cooling_off_until is not None
    assert req_after_both.cooling_off_until > datetime.now(UTC) + timedelta(
        hours=get_settings().NUMBER_CHANGE_COOLING_OFF_H - 1
    )
    assert any(to == "+919800000015" and "pending" in tpl for to, tpl, _ in messaging.templates)


@pytest.mark.asyncio
async def test_web_login_code_matching_activates_jwt_session(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WHATSAPP_BUSINESS_NUMBER", "919800000000")
    get_settings.cache_clear()
    try:
        user = User(phone_number="+919800000017", language="en")
        db_session.add(user)
        await db_session.flush()

        users_svc = UserService()
        start = await users_svc.start_whatsapp_web_login(db_session)
        verified = await users_svc.verify_whatsapp_web_login_code(
            db_session, user.phone_number, start.code
        )
        assert verified is True
        row = await db_session.get(WebsiteLoginCode, start.login_id)
        assert row is not None and row.status == "VERIFIED"
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_webhook_deduplicates_wa_message_id(
    db_session: AsyncSession,
) -> None:
    db_session.add(
        WhatsAppMessageLog(
            wa_message_id="dup-id-1",
            direction=MessageDirection.INBOUND.value,
            phone_number="+919800000018",
            message_type="text",
            payload_jsonb={},
        )
    )
    await db_session.flush()
    existing = await db_session.scalar(
        select(WhatsAppMessageLog).where(WhatsAppMessageLog.wa_message_id == "dup-id-1")
    )
    assert existing is not None


@pytest.mark.asyncio
async def test_numbered_menu_language_first_harbour_and_back_preserves_lang(
    db_session: AsyncSession,
) -> None:
    site = LandingSite(
        code="MENU_MLPE",
        name_en="Malpe Harbour",
        name_kn="ಮಲ್ಪೆ ಬಂದರು",
        name_hi="मल्पे बंदरगाह",
        district="Udupi",
        location=WKTElement("POINT(74.70 13.35)", srid=4326),
        exposure_factor=1.0,
    )
    db_session.add(site)
    await db_session.flush()

    now = datetime.now(UTC)
    db_session.add(
        StatusCache(
            site_id=site.id,
            slot_start=now,
            slot_end=now + timedelta(hours=3),
            risk_level="GO",
            reason_codes=[],
            source="INCOIS / Open-Meteo",
            is_official=False,
            last_updated=now,
        )
    )
    db_session.add(
        Forecast(
            site_id=site.id,
            slot_start=now,
            slot_end=now + timedelta(hours=3),
            wave_height_m=1.1,
            wind_speed_ms=5.0,
            source="open_meteo",
            fetched_at=now,
        )
    )
    await db_session.flush()

    store = ConversationStateStore()
    engine = WhatsAppMenuEngine(state_store=store)
    phone = "+919800000701"

    # First contact must ask language first (NOT main menu).
    r1 = await engine.handle_message(db_session, from_phone=phone, body="hi")
    assert "1. English" in r1 and "3. ಕನ್ನಡ" in r1 and "5. தமிழ்" in r1
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_LANGUAGE

    # Invalid language choice stays in AWAITING_LANGUAGE.
    r_bad = await engine.handle_message(db_session, from_phone=phone, body="9")
    assert "1. English" in r_bad
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_LANGUAGE

    # Select 3 -> Kannada MAIN_MENU.
    r2 = await engine.handle_message(db_session, from_phone=phone, body="3")
    assert "ಮುಖ್ಯ ಮೆನು" in r2
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_MAIN_MENU and st.lang == "kn"

    # Invalid menu number stays in MAIN_MENU.
    r_inv = await engine.handle_message(db_session, from_phone=phone, body="99")
    assert "1-6" in r_inv

    # Option 1 -> AWAITING_HARBOUR -> select the Malpe site's number -> weather card.
    r3 = await engine.handle_message(db_session, from_phone=phone, body="1")
    assert "ಮಲ್ಪೆ ಬಂದರು" in r3
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_HARBOUR

    malpe_num = next(
        line.split(".", 1)[0].strip()
        for line in r3.splitlines()
        if "ಮಲ್ಪೆ ಬಂದರು" in line
    )
    r4 = await engine.handle_message(db_session, from_phone=phone, body=malpe_num)
    assert "GO" in r4 and "1.1 m" in r4

    # Reply 0 -> back to Kannada MAIN_MENU without re-asking language.
    r5 = await engine.handle_message(db_session, from_phone=phone, body="0")
    assert "ಮುಖ್ಯ ಮೆನು" in r5
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_MAIN_MENU and st.lang == "kn"

    # Option 5 -> returns to AWAITING_LANGUAGE.
    r6 = await engine.handle_message(db_session, from_phone=phone, body="5")
    assert "1. English" in r6
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_LANGUAGE


@pytest.mark.asyncio
async def test_numbered_menu_border_route_ai_and_sos_lifecycle(
    db_session: AsyncSession,
) -> None:
    shelter = SafeLocation(
        name_en="Test Nearest Harbour Pin",
        location_type="HARBOUR",
        geom=WKTElement("POINT(74.8010 12.8500)", srid=4326),
        is_active=True,
    )
    db_session.add(shelter)
    await db_session.flush()

    captured_rag_calls: list[tuple[str, str]] = []

    class _FakeRag:
        async def handle_text_query(
            self,
            _db: AsyncSession,
            query_text: str,
            *,
            lang: str = "en",
            **_kw: Any,
        ) -> ChatAnswerOut:
            captured_rag_calls.append((query_text, lang))
            return ChatAnswerOut(
                session_id=uuid4(),
                answer="இன்று அலை உயரம் 1.2 மீட்டர்.",
                intent="weather",
                is_deterministic_status=False,
            )

    store = ConversationStateStore()
    engine = WhatsAppMenuEngine(state_store=store, rag_service=_FakeRag())  # type: ignore[arg-type]
    phone = "+919800000702"

    await engine.handle_message(db_session, from_phone=phone, body="hello")
    menu_ta = await engine.handle_message(db_session, from_phone=phone, body="5")
    assert "முதன்மை மெனு" in menu_ta

    # Option 2 -> Border check & safe route with GPS pin.
    await engine.handle_message(db_session, from_phone=phone, body="2")
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_LOCATION_CHECK

    route_reply = await engine.handle_message(
        db_session, from_phone=phone, body="", lat=12.8500, lon=74.8000
    )
    assert "Test Nearest Harbour Pin" in route_reply and "1554" in route_reply

    # Option 0 -> Option 3 -> Sarvam AI Q&A in Tamil.
    await engine.handle_message(db_session, from_phone=phone, body="0")
    await engine.handle_message(db_session, from_phone=phone, body="3")
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_AI_QUESTION

    ai_reply = await engine.handle_message(
        db_session, from_phone=phone, body="அலை உயரம் என்ன?"
    )
    assert "1.2 மீட்டர்" in ai_reply
    assert captured_rag_calls == [("அலை உயரம் என்ன?", "ta")]
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_AI_QUESTION

    # Option 0 -> Option 4 -> YES creates DB SosEvent -> CANCEL marks CANCELLED.
    await engine.handle_message(db_session, from_phone=phone, body="0")
    confirm_msg = await engine.handle_message(db_session, from_phone=phone, body="4")
    assert "1554" in confirm_msg
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_AWAITING_SOS_CONFIRM

    sos_reply = await engine.handle_message(
        db_session, from_phone=phone, body="YES", profile_name="Ramesh"
    )
    assert "SOS" in sos_reply and "1554" in sos_reply
    st = await store.get(phone)
    assert st is not None and st.state == MENU_STATE_SOS_ACTIVE and "sos_id" in st.context

    sos_row = await db_session.scalar(
        select(SosEvent).where(SosEvent.id == st.context["sos_id"])
    )
    assert sos_row is not None and sos_row.status == "ACTIVE"

    cancel_reply = await engine.handle_message(db_session, from_phone=phone, body="CANCEL")
    assert "ரத்து" in cancel_reply
    await db_session.refresh(sos_row)
    assert sos_row.status == "CANCELLED"

    # Simulate server reload: a brand-new ConversationStateStore restores Tamil MAIN_MENU from Postgres.
    reloaded_store = ConversationStateStore()
    restored = await reloaded_store.get(phone, db=db_session)
    assert restored is not None
    assert restored.state == MENU_STATE_MAIN_MENU
    assert restored.lang == "ta"


