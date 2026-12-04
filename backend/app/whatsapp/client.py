"""Unified Twilio WhatsApp + SMS adapter implementing MessagingProvider."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.config import Settings
from app.core.exceptions import ExternalProviderError, ValidationDomainError
from app.core.protocols import (
    InteractiveButton,
    ListSection,
    MessagingProvider,
    SendResult,
    SMSProvider,
)
from app.services.twilio_service import TwilioMessagingService, normalize_e164
from app.whatsapp import templates as wa_templates

logger = logging.getLogger(__name__)

__all__ = [
    "CUSTOMER_SERVICE_WINDOW",
    "CompositeMessagingProvider",
    "TwilioMessagingAdapter",
    "TwilioSmsFallback",
    "build_messaging_provider",
    "is_within_service_window",
]

TWILIO = "twilio"
CUSTOMER_SERVICE_WINDOW = timedelta(hours=24)
_MAX_TEXT_CHARS = 1600
# Non-critical templates whose result must also reflect delivery, so they can be retried.
_ALSO_CONFIRMED_TEMPLATES = frozenset({"emergency_contact_opt_in"})


def is_within_service_window(
    last_inbound_at: datetime | None, now: datetime | None = None
) -> bool:
    """Return True if last inbound user message was within 24 hours."""
    if last_inbound_at is None:
        return False
    current = now or datetime.now(UTC)
    if last_inbound_at.tzinfo is None:
        last_inbound_at = last_inbound_at.replace(tzinfo=UTC)
    return (current - last_inbound_at) <= CUSTOMER_SERVICE_WINDOW


def _validate_recipient(to: str) -> str:
    try:
        return normalize_e164(to)
    except ValueError as exc:
        raise ValidationDomainError(str(exc), code="INVALID_PHONE") from exc


def _failure(error: str) -> SendResult:
    return SendResult(provider=TWILIO, message_id=None, accepted=False, error=error)


class TwilioSmsFallback(SMSProvider):
    """Twilio SMS sender backed by TwilioMessagingService."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._service = TwilioMessagingService(settings)

    @property
    def configured(self) -> bool:
        return self._service.is_configured

    async def send_sms(self, to: str, body: str) -> SendResult:
        phone = _validate_recipient(to)
        if not body.strip():
            raise ValidationDomainError("SMS body cannot be empty.", code="EMPTY_MESSAGE")
        try:
            sid = await self._service.send_sms(phone, body[:_MAX_TEXT_CHARS])
            problem = await self._service.find_delivery_failure(sid)
            if problem:
                logger.warning("Twilio SMS not delivered: %s", problem)
                return _failure(problem)
            return SendResult(provider=TWILIO, message_id=sid, accepted=True)
        except Exception as exc:
            logger.warning("Twilio SMS dispatch failed: %s", type(exc).__name__)
            return _failure(str(exc))


