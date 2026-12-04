"""Persistent-or-in-memory conversation state store for the numbered WhatsApp menu."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services.twilio_service import normalize_e164
from app.whatsapp.models import SessionState, WhatsAppSession

logger = logging.getLogger(__name__)

MENU_STATE_AWAITING_LANGUAGE = "AWAITING_LANGUAGE"
MENU_STATE_MAIN_MENU = "MAIN_MENU"
MENU_STATE_AWAITING_HARBOUR = "AWAITING_HARBOUR"
MENU_STATE_AWAITING_LOCATION_CHECK = "AWAITING_LOCATION_CHECK"
MENU_STATE_AWAITING_AI_QUESTION = "AWAITING_AI_QUESTION"
MENU_STATE_AWAITING_SOS_CONFIRM = "AWAITING_SOS_CONFIRM"
MENU_STATE_SOS_ACTIVE = "SOS_ACTIVE"
MENU_STATE_AWAITING_FISHING_ZONES = "AWAITING_FISHING_ZONES"

DEFAULT_STATE_TTL_SECONDS = 30 * 60


@dataclass(slots=True)
class ConversationStateRecord:
    """Active WhatsApp conversation state with language and temporary step context."""

    state: str
    lang: str | None = None
    context: dict[str, Any] = field(default_factory=dict)
    updated_at: float = field(default_factory=time.time)

    def to_json(self) -> str:
        return json.dumps(
            {
                "state": self.state,
                "lang": self.lang,
                "context": self.context,
                "updated_at": self.updated_at,
            }
        )

    @classmethod
    def from_json(cls, raw: str) -> ConversationStateRecord:
        payload = json.loads(raw)
        return cls(
            state=str(payload["state"]),
            lang=payload.get("lang"),
            context=dict(payload.get("context") or {}),
            updated_at=float(payload.get("updated_at") or time.time()),
        )


def _canonical_key(phone: str) -> str:
    try:
        return f"matsya:wa:state:{normalize_e164(phone)}"
    except ValueError:
        return f"matsya:wa:state:{phone.strip()}"


class ConversationStateStore:
    """Stores per-phone WhatsApp menu state with 30-minute TTL via Redis or memory."""

    def __init__(
        self,
        *,
        redis_url: str | None = None,
        ttl_seconds: int = DEFAULT_STATE_TTL_SECONDS,
    ) -> None:
        self._redis_url = redis_url
        self._ttl_seconds = ttl_seconds
        self._memory: dict[str, tuple[ConversationStateRecord, float]] = {}
        self._redis_client: Any = None
        self._redis_unavailable = False

    def _resolve_redis_url(self) -> str | None:
        if self._redis_url is not None:
            return self._redis_url or None
        return get_settings().REDIS_URL or None

    async def _get_redis(self) -> Any | None:
        url = self._resolve_redis_url()
        if not url or self._redis_unavailable:
            return None
        if self._redis_client is not None:
            return self._redis_client
        try:
            import redis.asyncio as aioredis  # type: ignore[import-not-found]

            client = aioredis.from_url(url, decode_responses=True)
            await client.ping()
            self._redis_client = client
            return client
        except Exception as exc:  # noqa: BLE001 — optional backend fallback
            logger.warning(
                "Redis state store unavailable (%s); falling back to in-memory store.",
                type(exc).__name__,
            )
            self._redis_unavailable = True
            return None

    async def get(
        self, phone: str, *, db: AsyncSession | None = None
    ) -> ConversationStateRecord | None:
        key = _canonical_key(phone)
        client = await self._get_redis()
        if client is not None:
            try:
                raw = await client.get(key)
                if raw is not None:
                    return ConversationStateRecord.from_json(raw)
                return None
            except Exception as exc:  # noqa: BLE001
                logger.warning("Redis GET failed (%s); falling back to memory.", type(exc).__name__)
                self._redis_unavailable = True

        entry = self._memory.get(key)
        if entry is not None:
            record, expires_at = entry
            if time.monotonic() <= expires_at:
                return record
            self._memory.pop(key, None)

        if db is not None:
            record = await self._load_from_db(db, phone)
            if record is not None:
                self._memory[key] = (record, time.monotonic() + self._ttl_seconds)
                return record
        return None

    async def set(
        self,
        phone: str,
        *,
        state: str,
        lang: str | None = None,
        context: dict[str, Any] | None = None,
        db: AsyncSession | None = None,
    ) -> ConversationStateRecord:
        key = _canonical_key(phone)
        record = ConversationStateRecord(
            state=state,
            lang=lang,
            context=dict(context or {}),
            updated_at=time.time(),
        )
        client = await self._get_redis()
        if client is not None:
            try:
                await client.set(key, record.to_json(), ex=self._ttl_seconds)
                return record
            except Exception as exc:  # noqa: BLE001
                logger.warning("Redis SET failed (%s); falling back to memory.", type(exc).__name__)
                self._redis_unavailable = True

        self._memory[key] = (record, time.monotonic() + self._ttl_seconds)
        if db is not None:
            await self._save_to_db(db, phone, record)
        return record

    async def reset(self, phone: str, *, db: AsyncSession | None = None) -> None:
        key = _canonical_key(phone)
        self._memory.pop(key, None)
        client = await self._get_redis()
        if client is not None:
            try:
                await client.delete(key)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Redis DELETE failed (%s).", type(exc).__name__)
                self._redis_unavailable = True
        if db is not None:
            await self._clear_in_db(db, phone)

    async def _load_from_db(
        self, db: AsyncSession, phone: str
    ) -> ConversationStateRecord | None:
        try:
            e164 = normalize_e164(phone)
        except ValueError:
            return None
        session = await db.scalar(
            select(WhatsAppSession).where(WhatsAppSession.phone_number == e164)
        )
        if session is None:
            return None
        raw = (session.context_jsonb or {}).get("_menu_fsm")
        if not isinstance(raw, dict) or "state" not in raw:
            return None
        updated_at = float(raw.get("updated_at") or 0.0)
        if (time.time() - updated_at) > self._ttl_seconds:
            return None
        return ConversationStateRecord(
            state=str(raw["state"]),
            lang=raw.get("lang"),
            context=dict(raw.get("context") or {}),
            updated_at=updated_at,
        )

    async def _save_to_db(
        self, db: AsyncSession, phone: str, record: ConversationStateRecord
    ) -> None:
        try:
            e164 = normalize_e164(phone)
        except ValueError:
            return
        payload = {
            "state": record.state,
            "lang": record.lang,
            "context": record.context,
            "updated_at": record.updated_at,
        }
        try:
            async with db.begin_nested():
                session = await db.scalar(
                    select(WhatsAppSession).where(WhatsAppSession.phone_number == e164)
                )
                if session is None:
                    session = WhatsAppSession(
                        phone_number=e164,
                        state=SessionState.IDLE_MENU.value,
                        context_jsonb={"_menu_fsm": payload},
                    )
                    db.add(session)
                else:
                    ctx = dict(session.context_jsonb or {})
                    ctx["_menu_fsm"] = payload
                    session.context_jsonb = ctx
                await db.flush()
        except IntegrityError:
            pass

    async def _clear_in_db(self, db: AsyncSession, phone: str) -> None:
        try:
            e164 = normalize_e164(phone)
        except ValueError:
            return
        session = await db.scalar(
            select(WhatsAppSession).where(WhatsAppSession.phone_number == e164)
        )
        if session is not None and "_menu_fsm" in (session.context_jsonb or {}):
            ctx = dict(session.context_jsonb or {})
            ctx.pop("_menu_fsm", None)
            session.context_jsonb = ctx
            await db.flush()


_DEFAULT_STORE = ConversationStateStore()


def get_state_store() -> ConversationStateStore:
    """Return the shared WhatsApp conversation state store."""
    return _DEFAULT_STORE
