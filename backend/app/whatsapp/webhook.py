"""Twilio WhatsApp & SMS inbound webhook endpoints."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Request
from fastapi.responses import Response
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from twilio.request_validator import RequestValidator

from app.core.config import get_settings
from app.core.database import async_session_factory, get_db
from app.core.exceptions import AuthorizationError
from app.core.protocols import MessagingProvider
from app.services.twilio_service import (
    get_twilio_quota_status,
    normalize_e164,
    send_whatsapp_message,
)
from app.users.service import UserService
from app.whatsapp import flows_safety
from app.whatsapp.client import build_messaging_provider
from app.whatsapp.menu_engine import WhatsAppMenuEngine
from app.whatsapp.models import MessageDirection, WhatsAppMessageLog
from app.whatsapp.schemas import InboundWhatsAppMessage
from app.whatsapp.state_machine import WhatsAppStateMachine
from app.whatsapp.state_store import MENU_STATE_AWAITING_SOS_CONFIRM, get_state_store

logger = logging.getLogger(__name__)

__all__ = ["router", "build_menu_engine", "build_state_machine"]

router = APIRouter(tags=["whatsapp"])

TWILIO_SIGNATURE_HEADER = "X-Twilio-Signature"
_EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
_VERIFIED_TWIML = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<Response><Message>"
    "Matsya Coastal Safety: Verified! Return to the app to continue."
    "</Message></Response>"
)
_LOGIN_CODE_RE = re.compile(r"^\s*(?:LOGIN\s+)?([A-Za-z0-9]{8})\s*$", re.IGNORECASE)


@lru_cache
def get_messaging_provider() -> MessagingProvider:
    return build_messaging_provider()


@lru_cache
def build_state_machine() -> WhatsAppStateMachine:
    return WhatsAppStateMachine()


@lru_cache
def build_menu_engine() -> WhatsAppMenuEngine:
    return WhatsAppMenuEngine(state_store=get_state_store())


def _reconstruct_public_url(request: Request) -> str:
    """Reconstruct Twilio-signed public URL behind ngrok/reverse proxies."""
    proto = request.headers.get("X-Forwarded-Proto", "").split(",")[0].strip()
    host = request.headers.get("X-Forwarded-Host", "").split(",")[0].strip()
    if proto and host:
        base = f"{proto}://{host}{request.url.path}"
        return f"{base}?{request.url.query}" if request.url.query else base
    return str(request.url)


def _validate_twilio_signature(
    request: Request, form_params: dict[str, str], auth_token: str | None
) -> bool:
    """Validate X-Twilio-Signature using Twilio's RequestValidator when configured."""
    if not auth_token:
        return True
    signature = request.headers.get(TWILIO_SIGNATURE_HEADER)
    if not signature:
        return False
    validator = RequestValidator(auth_token)
    public_url = _reconstruct_public_url(request)
    if validator.validate(public_url, form_params, signature):
        return True
    raw_url = str(request.url)
    return raw_url != public_url and bool(validator.validate(raw_url, form_params, signature))


async def _claim_message(db: AsyncSession, msg: InboundWhatsAppMessage) -> bool:
    """Atomically claim MessageSid to prevent duplicate processing on webhook retries."""
    statement = (
        pg_insert(WhatsAppMessageLog)
        .values(
            wa_message_id=msg.wa_message_id,
            direction=MessageDirection.INBOUND.value,
            phone_number=msg.from_phone,
            wa_user_id=msg.from_user_id,
            message_type=msg.msg_type,
            payload_jsonb=msg.model_dump(mode="json"),
        )
        .on_conflict_do_nothing(index_elements=[WhatsAppMessageLog.wa_message_id])
        .returning(WhatsAppMessageLog.id)
    )
    return (await db.execute(statement)).scalar_one_or_none() is not None


async def _process_messages(messages: list[InboundWhatsAppMessage]) -> None:
    """Process legacy interactive/structured InboundWhatsAppMessage batches."""
    machine = build_state_machine()
    messaging = get_messaging_provider()
    for msg in messages:
        try:
            async with async_session_factory() as db:
                await machine.handle_inbound(db, msg, messaging)
        except Exception:
            logger.exception(
                "Inbound Twilio message handling failed (message_sid=%s)", msg.wa_message_id
            )


