# FILE:                  backend/app/whatsapp/schemas.py
# PURPOSE:               Pydantic v2 schemas for parsing Meta WhatsApp Cloud API webhook payloads and constructing interactive buttons, lists, and templates.
# FEATURES:              WhatsApp channel (F22-F26)
# TECH:                  Pydantic v2 (`BaseModel`, `Field`).
# CONTENTS TO IMPLEMENT:
#   - `MetaWebhookPayload`: nested `entry` -> `changes` -> `value` (`messages`, `statuses`, `contacts`, `metadata`)
#   - `InboundWhatsAppMessage`: normalized DTO (`wa_message_id`, `from_phone`, `timestamp`, `msg_type`, `text`, `interactive_id`, `media_id`, `lat`, `lon`)
#   - `InteractiveButton`, `InteractiveListSection`, `TemplateMessagePayload` outbound request builders
# INPUTS:                Raw JSON webhook bodies from Meta Cloud API and outbound requests from FSM flows.
# OUTPUTS:               Normalized `InboundWhatsAppMessage` objects and Meta Graph API JSON payloads.
# CONNECTS TO:           app/whatsapp/webhook.py, app/whatsapp/client.py, app/whatsapp/state_machine.py.
# DATA NOTES:            Meta interactive replies arrive as `type="interactive"` with either `button_reply.id` or `list_reply.id`.
# GOTCHAS:               Meta webhooks also deliver status callbacks (`sent`, `delivered`, `read`) with no `messages` array; parse both gracefully without crashing.
# TODO:                  1) Define Meta webhook parser models 2) Implement `extract_inbound_messages(payload)` normalizer 3) Define outbound button/list/template builders.

"""WhatsApp Cloud API webhook parsing and outbound message builders."""

import logging
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.users.schemas import normalize_phone_number

logger = logging.getLogger(__name__)


# --- Inbound webhook --------------------------------------------------------


class _MetaModel(BaseModel):
    """Meta adds fields over time, so unknown ones are ignored."""

    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)


class MetaMetadata(_MetaModel):
    display_phone_number: str | None = None
    phone_number_id: str | None = None


class MetaValue(_MetaModel):
    messaging_product: str | None = None
    metadata: MetaMetadata | None = None
    # Items stay as dicts so one malformed item cannot reject the whole batch.
    contacts: list[dict[str, Any]] = Field(default_factory=list)
    messages: list[dict[str, Any]] = Field(default_factory=list)
    statuses: list[dict[str, Any]] = Field(default_factory=list)


class MetaChange(_MetaModel):
    field: str | None = None
    value: MetaValue = Field(default_factory=MetaValue)


class MetaEntry(_MetaModel):
    id: str | None = None
    changes: list[MetaChange] = Field(default_factory=list)


class MetaWebhookPayload(_MetaModel):
    object: str | None = None
    entry: list[MetaEntry] = Field(default_factory=list)


class InboundWhatsAppMessage(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    wa_message_id: str = Field(min_length=1)
    # Meta can omit the phone number for users who have a WhatsApp username.
    # At least one of from_phone and from_user_id is always set.
    from_phone: str | None = None
    from_user_id: str | None = None
    timestamp: datetime
    msg_type: str
    text: str | None = None
    interactive_id: str | None = None
    media_id: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def _has_sender(self) -> "InboundWhatsAppMessage":
        if not (self.from_phone or self.from_user_id):
            raise ValueError("Message has no sender identifier.")
        return self


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _sender_phone(raw: Any) -> str | None:
    """Meta sends digits without '+'. Return E.164, or None if unusable."""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        return normalize_phone_number("+" + raw.lstrip("+"))
    except ValueError:
        return None


def _coordinates(location: dict[str, Any]) -> tuple[float | None, float | None]:
    """Return both coordinates, or neither if either one is unusable."""
    try:
        lat = float(location["latitude"])
        lon = float(location["longitude"])
    except (KeyError, TypeError, ValueError):
        return None, None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None, None
    return lat, lon


def _normalize(raw: dict[str, Any]) -> InboundWhatsAppMessage:
    msg_type = raw.get("type") or "unknown"
    fields: dict[str, Any] = {}

    if msg_type == "text":
        fields["text"] = _as_dict(raw.get("text")).get("body")
    elif msg_type == "interactive":
        interactive = _as_dict(raw.get("interactive"))
        reply = _as_dict(
            interactive.get("button_reply") or interactive.get("list_reply")
        )
        fields["interactive_id"] = reply.get("id")
        fields["text"] = reply.get("title")
    elif msg_type == "button":
        # A tap on a template's quick-reply button.
        button = _as_dict(raw.get("button"))
        fields["interactive_id"] = button.get("payload")
        fields["text"] = button.get("text")
    elif msg_type == "location":
        fields["lat"], fields["lon"] = _coordinates(_as_dict(raw.get("location")))
    elif msg_type in ("audio", "image", "video", "document", "sticker"):
        media = _as_dict(raw.get(msg_type))
        fields["media_id"] = media.get("id")
        fields["text"] = media.get("caption")

    return InboundWhatsAppMessage(
        wa_message_id=raw.get("id"),
        from_phone=_sender_phone(raw.get("from")),
        from_user_id=raw.get("from_user_id"),
        timestamp=datetime.fromtimestamp(int(raw["timestamp"]), tz=UTC),
        msg_type=msg_type,
        **fields,
    )


def extract_inbound_messages(
    payload: MetaWebhookPayload | dict[str, Any],
) -> list[InboundWhatsAppMessage]:
    """Return every usable inbound message. Status callbacks yield nothing.

    Raises pydantic.ValidationError if the outer structure is invalid.
    A malformed individual message is logged and skipped.
    """
    if not isinstance(payload, MetaWebhookPayload):
        payload = MetaWebhookPayload.model_validate(payload)

    results: list[InboundWhatsAppMessage] = []
    for entry in payload.entry:
        for change in entry.changes:
            if change.field not in (None, "messages"):
                continue
            for raw in change.value.messages:
                try:
                    results.append(_normalize(raw))
                except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
                    # Log no content: it may hold personal data.
                    logger.error(
                        "Skipped malformed WhatsApp message id=%r (%s)",
                        raw.get("id"),
                        type(exc).__name__,
                    )
    return results


# --- Outbound builders ------------------------------------------------------
# Character and count limits follow Meta's interactive message documentation.

# Country code, optional "ENT" for parent IDs, then up to 128 characters.
_USER_ID_PATTERN = r"^[A-Z]{2}\.(ENT\.)?[A-Za-z0-9]{1,128}$"


class _OutboundModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True
    )


class InteractiveButton(_OutboundModel):
    id: str = Field(min_length=1, max_length=256)
    title: str = Field(min_length=1, max_length=20)

    def to_meta(self) -> dict[str, Any]:
        return {"type": "reply", "reply": {"id": self.id, "title": self.title}}


class InteractiveListRow(_OutboundModel):
    id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=24)
    description: str | None = Field(default=None, max_length=72)


class InteractiveListSection(_OutboundModel):
    title: str = Field(min_length=1, max_length=24)
    rows: list[InteractiveListRow] = Field(min_length=1, max_length=10)

    def to_meta(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "rows": [row.model_dump(exclude_none=True) for row in self.rows],
        }


class _RecipientModel(_OutboundModel):
    """Address by phone number (`to`), WhatsApp user ID, or both.

    Meta uses the phone number when both are sent.
    """

    to: str | None = None
    recipient_user_id: str | None = Field(default=None, pattern=_USER_ID_PATTERN)

    @model_validator(mode="after")
    def _valid_recipient(self) -> "_RecipientModel":
        if self.to is not None:
            self.to = normalize_phone_number(self.to)
        elif self.recipient_user_id is None:
            raise ValueError("Provide `to` or `recipient_user_id`.")
        return self

    def _envelope(self, msg_type: str, content: dict[str, Any]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
        }
        if self.to:
            payload["to"] = self.to
        if self.recipient_user_id:
            payload["recipient"] = self.recipient_user_id
        payload["type"] = msg_type
        payload[msg_type] = content
        return payload


class ButtonMessagePayload(_RecipientModel):
    body: str = Field(min_length=1, max_length=1024)
    buttons: list[InteractiveButton] = Field(min_length=1, max_length=3)
    footer: str | None = Field(default=None, min_length=1, max_length=60)

    @model_validator(mode="after")
    def _unique_buttons(self) -> "ButtonMessagePayload":
        for attr in ("id", "title"):
            values = [getattr(button, attr) for button in self.buttons]
            if len(values) != len(set(values)):
                raise ValueError(f"Button {attr}s must be unique.")
        return self

    def to_meta(self) -> dict[str, Any]:
        content: dict[str, Any] = {
            "type": "button",
            "body": {"text": self.body},
            "action": {"buttons": [button.to_meta() for button in self.buttons]},
        }
        if self.footer:
            content["footer"] = {"text": self.footer}
        return self._envelope("interactive", content)


class ListMessagePayload(_RecipientModel):
    body: str = Field(min_length=1, max_length=4096)
    button_label: str = Field(min_length=1, max_length=20)
    sections: list[InteractiveListSection] = Field(min_length=1, max_length=10)
    footer: str | None = Field(default=None, min_length=1, max_length=60)

    @model_validator(mode="after")
    def _row_limits(self) -> "ListMessagePayload":
        ids = [row.id for section in self.sections for row in section.rows]
        if len(ids) > 10:
            raise ValueError("A list message allows at most 10 rows in total.")
        if len(ids) != len(set(ids)):
            raise ValueError("Row ids must be unique.")
        return self

    def to_meta(self) -> dict[str, Any]:
        content: dict[str, Any] = {
            "type": "list",
            "body": {"text": self.body},
            "action": {
                "button": self.button_label,
                "sections": [section.to_meta() for section in self.sections],
            },
        }
        if self.footer:
            content["footer"] = {"text": self.footer}
        return self._envelope("interactive", content)


class TemplateMessagePayload(_RecipientModel):
    """An approved template with positional body parameters."""

    template_name: str = Field(min_length=1)
    # Must match the approved template's language code exactly.
    language_code: str = Field(min_length=2)
    body_parameters: list[str] = Field(default_factory=list)

    def to_meta(self) -> dict[str, Any]:
        content: dict[str, Any] = {
            "name": self.template_name,
            "language": {"code": self.language_code},
        }
        if self.body_parameters:
            content["components"] = [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": value}
                        for value in self.body_parameters
                    ],
                }
            ]
        return self._envelope("template", content)