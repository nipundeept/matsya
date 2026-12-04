# FILE:                  backend/app/whatsapp/models.py
# PURPOSE:               SQLAlchemy 2.0 async ORM models for WhatsApp conversation FSM sessions and inbound/outbound message deduplication logs.
# FEATURES:              WhatsApp sign-up (F22), Q&A (F23), SOS menu (F24), Account changes (F25), Web login (F26)
# TECH:                  SQLAlchemy 2.0, PostgreSQL `UUID`, `TIMESTAMPTZ`, `JSONB`, unique `wa_message_id`.
# CONTENTS TO IMPLEMENT:
#   - `WhatsAppSession` (`whatsapp_sessions`): `id` UUID PK, `phone_number` str unique, `user_id` nullable FK(`users.id`),
#     `state` str (`NEW_USER`/`IDLE_MENU`/`SAFETY_QA`/`SOS_MENU`/`AWAITING_SAFE_ROUTE_PIN`/`ACCOUNT_MENU`/`NUMBER_CHANGE_2FA`/`WEB_LOGIN_CODE`),
#     `wa_user_id` str unique (nullable; `phone_number` is also nullable, at least one required),
#     `context_jsonb` JSONB, `last_inbound_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ
#   - `WhatsAppMessageLog` (`whatsapp_message_log`): `id` UUID PK, `wa_message_id` str UNIQUE, `direction` str (`INBOUND`/`OUTBOUND`),
#     `phone_number` str|None, `wa_user_id` str|None (at least one required), `message_type` str (`text`/`audio`/`location`/`interactive`/`template`), `payload_jsonb` JSONB, `received_at` TIMESTAMPTZ
# INPUTS:                Imported by `alembic/env.py`, `whatsapp/webhook.py`, and `whatsapp/state_machine.py`.
# OUTPUTS:               Persistent FSM session state and strict webhook idempotency log.
# CONNECTS TO:           app/core/database.py, app/users/models.py, app/whatsapp/state_machine.py, app/whatsapp/webhook.py.
# DATA NOTES:            `last_inbound_at` determines whether the 24-hour Meta free-form/interactive messaging window is currently open.
# GOTCHAS:               `wa_message_id` MUST have a database-level `UNIQUE` constraint so concurrent Meta webhook retries are deduplicated atomically.
# TODO:                  1) Define `WhatsAppSession` and `WhatsAppMessageLog` ORM classes with JSONB context and unique `wa_message_id`.

"""ORM models for WhatsApp sessions and the message log."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_HAS_IDENTIFIER = "phone_number IS NOT NULL OR wa_user_id IS NOT NULL"


class SessionState(StrEnum):
    NEW_USER = "NEW_USER"
    IDLE_MENU = "IDLE_MENU"
    SAFETY_QA = "SAFETY_QA"
    SOS_MENU = "SOS_MENU"
    AWAITING_SAFE_ROUTE_PIN = "AWAITING_SAFE_ROUTE_PIN"
    ACCOUNT_MENU = "ACCOUNT_MENU"
    NUMBER_CHANGE_2FA = "NUMBER_CHANGE_2FA"
    WEB_LOGIN_CODE = "WEB_LOGIN_CODE"


class MessageDirection(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class MessageType(StrEnum):
    """Known types. Not enforced by the database, so that an unexpected
    type from Meta can still be logged and deduplicated."""

    TEXT = "text"
    AUDIO = "audio"
    LOCATION = "location"
    INTERACTIVE = "interactive"
    TEMPLATE = "template"


def _in_check(column: str, values: type[StrEnum]) -> str:
    allowed = ", ".join(f"'{item.value}'" for item in values)
    return f"{column} IN ({allowed})"


class WhatsAppSession(Base):
    """Conversation state, one row per WhatsApp user.

    Look up by wa_user_id and by phone_number, and save both when known.
    """

    __tablename__ = "whatsapp_sessions"
    __table_args__ = (
        UniqueConstraint("phone_number", name="uq_whatsapp_sessions_phone_number"),
        UniqueConstraint("wa_user_id", name="uq_whatsapp_sessions_wa_user_id"),
        CheckConstraint(_HAS_IDENTIFIER, name="identifier"),
        CheckConstraint(
            _in_check("state", SessionState), name="state"
        ),
    )
    # Fetch server-generated values on flush; lazy loading fails under asyncio.
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # E.164, including the leading "+". Empty if Meta did not send it.
    phone_number: Mapped[str | None] = mapped_column(String(16))
    # Meta's business-scoped user ID.
    wa_user_id: Mapped[str | None] = mapped_column(String(150))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SessionState.NEW_USER,
        server_default=SessionState.NEW_USER.value,
    )
    # Only top-level key changes are tracked. For nested changes, reassign the key.
    context_jsonb: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(JSONB),
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class WhatsAppMessageLog(Base):
    """Inbound and outbound messages. The unique ID makes webhooks idempotent."""

    __tablename__ = "whatsapp_message_log"
    __table_args__ = (
        UniqueConstraint(
            "wa_message_id", name="uq_whatsapp_message_log_wa_message_id"
        ),
        CheckConstraint(
            _in_check("direction", MessageDirection),
            name="direction",
        ),
        CheckConstraint(_HAS_IDENTIFIER, name="identifier"),
    )
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    wa_message_id: Mapped[str] = mapped_column(String(255), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(16), index=True)
    wa_user_id: Mapped[str | None] = mapped_column(String(150), index=True)
    message_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # May hold personal data (message text, location). Do not write it to logs.
    payload_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # For outbound rows, this is when the row was created.
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )