"""Language-first numbered menu engine for Matsya WhatsApp safety bot."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.service import AdvisoryService
from app.core.exceptions import NotFoundError
from app.core.protocols import MessagingProvider
from app.safety.routing import SafeRoutingService
from app.safety.schemas import SosTriggerIn
from app.safety.service import GeofenceService, SosService
from app.satellite.fishing_zones import FishAggregationService
from app.services.twilio_service import normalize_e164
from app.users.models import User
from app.voice_rag.service import VoiceRagAssistantService
from app.whatsapp.menu_templates import (
    LANGUAGE_PROMPT,
    format_sos_reply,
    get_main_menu_text,
    get_phrase,
    parse_language_choice,
)
from app.whatsapp.state_store import (
    MENU_STATE_AWAITING_AI_QUESTION,
    MENU_STATE_AWAITING_FISHING_ZONES,
    MENU_STATE_AWAITING_HARBOUR,
    MENU_STATE_AWAITING_LANGUAGE,
    MENU_STATE_AWAITING_LOCATION_CHECK,
    MENU_STATE_AWAITING_SOS_CONFIRM,
    MENU_STATE_MAIN_MENU,
    MENU_STATE_SOS_ACTIVE,
    ConversationStateRecord,
    ConversationStateStore,
    get_state_store,
)

logger = logging.getLogger(__name__)

_DB_SUPPORTED_LANGS = frozenset({"en", "hi", "kn"})
_LANG_RESET_WORDS = frozenset(
    {"hi", "hello", "hey", "start", "lang", "language", "namaste", "namaskara", "vanakkam"}
)
_MENU_BACK_WORDS = frozenset({"0", "menu", "main menu", "back"})
_SOS_CANCEL_WORDS = frozenset({"cancel", "stop sos", "false alarm"})
_SOS_CONFIRM_WORDS = frozenset({"yes", "y", "confirm", "sos", "help", "1"})
_COORDS_RE = re.compile(r"(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)")

_RISK_EMOJI = {
    "GO": "🟢",
    "CAUTION": "🟡",
    "NO_GO": "🔴",
    "NO_DATA": "⚪",
}


def _db_lang(lang: str | None) -> str:
    return lang if lang in _DB_SUPPORTED_LANGS else "en"


def _extract_coordinates(
    body: str, lat: float | None, lon: float | None
) -> tuple[float, float] | None:
    if lat is not None and lon is not None:
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return float(lat), float(lon)
        return None
    match = _COORDS_RE.search(body or "")
    if not match:
        return None
    parsed_lat = float(match.group(1))
    parsed_lon = float(match.group(2))
    if -90.0 <= parsed_lat <= 90.0 and -180.0 <= parsed_lon <= 180.0:
        return parsed_lat, parsed_lon
    return None


class WhatsAppMenuEngine:
    """Language-first numbered menu workflow wired to Matsya coastal services."""

    def __init__(
        self,
        state_store: ConversationStateStore | None = None,
        *,
        advisory_service: AdvisoryService | None = None,
        geofence_service: GeofenceService | None = None,
        routing_service: SafeRoutingService | None = None,
        sos_service: SosService | None = None,
        rag_service: VoiceRagAssistantService | None = None,
        fishing_zone_service: FishAggregationService | None = None,
    ) -> None:
        self._store = state_store or get_state_store()
        self._advisory = advisory_service or AdvisoryService()
        self._geofence = geofence_service or GeofenceService()
        self._routing = routing_service or SafeRoutingService()
        self._sos = sos_service or SosService()
        self._rag = rag_service or VoiceRagAssistantService()
        self._fishing_zones = fishing_zone_service or FishAggregationService()
        # Phones whose SOS is still being sent; the event is set once it has been saved.
        self._sos_in_flight: dict[str, asyncio.Event] = {}

    async def handle_message(
        self,
        db: AsyncSession,
        *,
        from_phone: str,
        body: str = "",
        lat: float | None = None,
        lon: float | None = None,
        profile_name: str | None = None,
        messaging: MessagingProvider | None = None,
    ) -> str:
        """Process an inbound message and return the localized WhatsApp reply text."""
        phone = normalize_e164(from_phone)
        text = (body or "").strip()
        lowered = text.casefold().strip(".,!?* ")
        sending = self._sos_in_flight.get(phone)
        if sending is not None and (
            lowered in _SOS_CANCEL_WORDS or _extract_coordinates(text, lat, lon) is not None
        ):
            # A cancel or pin that arrives mid-send is applied once the SOS exists.
            await sending.wait()
        record = await self._store.get(phone, db=db)

        # Cancel an active SOS immediately when requested.
        if (
            record is not None
            and record.context.get("sos_id")
            and lowered in _SOS_CANCEL_WORDS
        ):
            return await self._cancel_active_sos(db, phone, record, messaging=messaging)

        # Stage 1: First contact / expired TTL / explicit greeting/language reset.
        if (
            record is None
            or not record.lang
            or (
                record.state != MENU_STATE_AWAITING_LANGUAGE
                and lowered in _LANG_RESET_WORDS
            )
        ):
            if record is not None and record.state == MENU_STATE_AWAITING_LANGUAGE:
                return await self._handle_language_selection(db, phone, text, record)
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_LANGUAGE, lang=None, context={}, db=db
            )
            return LANGUAGE_PROMPT

        if record.state == MENU_STATE_AWAITING_LANGUAGE:
            return await self._handle_language_selection(db, phone, text, record)

        lang = record.lang

        # Global 0 / menu shortcut: stay in user's language and open MAIN_MENU.
        if lowered in _MENU_BACK_WORDS:
            preserved = {"sos_id": record.context["sos_id"]} if "sos_id" in record.context else {}
            await self._store.set(
                phone, state=MENU_STATE_MAIN_MENU, lang=lang, context=preserved, db=db
            )
            return get_main_menu_text(lang)

        # Direct SOS trigger from anywhere outside confirmation/active states.
        if lowered == "sos" and record.state not in {
            MENU_STATE_AWAITING_SOS_CONFIRM,
            MENU_STATE_SOS_ACTIVE,
        }:
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_SOS_CONFIRM, lang=lang, context={}, db=db
            )
            return get_phrase("sos_confirm", lang)

        if record.state == MENU_STATE_MAIN_MENU:
            return await self._handle_main_menu(db, phone, lowered, lang)
        if record.state == MENU_STATE_AWAITING_HARBOUR:
            return await self._handle_harbour_choice(db, phone, text, lang, record)
        if record.state == MENU_STATE_AWAITING_FISHING_ZONES:
            return await self._handle_fishing_zones_input(db, phone, text, lat, lon, lang, record)
        if record.state == MENU_STATE_AWAITING_LOCATION_CHECK:
            return await self._handle_location_check(db, phone, text, lat, lon, lang, profile_name)
        if record.state == MENU_STATE_AWAITING_AI_QUESTION:
            return await self._handle_ai_question(db, phone, text, lang)
        if record.state == MENU_STATE_AWAITING_SOS_CONFIRM:
            return await self._handle_sos_confirm(
                db, phone, lowered, text, lat, lon, lang, profile_name, messaging=messaging
            )
        if record.state == MENU_STATE_SOS_ACTIVE:
            return await self._handle_sos_active(
                db, phone, text, lat, lon, lang, record, messaging=messaging
            )

        await self._store.set(phone, state=MENU_STATE_MAIN_MENU, lang=lang, context={}, db=db)
        return get_main_menu_text(lang)

    async def _handle_language_selection(
        self,
        db: AsyncSession,
        phone: str,
        text: str,
        record: ConversationStateRecord,
    ) -> str:
        chosen = parse_language_choice(text)
        if chosen is None:
            return get_phrase("invalid_language", record.lang or "en")

        await self._sync_user_language(db, phone, chosen)
        await self._store.set(phone, state=MENU_STATE_MAIN_MENU, lang=chosen, context={}, db=db)
        return get_main_menu_text(chosen)

    async def _handle_main_menu(
        self, db: AsyncSession, phone: str, choice: str, lang: str
    ) -> str:
        if choice == "1":
            site_items = await self._site_choices(db, lang, limit=10)
            if not site_items:
                return get_phrase("service_error", lang)
            await self._store.set(
                phone,
                state=MENU_STATE_AWAITING_HARBOUR,
                lang=lang,
                context={"sites": site_items},
                db=db,
            )
            lines = [get_phrase("pick_harbour", lang), ""]
            for idx, item in enumerate(site_items, start=1):
                lines.append(f"{idx}. {item['name']} ({item['district']})")
            return "\n".join(lines)

        if choice == "2":
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_LOCATION_CHECK, lang=lang, context={}, db=db
            )
            return get_phrase("ask_location", lang)

        if choice == "3":
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_AI_QUESTION, lang=lang, context={}, db=db
            )
            return get_phrase("ask_ai", lang)

        if choice == "4":
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_SOS_CONFIRM, lang=lang, context={}, db=db
            )
            return get_phrase("sos_confirm", lang)

        if choice == "5":
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_LANGUAGE, lang=None, context={}, db=db
            )
            return LANGUAGE_PROMPT

        if choice == "6":
            site_items = await self._site_choices(db, lang, limit=3)
            await self._store.set(
                phone,
                state=MENU_STATE_AWAITING_FISHING_ZONES,
                lang=lang,
                context={"sites": site_items},
                db=db,
            )
            lines = [get_phrase("ask_fishing_zone", lang), ""]
            for idx, item in enumerate(site_items, start=1):
                lines.append(f"{idx}. {item['name']} ({item['district']})")
            lines.append("")
            lines.append("_Reply 0 for Main Menu._")
            return "\n".join(lines)

        return f"{get_phrase('invalid_menu', lang)}\n\n{get_main_menu_text(lang)}"

    async def _site_choices(
        self, db: AsyncSession, lang: str, *, limit: int = 10
    ) -> list[dict[str, object]]:
        sites = await self._advisory.list_sites(db, limit=limit)
        return [
            {
                "id": str(site.id),
                "name": self._site_display_name(site, lang),
                "district": site.district,
                "lat": float(site.lat),
                "lon": float(site.lon),
            }
            for site in sites
        ]

    async def _handle_fishing_zones_input(
        self,
        db: AsyncSession,
        phone: str,
        text: str,
        lat: float | None,
        lon: float | None,
        lang: str,
        record: ConversationStateRecord,
    ) -> str:
        coords = _extract_coordinates(text, lat, lon)
        header_label = ""
        if coords is None:
            sites_ctx: list[dict[str, object]] = list(record.context.get("sites") or [])
            if not sites_ctx:
                sites_ctx = await self._site_choices(db, lang, limit=3)
            selected: dict[str, object] | None = None
            if text.strip().isdigit():
                idx = int(text.strip()) - 1
                if 0 <= idx < len(sites_ctx):
                    selected = sites_ctx[idx]
            else:
                needle = text.strip().casefold()
                selected = next(
                    (
                        item
                        for item in sites_ctx
                        if needle and needle in str(item["name"]).casefold()
                    ),
                    None,
                )
            if selected is None:
                return get_phrase("invalid_harbour", lang)
            coords = (float(selected["lat"]), float(selected["lon"]))  # type: ignore[arg-type]
            header_label = str(selected["name"])

        q_lat, q_lon = coords
        zones = await self._fishing_zones.find_nearby_zones(
            db, lat=q_lat, lon=q_lon, radius_km=60.0
        )
        if not zones:
            return get_phrase("no_fishing_zones", lang)

        top = zones[:3]
        title = (
            f"🐟 *Top Fish Aggregation Zones near {header_label}*"
            if header_label
            else f"🐟 *Top Fish Aggregation Zones near `{q_lat:.3f}, {q_lon:.3f}`*"
        )
        clearance_badge = {
            "SAFE_TO_FISH": "🟢 GO / SAFE",
            "CAUTION_REQUIRED": "🟡 CAUTION",
            "RESTRICTED_NO_GO": "🔴 NO-GO / RESTRICTED",
        }
        lines = [title, ""]
        for idx, z in enumerate(top, start=1):
            sp = ", ".join(z.target_species[:3]) or "Pelagic fish"
            status_txt = clearance_badge.get(z.safety_clearance, z.harbour_risk)
            lines.append(
                f"{idx}. *{z.name}* ({z.zone_type} · {z.confidence_label})\n"
                f"   📏 {z.distance_km:.1f} km | 🧭 {z.bearing_deg:.0f}° | {status_txt}\n"
                f"   🐟 {sp}"
            )
            if z.safety_warning and z.safety_clearance == "RESTRICTED_NO_GO":
                lines.append(f"   ⚠️ {z.safety_warning}")

        lines.extend(
            [
                "",
                get_phrase("guidance_disclaimer", lang),
                "_Pick another harbour/pin, or reply 0 for Main Menu._",
            ]
        )
        del phone
        return "\n".join(lines)

    async def _handle_harbour_choice(
        self,
        db: AsyncSession,
        phone: str,
        text: str,
        lang: str,
        record: ConversationStateRecord,
    ) -> str:
        sites_ctx: list[dict[str, str]] = list(record.context.get("sites") or [])
        if not sites_ctx:
            fresh_sites = await self._advisory.list_sites(db, limit=10)
            sites_ctx = [
                {
                    "id": str(s.id),
                    "name": self._site_display_name(s, lang),
                    "district": s.district,
                }
                for s in fresh_sites
            ]

        selected: dict[str, str] | None = None
        if text.strip().isdigit():
            idx = int(text.strip()) - 1
            if 0 <= idx < len(sites_ctx):
                selected = sites_ctx[idx]
        else:
            needle = text.strip().casefold()
            selected = next(
                (item for item in sites_ctx if needle and needle in item["name"].casefold()),
                None,
            )

        if selected is None:
            return get_phrase("invalid_harbour", lang)

        site_uuid = UUID(selected["id"])
        status = await self._advisory.get_site_status(db, site_uuid, lang=_db_lang(lang))
        forecasts = await self._advisory.get_site_forecasts(db, site_uuid)
        slot = status.current_status
        emoji = _RISK_EMOJI.get(slot.risk_level, "⚪")
        reason = slot.reasons_localized[0] if slot.reasons_localized else slot.risk_level

        metrics: list[str] = []
        if forecasts:
            f0 = forecasts[0]
            if f0.wave_height_m is not None:
                metrics.append(f"🌊 Wave: *{f0.wave_height_m:.1f} m*")
            if f0.wind_speed_ms is not None:
                wind_kt = f0.wind_speed_ms * 1.94384
                metrics.append(f"💨 Wind: *{wind_kt:.0f} kt*")

        lines = [
            f"⚓ *{selected['name']}* ({selected['district']})",
            f"Status: {emoji} *{slot.risk_level}*",
        ]
        if metrics:
            lines.append(" | ".join(metrics))
        lines.extend(
            [
                f"Advisory: {reason}",
                f"Source: {slot.source}",
                "",
                get_phrase("guidance_disclaimer", lang),
                "_Reply another number for another harbour, or 0 for Main Menu._",
            ]
        )
        return "\n".join(lines)

    async def _handle_location_check(
        self,
        db: AsyncSession,
        phone: str,
        text: str,
        lat: float | None,
        lon: float | None,
        lang: str,
        profile_name: str | None,
    ) -> str:
        coords = _extract_coordinates(text, lat, lon)
        if coords is None:
            return get_phrase("invalid_location", lang)

        c_lat, c_lon = coords
        user = await self._find_user(db, phone)
        geofence = await self._geofence.check_point(db, c_lat, c_lon)

        if geofence.in_restricted_zone and geofence.zones:
            zone_names = ", ".join(str(z.get("name", "Restricted")) for z in geofence.zones[:3])
            zone_line = f"⚠️ *BORDER / RESTRICTED ZONE ALERT*: Inside {zone_names}"
        else:
            zone_line = "✅ Outside active restricted / border zones."

        lines = [
            f"📍 Location: `{c_lat:.4f}, {c_lon:.4f}`",
            zone_line,
        ]

        try:
            route = await self._routing.compute_safe_route(
                db,
                user_id=user.id if user else None,
                lat=c_lat,
                lon=c_lon,
                lang=_db_lang(lang),
            )
            dest = route.nearest_safe_location
            lines.extend(
                [
                    f"⚓ Nearest Safe Harbour: *{dest.name}*",
                    (
                        f"🧭 Distance: *{route.distance_km:.1f} km*"
                        f" | Bearing: *{route.bearing_deg:.0f}°*"
                    ),
                    f"🗺️ Map: https://maps.google.com/?q={dest.lat},{dest.lon}",
                ]
            )
        except NotFoundError:
            lines.append("⚓ Safe harbour route data unavailable in this region.")

        del profile_name
        lines.extend(
            [
                "📞 Indian Coast Guard: *1554*",
                get_phrase("guidance_disclaimer", lang),
                "_Send another location pin, or reply 0 for Main Menu._",
            ]
        )
        return "\n".join(lines)

    async def _handle_ai_question(
        self, db: AsyncSession, phone: str, text: str, lang: str
    ) -> str:
        if not text:
            return get_phrase("ask_ai", lang)

        user = await self._find_user(db, phone)
        try:
            result = await self._rag.handle_text_query(
                db,
                text,
                lang=lang,
                channel="WHATSAPP",
                user=user,
                site_id=user.home_site_id if user is not None else None,
                with_tts=False,
            )
            answer = (result.answer or "").strip()[:1350]
            if not answer:
                answer = get_phrase("service_error", lang)
            return f"{answer}\n\n_Reply 0 for Main Menu, or ask another question._"
        except Exception as exc:  # noqa: BLE001 — keep webhook task resilient
            logger.exception("WhatsApp AI query failed (%s)", type(exc).__name__)
            return get_phrase("service_error", lang)

    async def _handle_sos_confirm(
        self,
        db: AsyncSession,
        phone: str,
        lowered: str,
        raw_text: str,
        lat: float | None,
        lon: float | None,
        lang: str,
        profile_name: str | None,
        *,
        messaging: MessagingProvider | None = None,
    ) -> str:
        coords = _extract_coordinates(raw_text, lat, lon)
        if coords is None and lowered not in _SOS_CONFIRM_WORDS:
            return get_phrase("sos_confirm", lang)

        user = await self._get_or_create_user(db, phone, lang, profile_name=profile_name)
        s_lat, s_lon = coords if coords is not None else (None, None)
        note = (
            "WhatsApp SOS (GPS pin)"
            if coords is not None
            else "WhatsApp SOS triggered without GPS pin"
        )
        # Leave the confirmation step before sending: waiting for delivery status takes
        # seconds, and a repeated YES in that time must not raise a second SOS.
        done = self._sos_in_flight[phone] = asyncio.Event()
        try:
            await self._store.set(
                phone, state=MENU_STATE_SOS_ACTIVE, lang=lang, context={}, db=db
            )
            sos_out = await self._sos.trigger_sos(
                db,
                user,
                SosTriggerIn(lat=s_lat, lon=s_lon, note=note),
                messaging=messaging,
            )
            await self._store.set(
                phone,
                state=MENU_STATE_SOS_ACTIVE,
                lang=lang,
                context={"sos_id": str(sos_out.id)},
                db=db,
            )
        except Exception:
            await self._store.set(
                phone, state=MENU_STATE_AWAITING_SOS_CONFIRM, lang=lang, context={}, db=db
            )
            raise
        finally:
            self._sos_in_flight.pop(phone, None)
            done.set()
        return format_sos_reply(
            notified=sos_out.notified_contacts_count, lat=s_lat, lon=s_lon, lang=lang
        )

    async def _handle_sos_active(
        self,
        db: AsyncSession,
        phone: str,
        text: str,
        lat: float | None,
        lon: float | None,
        lang: str,
        record: ConversationStateRecord,
        *,
        messaging: MessagingProvider | None = None,
    ) -> str:
        """A location sent while SOS is active goes to the emergency contacts."""
        coords = _extract_coordinates(text, lat, lon)
        sos_id = record.context.get("sos_id")
        user = await self._find_user(db, phone) if coords is not None and sos_id else None
        if coords is None or user is None or not sos_id:
            return f"{get_phrase('sos_active', lang)}\n{get_phrase('sos_call_now', lang)}"
        sos_out = await self._sos.update_location(
            db, user, UUID(str(sos_id)), coords[0], coords[1], messaging=messaging
        )
        return format_sos_reply(
            notified=sos_out.notified_contacts_count, lat=coords[0], lon=coords[1], lang=lang
        )

    async def _cancel_active_sos(
        self,
        db: AsyncSession,
        phone: str,
        record: ConversationStateRecord,
        *,
        messaging: MessagingProvider | None = None,
    ) -> str:
        lang = record.lang or "en"
        user = await self._find_user(db, phone)
        sos_id_str = record.context.get("sos_id")
        warning = ""
        if user is not None and sos_id_str:
            with contextlib.suppress(NotFoundError):
                sos_out = await self._sos.cancel_sos(
                    db, user, UUID(str(sos_id_str)), messaging=messaging
                )
                if (sos_out.cancel_notified_contacts_count or 0) < sos_out.notified_contacts_count:
                    warning = f"\n\n{get_phrase('sos_cancel_not_sent', lang)}"
        await self._store.set(phone, state=MENU_STATE_MAIN_MENU, lang=lang, context={}, db=db)
        return get_phrase("sos_cancelled", lang) + warning

    @staticmethod
    def _site_display_name(site: object, lang: str) -> str:
        if lang == "kn" and getattr(site, "name_kn", None):
            return str(site.name_kn)  # type: ignore[attr-defined]
        if lang == "hi" and getattr(site, "name_hi", None):
            return str(site.name_hi)  # type: ignore[attr-defined]
        return str(getattr(site, "name", "Harbour"))

    @staticmethod
    async def _find_user(db: AsyncSession, phone: str) -> User | None:
        return await db.scalar(select(User).where(User.phone_number == phone))

    @staticmethod
    async def _sync_user_language(db: AsyncSession, phone: str, lang: str) -> None:
        user = await db.scalar(select(User).where(User.phone_number == phone))
        if user is None:
            return
        target = _db_lang(lang)
        if user.language != target:
            user.language = target
            await db.commit()

    @staticmethod
    async def _get_or_create_user(
        db: AsyncSession, phone: str, lang: str, *, profile_name: str | None = None
    ) -> User:
        user = await db.scalar(select(User).where(User.phone_number == phone))
        if user is not None:
            return user

        clean_name = (profile_name or "").strip()[:100] or None
        user = User(
            phone_number=phone,
            display_name=clean_name,
            language=_db_lang(lang),
            consent_phone_at=datetime.now(UTC),
        )
        db.add(user)
        try:
            await db.commit()
            await db.refresh(user)
            return user
        except IntegrityError:
            await db.rollback()
            existing = await db.scalar(select(User).where(User.phone_number == phone))
            if existing is None:
                raise
            return existing