async def _process_menu_message(
    *,
    raw_from: str,
    from_phone: str,
    body_text: str,
    lat: float | None,
    lon: float | None,
    profile_name: str | None,
) -> None:
    """Run numbered-menu conversation logic and dispatch Twilio WhatsApp reply asynchronously."""
    engine = build_menu_engine()
    messaging = get_messaging_provider()
    reply_text = ""
    try:
        async with async_session_factory() as db:
            current_state = await get_state_store().get(from_phone, db=db)
            if (
                current_state is None
                or current_state.state != MENU_STATE_AWAITING_SOS_CONFIRM
            ) and body_text:
                handled_opt_in = await flows_safety.handle_contact_opt_in_reply(
                    db, from_phone, body_text, messaging
                )
                if handled_opt_in:
                    await db.commit()
                    return

            reply_text = await engine.handle_message(
                db,
                from_phone=from_phone,
                body=body_text,
                lat=lat,
                lon=lon,
                profile_name=profile_name,
                messaging=messaging,
            )
            await db.commit()
    except Exception:
        logger.exception(
            "Background WhatsApp menu processing failed for suffix=%s",
            from_phone[-4:],
        )
        return

    if not reply_text:
        return

    outbound_sid = await asyncio.to_thread(send_whatsapp_message, raw_from, reply_text)
    with contextlib.suppress(Exception):
        async with async_session_factory() as log_db:
            log_db.add(
                WhatsAppMessageLog(
                    wa_message_id=outbound_sid or f"failed:{uuid4().hex}",
                    direction=MessageDirection.OUTBOUND.value,
                    phone_number=from_phone,
                    wa_user_id=raw_from,
                    message_type="text",
                    payload_jsonb={
                        "delivered": outbound_sid is not None,
                        "preview": reply_text[:200],
                    },
                )
            )
            await log_db.commit()


@router.get("/webhooks/whatsapp/health")
async def get_whatsapp_webhook_health() -> dict[str, Any]:
    """Return live Twilio account/quota status for WhatsApp delivery diagnostics."""
    return await asyncio.to_thread(get_twilio_quota_status)


def _parse_float(raw: str | None) -> float | None:
    if raw is None or not raw.strip():
        return None
    try:
        return float(raw.strip())
    except ValueError:
        return None


@router.post("/webhooks/whatsapp")
@router.post("/webhook")
async def receive_twilio_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    From: str = Form(default=""),
    Body: str = Form(default=""),
    Latitude: str | None = Form(default=None),
    Longitude: str | None = Form(default=None),
    ProfileName: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Receive Twilio application/x-www-form-urlencoded WhatsApp/SMS webhook."""
    form = await request.form()
    params: dict[str, str] = {str(k): str(v) for k, v in form.items()}

    settings = get_settings()
    if not _validate_twilio_signature(request, params, settings.TWILIO_AUTH_TOKEN):
        raise AuthorizationError("Invalid Twilio webhook signature.")

    raw_from = (From or params.get("From") or "").strip()
    if not raw_from:
        return Response(content=_EMPTY_TWIML, media_type="application/xml")

    try:
        from_phone = normalize_e164(raw_from)
    except ValueError:
        logger.warning("Ignoring inbound webhook with invalid From address.")
        return Response(content=_EMPTY_TWIML, media_type="application/xml")

    body_text = (Body or params.get("Body") or "").strip()
    lat_val = _parse_float(Latitude or params.get("Latitude"))
    lon_val = _parse_float(Longitude or params.get("Longitude"))
    profile_name = ProfileName or params.get("ProfileName")
    message_sid = (params.get("MessageSid") or params.get("SmsMessageSid") or "").strip()
    num_media = int(params.get("NumMedia") or "0")

    claimed = True
    if message_sid:
        now = datetime.now(UTC)
        if lat_val is not None and lon_val is not None:
            inbound = InboundWhatsAppMessage(
                wa_message_id=message_sid,
                from_phone=from_phone,
                from_user_id=raw_from,
                msg_type="location",
                lat=lat_val,
                lon=lon_val,
                timestamp=now,
            )
        elif num_media > 0 and params.get("MediaUrl0"):
            inbound = InboundWhatsAppMessage(
                wa_message_id=message_sid,
                from_phone=from_phone,
                from_user_id=raw_from,
                msg_type="audio",
                media_id=params.get("MediaUrl0"),
                mime_type=params.get("MediaContentType0"),
                timestamp=now,
            )
        else:
            inbound = InboundWhatsAppMessage(
                wa_message_id=message_sid,
                from_phone=from_phone,
                from_user_id=raw_from,
                msg_type="text",
                text=body_text,
                timestamp=now,
            )
        claimed = await _claim_message(db, inbound)
        await db.commit()
        if not claimed:
            return Response(content=_EMPTY_TWIML, media_type="application/xml")

    # Top priority interceptor: web app WhatsApp sign-in codes (LOGIN <CODE> or 8-char code).
    if body_text:
        code_match = _LOGIN_CODE_RE.fullmatch(body_text)
        if code_match:
            verified = await UserService().verify_whatsapp_web_login_code(
                db, from_phone, code_match.group(1)
            )
            if verified:
                return Response(content=_VERIFIED_TWIML, media_type="application/xml")

    background_tasks.add_task(
        _process_menu_message,
        raw_from=raw_from,
        from_phone=from_phone,
        body_text=body_text,
        lat=lat_val,
        lon=lon_val,
        profile_name=profile_name,
    )
    return Response(content=_EMPTY_TWIML, media_type="application/xml")