class TwilioMessagingAdapter(MessagingProvider):
    """MessagingProvider implementation dispatching WhatsApp and SMS via Twilio."""

    def __init__(self, twilio_service: TwilioMessagingService | None = None) -> None:
        self._twilio = twilio_service or TwilioMessagingService()

    async def send_text(
        self,
        to: str,
        body: str,
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        del session_last_inbound_at
        phone = _validate_recipient(to)
        if not body.strip():
            raise ValidationDomainError("Message body cannot be empty.", code="EMPTY_MESSAGE")
        try:
            sid = await self._twilio.send_whatsapp(phone, body[:_MAX_TEXT_CHARS])
            return SendResult(provider=TWILIO, message_id=sid, accepted=True)
        except Exception as exc:
            logger.warning("Twilio WhatsApp send_text failed: %s", type(exc).__name__)
            return _failure(str(exc))

    async def send_interactive_buttons(
        self,
        to: str,
        body: str,
        buttons: Sequence[InteractiveButton],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        lines = [body.strip()]
        for idx, btn in enumerate(buttons, start=1):
            lines.append(f"{idx}. {btn.title} [{btn.id}]")
        return await self.send_text(
            to, "\n".join(lines), session_last_inbound_at=session_last_inbound_at
        )

    async def send_interactive_list(
        self,
        to: str,
        body: str,
        button_label: str,
        sections: Sequence[ListSection],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        lines = [body.strip(), f"({button_label})"]
        for section in sections:
            if section.title:
                lines.append(f"*{section.title}*")
            for row in section.rows:
                desc = f" - {row.description}" if row.description else ""
                lines.append(f"- {row.title}{desc} [{row.id}]")
        return await self.send_text(
            to, "\n".join(lines), session_last_inbound_at=session_last_inbound_at
        )

    async def send_template(
        self, to: str, template_name: str, lang: str, params: Sequence[str]
    ) -> SendResult:
        phone = _validate_recipient(to)
        spec = wa_templates.get_template_spec(template_name)
        rendered = wa_templates.render_template_text(template_name, lang, list(params))
        channel = "both" if spec.critical else "whatsapp"
        try:
            res: dict[str, Any] = await self._twilio.send_alert(
                phone, rendered, channel=channel
            )
            sid = str(res.get("sid"))
            if spec.critical or template_name in _ALSO_CONFIRMED_TEMPLATES:
                problem = await self._twilio.find_delivery_failure(sid)
                if problem:
                    logger.warning("Twilio template %s not delivered: %s", template_name, problem)
                    return _failure(problem)
            return SendResult(provider=TWILIO, message_id=sid, accepted=True)
        except Exception as exc:
            logger.warning("Twilio send_template failed: %s", type(exc).__name__)
            return _failure(str(exc))

    async def send_audio(
        self,
        to: str,
        audio_bytes: bytes,
        mime_type: str,
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        del audio_bytes, mime_type
        return await self.send_text(
            to,
            "[Voice response ready — open Matsya app to play audio]",
            session_last_inbound_at=session_last_inbound_at,
        )

    async def download_media(self, media_id: str) -> tuple[bytes, str]:
        raise ExternalProviderError(
            f"Twilio media download should use MediaUrl directly (id={media_id})."
        )


class CompositeMessagingProvider(MessagingProvider):
    """Tries primary WhatsApp provider and falls back to SMS on failure."""

    def __init__(self, whatsapp: MessagingProvider, sms: SMSProvider | None = None) -> None:
        self._whatsapp = whatsapp
        self._sms = sms

    async def _fallback(self, to: str, sms_body: str, wa_result: SendResult) -> SendResult:
        if self._sms is None:
            return wa_result
        sms_result = await self._sms.send_sms(to, sms_body)
        if sms_result.accepted:
            return sms_result
        return _failure(f"whatsapp: {wa_result.error}; sms: {sms_result.error}")

    async def send_text(
        self, to: str, body: str, session_last_inbound_at: datetime | None = None
    ) -> SendResult:
        result = await self._whatsapp.send_text(
            to, body, session_last_inbound_at=session_last_inbound_at
        )
        return result if result.accepted else await self._fallback(to, body, result)

    async def send_interactive_buttons(
        self,
        to: str,
        body: str,
        buttons: Sequence[InteractiveButton],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._whatsapp.send_interactive_buttons(
            to, body, buttons, session_last_inbound_at=session_last_inbound_at
        )

    async def send_interactive_list(
        self,
        to: str,
        body: str,
        button_label: str,
        sections: Sequence[ListSection],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._whatsapp.send_interactive_list(
            to, body, button_label, sections, session_last_inbound_at=session_last_inbound_at
        )

    async def send_template(
        self, to: str, template_name: str, lang: str, params: Sequence[str]
    ) -> SendResult:
        result = await self._whatsapp.send_template(to, template_name, lang, params)
        if result.accepted:
            return result
        spec = wa_templates.get_template_spec(template_name)
        if not spec.critical:
            return result
        sms_body = wa_templates.render_template_text(template_name, lang, list(params))
        return await self._fallback(to, sms_body, result)

    async def send_audio(
        self,
        to: str,
        audio_bytes: bytes,
        mime_type: str,
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._whatsapp.send_audio(
            to, audio_bytes, mime_type, session_last_inbound_at=session_last_inbound_at
        )


def build_messaging_provider(settings: Settings | None = None) -> CompositeMessagingProvider:
    """Wire Twilio WhatsApp + Twilio SMS fallback from Settings."""
    twilio_svc = TwilioMessagingService(settings)
    return CompositeMessagingProvider(
        TwilioMessagingAdapter(twilio_svc),
        TwilioSmsFallback(settings),
    )
