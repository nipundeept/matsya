"""Unified Twilio WhatsApp & SMS messaging service."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_PHONE_STRIP_RE = re.compile(r"[\s\-().]")
_E164_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")
_TWILIO_MAX_BODY_CHARS = 1600
_REJECTED_STATUSES = frozenset({"failed", "undelivered", "canceled"})
_DELIVERED_STATUSES = frozenset({"delivered", "read"})


def normalize_e164(phone_number: str) -> str:
    """Normalize a phone number to E.164 format, defaulting 10-digit numbers to +91."""
    raw = phone_number.strip()
    while raw.lower().startswith("whatsapp:"):
        raw = raw[len("whatsapp:") :].strip()
    cleaned = _PHONE_STRIP_RE.sub("", raw)
    if re.fullmatch(r"[0-9]{10}", cleaned):
        cleaned = f"+91{cleaned}"
    elif not cleaned.startswith("+") and re.fullmatch(r"[1-9][0-9]{7,14}", cleaned):
        cleaned = f"+{cleaned}"
    if not _E164_RE.fullmatch(cleaned):
        raise ValueError(f"Invalid phone number format for E.164: {phone_number!r}")
    return cleaned


def to_whatsapp_address(phone_number: str) -> str:
    """Format a phone number with Twilio's `whatsapp:` channel prefix."""
    return f"whatsapp:{normalize_e164(phone_number)}"


def _resolve_whatsapp_from(settings: Settings) -> str | None:
    """Resolve and normalize the outbound Twilio WhatsApp sender address."""
    raw = (
        settings.TWILIO_WHATSAPP_FROM
        or settings.TWILIO_SANDBOX_NUMBER
        or settings.WHATSAPP_BUSINESS_NUMBER
    )
    if not raw:
        return None
    return to_whatsapp_address(raw)


@dataclass(frozen=True, slots=True)
class TwilioDeliveryResult:
    """Structured result for synchronous outbound Twilio message dispatch."""

    sid: str | None
    status: str
    error_code: int | None = None
    error_message: str | None = None


def send_whatsapp_with_status(
    to_number: str,
    body: str,
    *,
    settings: Settings | None = None,
) -> TwilioDeliveryResult:
    """Send an outbound WhatsApp text via Twilio and return structured delivery status."""
    s = settings or get_settings()
    try:
        to_wa = to_whatsapp_address(to_number)
    except ValueError as exc:
        logger.warning("Skipping WhatsApp send due to invalid destination: %s", exc)
        return TwilioDeliveryResult(sid=None, status="invalid_number", error_message=str(exc))

    from_wa = _resolve_whatsapp_from(s)
    text = body[:_TWILIO_MAX_BODY_CHARS]
    if not s.TWILIO_ACCOUNT_SID or not s.TWILIO_AUTH_TOKEN or not from_wa:
        logger.info("Twilio WhatsApp dry-run (unconfigured) to suffix=%s", to_wa[-4:])
        return TwilioDeliveryResult(sid=None, status="dry_run")

    try:
        client = Client(s.TWILIO_ACCOUNT_SID, s.TWILIO_AUTH_TOKEN)
        msg = client.messages.create(from_=from_wa, to=to_wa, body=text)
        return TwilioDeliveryResult(sid=str(msg.sid), status=str(msg.status or "queued"))
    except TwilioRestException as exc:
        http_status = getattr(exc, "status", None)
        err_code = getattr(exc, "code", None)
        err_msg = str(getattr(exc, "msg", str(exc)))
        if http_status == 429 or err_code == 63038:
            logger.error(
                "Twilio WhatsApp DAILY LIMIT EXCEEDED (http=%s code=%s) for suffix=%s: %s "
                "— upgrade Twilio Trial account or wait for rolling 24h reset.",
                http_status,
                err_code,
                to_wa[-4:],
                err_msg,
            )
        else:
            logger.warning(
                "Twilio WhatsApp REST error status=%s code=%s for suffix=%s: %s",
                http_status,
                err_code,
                to_wa[-4:],
                err_msg,
            )
        return TwilioDeliveryResult(
            sid=None,
            status="rate_limited" if http_status == 429 or err_code == 63038 else "failed",
            error_code=int(err_code) if err_code is not None else None,
            error_message=err_msg,
        )
    except (RuntimeError, ValueError, OSError) as exc:
        logger.warning(
            "Twilio WhatsApp delivery error (%s) for suffix=%s",
            type(exc).__name__,
            to_wa[-4:],
        )
        return TwilioDeliveryResult(
            sid=None,
            status="error",
            error_message=type(exc).__name__,
        )


def send_whatsapp_message(
    to_number: str,
    body: str,
    *,
    settings: Settings | None = None,
) -> str | None:
    """Synchronously send an outbound WhatsApp text via Twilio without crashing callers."""
    return send_whatsapp_with_status(to_number, body, settings=settings).sid


def get_twilio_quota_status(*, settings: Settings | None = None) -> dict[str, Any]:
    """Query Twilio account type and trailing 24h outbound quota status."""
    s = settings or get_settings()
    if not s.TWILIO_ACCOUNT_SID or not s.TWILIO_AUTH_TOKEN:
        return {"configured": False}
    try:
        client = Client(s.TWILIO_ACCOUNT_SID, s.TWILIO_AUTH_TOKEN)
        account = client.api.v2010.accounts(s.TWILIO_ACCOUNT_SID).fetch()
        cutoff = datetime.now(UTC) - timedelta(hours=24)
        msgs = client.messages.list(date_sent_after=cutoff, limit=100)
        outbound = sorted(
            [m for m in msgs if "outbound" in (m.direction or "")],
            key=lambda m: m.date_created,
        )
        daily_limit = 50 if str(account.type).lower() == "trial" else None
        earliest_reset_at = (
            (outbound[0].date_created + timedelta(hours=24)).isoformat() if outbound else None
        )
        return {
            "configured": True,
            "account_type": account.type,
            "account_status": account.status,
            "outbound_24h_count": len(outbound),
            "daily_limit": daily_limit,
            "quota_exhausted": bool(daily_limit is not None and len(outbound) >= daily_limit),
            "next_slot_opens_at": earliest_reset_at,
        }
    except Exception as exc:  # noqa: BLE001
        return {"configured": True, "error": str(exc)}


