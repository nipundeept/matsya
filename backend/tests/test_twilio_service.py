"""Unit tests for TwilioMessagingService, TwilioMessagingAdapter, and Twilio webhook."""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from twilio.base.exceptions import TwilioRestException

from app.services.twilio_service import (
    TwilioMessagingService,
    normalize_e164,
    send_whatsapp_message,
    send_whatsapp_with_status,
    to_whatsapp_address,
)
from app.whatsapp.client import TwilioMessagingAdapter


def _twilio_settings(
    *,
    sid: str | None = "AC_TEST_SID",
    token: str | None = "test_auth_token",
    sms_from: str | None = "+12082959266",
    wa_from: str | None = "whatsapp:+14155238886",
) -> SimpleNamespace:
    return SimpleNamespace(
        TWILIO_ACCOUNT_SID=sid,
        TWILIO_AUTH_TOKEN=token,
        TWILIO_SMS_FROM=sms_from,
        TWILIO_WHATSAPP_FROM=wa_from,
        TWILIO_SANDBOX_NUMBER="whatsapp:+14155238886",
        TWILIO_FROM=sms_from,
        WHATSAPP_BUSINESS_NUMBER="+919800000000",
    )


def test_e164_and_whatsapp_normalization() -> None:
    assert normalize_e164("9876543210") == "+919876543210"
    assert normalize_e164("whatsapp:+91 98765-43210") == "+919876543210"
    assert normalize_e164("whatsapp:whatsapp:+918867767385") == "+918867767385"
    assert to_whatsapp_address("9876543210") == "whatsapp:+919876543210"
    assert to_whatsapp_address("whatsapp:whatsapp:+918867767385") == "whatsapp:+918867767385"


@pytest.mark.asyncio
async def test_twilio_dry_run_when_unconfigured() -> None:
    svc = TwilioMessagingService(_twilio_settings(sid=None, token=None))
    sms_sid = await svc.send_sms("9876543210", "Sea warning")
    wa_sid = await svc.send_whatsapp("9876543210", "Sea warning")
    assert sms_sid.startswith("dry-run-sms-")
    assert wa_sid.startswith("dry-run-wa-")


@pytest.mark.asyncio
async def test_twilio_send_sms_and_whatsapp_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TwilioMessagingService(_twilio_settings())
    fake_client = MagicMock()
    fake_client.messages.create.side_effect = [
        SimpleNamespace(sid="SM_SMS_001"),
        SimpleNamespace(sid="SM_WA_001"),
    ]
    monkeypatch.setattr(svc, "_build_client", lambda: fake_client)

    sms_sid = await svc.send_sms("9876543210", "High waves alert")
    assert sms_sid == "SM_SMS_001"
    sms_call = fake_client.messages.create.call_args_list[0].kwargs
    assert sms_call["from_"] == "+12082959266"
    assert sms_call["to"] == "+919876543210"

    wa_sid = await svc.send_whatsapp("9876543210", "High waves alert")
    assert wa_sid == "SM_WA_001"
    wa_call = fake_client.messages.create.call_args_list[1].kwargs
    assert wa_call["from_"] == "whatsapp:+14155238886"
    assert wa_call["to"] == "whatsapp:+919876543210"