class TwilioMessagingService:
    """Unified async-friendly Twilio client for SMS, WhatsApp, and critical alerts."""

    # How long to watch a message for a late failure, and how often to ask.
    delivery_timeout_s: float = 8.0
    delivery_poll_s: float = 1.0

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    def _get_settings(self) -> Settings:
        return self._settings or get_settings()

    @property
    def is_configured(self) -> bool:
        s = self._get_settings()
        return bool(s.TWILIO_ACCOUNT_SID and s.TWILIO_AUTH_TOKEN)

    def _sms_from(self) -> str | None:
        s = self._get_settings()
        return s.TWILIO_SMS_FROM or s.TWILIO_FROM

    def _whatsapp_from(self) -> str | None:
        return _resolve_whatsapp_from(self._get_settings())

    def _build_client(self) -> Client:
        s = self._get_settings()
        return Client(s.TWILIO_ACCOUNT_SID, s.TWILIO_AUTH_TOKEN)

    async def send_sms(self, to_number: str, body: str) -> str:
        """Send an SMS via Twilio, falling back to a dry-run SID in local dev."""
        to_e164 = normalize_e164(to_number)
        from_sms = self._sms_from()
        text = body[:_TWILIO_MAX_BODY_CHARS]

        if not self.is_configured or not from_sms:
            logger.info("Twilio SMS dry-run to suffix=%s", to_e164[-4:])
            return f"dry-run-sms-{to_e164[-4:]}"

        from_e164 = normalize_e164(from_sms)

        def _dispatch() -> str:
            client = self._build_client()
            msg = client.messages.create(from_=from_e164, to=to_e164, body=text)
            return str(msg.sid)

        return await asyncio.to_thread(_dispatch)

    async def send_whatsapp(
        self,
        to_number: str,
        body: str,
        media_url: list[str] | None = None,
    ) -> str:
        """Send a WhatsApp message via Twilio, falling back to a dry-run SID in local dev."""
        to_wa = to_whatsapp_address(to_number)
        from_wa = self._whatsapp_from()
        text = body[:_TWILIO_MAX_BODY_CHARS]

        if not self.is_configured or not from_wa:
            logger.info("Twilio WhatsApp dry-run to suffix=%s", to_wa[-4:])
            return f"dry-run-wa-{to_wa[-4:]}"

        def _dispatch() -> str:
            client = self._build_client()
            kwargs: dict[str, Any] = {"from_": from_wa, "to": to_wa, "body": text}
            if media_url:
                kwargs["media_url"] = media_url
            msg = client.messages.create(**kwargs)
            return str(msg.sid)

        return await asyncio.to_thread(_dispatch)

    async def find_delivery_failure(self, sid: str) -> str | None:
        """Watch a just-sent message and return why it failed, or None if no failure was seen.

        Twilio can accept a message and reject it moments later (for example a number that
        has not joined the WhatsApp sandbox). Watching stops once the message is delivered.
        A message still in transit when time runs out, or whose status cannot be read, is
        not reported as failed.
        """
        if sid.startswith("dry-run"):
            return None

        def _fetch() -> Any:
            return self._build_client().messages(sid).fetch()

        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.delivery_timeout_s
        while loop.time() < deadline:
            await asyncio.sleep(self.delivery_poll_s)
            try:
                remaining = max(deadline - loop.time(), self.delivery_poll_s)
                msg = await asyncio.wait_for(asyncio.to_thread(_fetch), timeout=remaining)
            except Exception as exc:  # noqa: BLE001 - a failed lookup proves nothing
                logger.warning("Twilio status lookup failed: %s", type(exc).__name__)
                continue
            status = str(msg.status)
            if status in _REJECTED_STATUSES:
                return f"{status} (Twilio error {msg.error_code})"
            if status in _DELIVERED_STATUSES:
                return None
        return None

    async def send_alert(
        self,
        to_number: str,
        body: str,
        channel: Literal["whatsapp", "sms", "both"] = "both",
    ) -> dict[str, Any]:
        """Dispatch a critical alert with automatic SMS fallback if WhatsApp fails."""
        if channel == "sms":
            sid = await self.send_sms(to_number, body)
            return {"channel": "sms", "sid": sid, "fallback_used": False}

        wa_error: str | None = None
        try:
            sid = await self.send_whatsapp(to_number, body)
            if channel == "whatsapp":
                return {"channel": "whatsapp", "sid": sid, "fallback_used": False}
            return {"channel": "whatsapp", "sid": sid, "fallback_used": False}
        except (TwilioRestException, RuntimeError, ValueError, OSError) as exc:
            wa_error = str(exc)
            if channel == "whatsapp":
                raise
            logger.warning("Twilio WhatsApp alert failed (%s); falling back to SMS.", wa_error)

        sms_sid = await self.send_sms(to_number, body)
        return {
            "channel": "sms",
            "sid": sms_sid,
            "fallback_used": True,
            "whatsapp_error": wa_error,
        }