@pytest.mark.asyncio
async def test_twilio_send_alert_falls_back_to_sms(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TwilioMessagingService(_twilio_settings())
    fake_client = MagicMock()
    fake_client.messages.create.side_effect = [
        TwilioRestException(status=400, uri="/Messages", msg="WhatsApp sandbox error"),
        SimpleNamespace(sid="SM_FALLBACK_SMS"),
    ]
    monkeypatch.setattr(svc, "_build_client", lambda: fake_client)

    res = await svc.send_alert("9876543210", "SOS Distress!", channel="both")
    assert res["channel"] == "sms"
    assert res["sid"] == "SM_FALLBACK_SMS"
    assert res["fallback_used"] is True


@pytest.mark.asyncio
async def test_twilio_adapter_send_text_and_template(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = TwilioMessagingService(_twilio_settings(sid=None, token=None))
    adapter = TwilioMessagingAdapter(svc)
    res = await adapter.send_text("+919876543210", "Welcome to Matsya")
    assert res.accepted is True
    assert res.provider == "twilio"


@pytest.mark.asyncio
async def test_twilio_webhook_form_payload(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.whatsapp import webhook as webhook_mod

    @asynccontextmanager
    async def _use_test_db():  # type: ignore[no-untyped-def]
        yield db_session

    monkeypatch.setattr(webhook_mod, "async_session_factory", _use_test_db)
    monkeypatch.setattr(webhook_mod, "_validate_twilio_signature", lambda *_a: True)
    monkeypatch.setattr(webhook_mod, "send_whatsapp_message", lambda *_a, **_kw: "SM_OUT_1")
    # Attach webhook router if not already on test app
    if not any(getattr(r, "path", "") == "/webhooks/whatsapp" for r in async_client._transport.app.routes):  # type: ignore[attr-defined]
        async_client._transport.app.include_router(webhook_mod.router)  # type: ignore[attr-defined]

    resp = await async_client.post(
        "/webhooks/whatsapp",
        data={
            "MessageSid": "SM_TWILIO_INBOUND_1",
            "From": "whatsapp:+919876543219",
            "To": "whatsapp:+14155238886",
            "Body": "Hi",
        },
    )
    assert resp.status_code == 200
    assert "<Response></Response>" in resp.text


@pytest.mark.asyncio
async def test_whatsapp_auth_no_429_and_dev_verify_returns_jwt(
    async_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def _raise_twilio_429(*_args: object, **_kwargs: object) -> None:
        raise TwilioRestException(status=429, uri="/Messages", msg="Daily message limit reached")

    monkeypatch.setattr(TwilioMessagingService, "send_whatsapp", _raise_twilio_429)

    for idx in range(7):
        start_resp = await async_client.post(
            "/api/v1/auth/whatsapp/start",
            json={"phone": f"+91980000010{idx}"},
        )
        assert start_resp.status_code == 200
        start_data = start_resp.json()
        assert "wa.me/14155238886" in start_data["whatsapp_deep_link"]
        code = start_data["code"]

        verify_resp = await async_client.post(
            "/api/v1/auth/whatsapp/dev-verify",
            json={"code": code, "phone_number": "+918867767385"},
        )
        assert verify_resp.status_code == 200
        v_data = verify_resp.json()
        assert v_data["verified"] is True
        assert v_data["access_token"]
        assert v_data["refresh_token"]


@pytest.mark.asyncio
async def test_ngrok_forwarded_signature_and_inbound_whatsapp_login_verification(
    async_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from twilio.request_validator import RequestValidator

    from app.whatsapp import webhook as webhook_mod

    secret = "test_ngrok_twilio_secret"
    monkeypatch.setattr(
        webhook_mod,
        "get_settings",
        lambda: SimpleNamespace(TWILIO_AUTH_TOKEN=secret),
    )
    monkeypatch.setattr(
        TwilioMessagingService,
        "send_whatsapp",
        lambda *_a, **_kw: _async_return("SM_OTP_OK"),
    )
    if not any(
        getattr(r, "path", "") == "/webhooks/whatsapp"
        for r in async_client._transport.app.routes  # type: ignore[attr-defined]
    ):
        async_client._transport.app.include_router(webhook_mod.router)  # type: ignore[attr-defined]

    start_resp = await async_client.post(
        "/api/v1/auth/whatsapp/start", json={"phone": "+918867767385"}
    )
    assert start_resp.status_code == 200
    login_id = start_resp.json()["login_id"]
    code = start_resp.json()["code"]
    assert start_resp.json()["otp_sent"] is True

    form_data = {
        "MessageSid": "SM_NGROK_LOGIN_1",
        "From": "whatsapp:+918867767385",
        "To": "whatsapp:+14155238886",
        "Body": code,
    }
    public_url = "https://matsya-test.ngrok-free.app/webhooks/whatsapp"
    sig = RequestValidator(secret).compute_signature(public_url, form_data)

    hook_resp = await async_client.post(
        "/webhooks/whatsapp",
        data=form_data,
        headers={
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "matsya-test.ngrok-free.app",
            "X-Twilio-Signature": sig,
        },
    )
    assert hook_resp.status_code == 200
    assert "Verified!" in hook_resp.text

    poll_resp = await async_client.get(f"/api/v1/auth/whatsapp/status/{login_id}")
    assert poll_resp.status_code == 200
    poll_data = poll_resp.json()
    assert poll_data["status"] == "VERIFIED"
    assert poll_data["access_token"]


async def _async_return(value: str) -> str:
    return value


def test_send_whatsapp_message_normalizes_prefix_and_handles_429(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import twilio_service as svc_mod

    fake_client = MagicMock()
    fake_client.messages.create.return_value = SimpleNamespace(sid="SM_SYNC_123", status="queued")
    monkeypatch.setattr(svc_mod, "Client", lambda *_a, **_kw: fake_client)

    settings = _twilio_settings()
    sid = send_whatsapp_message("whatsapp:whatsapp:+918867767385", "Hello Fisher", settings=settings)
    assert sid == "SM_SYNC_123"
    _, kwargs = fake_client.messages.create.call_args
    assert kwargs["from_"] == "whatsapp:+14155238886"
    assert kwargs["to"] == "whatsapp:+918867767385"

    fake_client.messages.create.side_effect = TwilioRestException(
        status=429, uri="/Messages", msg="Daily sandbox limit", code=63038
    )
    res_429 = send_whatsapp_with_status("+918867767385", "Retry", settings=settings)
    assert res_429.sid is None
    assert res_429.status == "rate_limited"
    assert res_429.error_code == 63038


@pytest.mark.asyncio
async def test_webhook_alias_runs_menu_in_background_and_preserves_login_priority(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.whatsapp import webhook as webhook_mod
    from app.whatsapp.state_store import get_state_store

    @asynccontextmanager
    async def _use_test_db():  # type: ignore[no-untyped-def]
        yield db_session

    monkeypatch.setattr(webhook_mod, "async_session_factory", _use_test_db)
    await get_state_store().reset("+919800000999", db=db_session)
    monkeypatch.setattr(webhook_mod, "_validate_twilio_signature", lambda *_a: True)

    sent_messages: list[tuple[str, str]] = []

    def _capture_send(to_number: str, body: str, **_kw: object) -> str:
        sent_messages.append((to_number, body))
        return f"SM_{len(sent_messages)}"

    monkeypatch.setattr(webhook_mod, "send_whatsapp_message", _capture_send)

    if not any(
        getattr(r, "path", "") == "/webhook"
        for r in async_client._transport.app.routes  # type: ignore[attr-defined]
    ):
        async_client._transport.app.include_router(webhook_mod.router)  # type: ignore[attr-defined]

    resp1 = await async_client.post(
        "/webhook",
        data={
            "MessageSid": "SM_ALIAS_HI_1",
            "From": "whatsapp:+919800000999",
            "Body": "hi",
            "ProfileName": "Kiran",
        },
    )
    assert resp1.status_code == 200
    assert "<Response></Response>" in resp1.text
    assert len(sent_messages) == 1
    assert "1. English" in sent_messages[0][1]

    resp2 = await async_client.post(
        "/webhook",
        data={
            "MessageSid": "SM_ALIAS_LANG_4",
            "From": "whatsapp:+919800000999",
            "Body": "4",
        },
    )
    assert resp2.status_code == 200
    assert len(sent_messages) == 2
    assert "പ്രധാന മെനു" in sent_messages[1][1]

    # Top priority LOGIN <CODE> must still verify immediately via /webhook alias.
    monkeypatch.setattr(
        TwilioMessagingService,
        "send_whatsapp",
        lambda *_a, **_kw: _async_return("SM_OTP_OK"),
    )
    start_resp = await async_client.post(
        "/api/v1/auth/whatsapp/start", json={"phone": "+919800000999"}
    )
    code = start_resp.json()["code"]
    login_resp = await async_client.post(
        "/webhook",
        data={
            "MessageSid": "SM_ALIAS_LOGIN_1",
            "From": "whatsapp:+919800000999",
            "Body": f"LOGIN {code}",
        },
    )
    assert login_resp.status_code == 200
    assert "Verified!" in login_resp.text
    await get_state_store().reset("+919800000999", db=db_session)
