# FILE:                  backend/app/whatsapp/flows_safety.py
# PURPOSE:               Handles WhatsApp safety Q&A (status, fish zones, blooms, RAG), interactive SOS menu, emergency contact opt-in, trip check-in, and safe-route GPS pins.
# FEATURES:              Status Q&A (F1, F23), Voice/RAG Q&A (F5, F6), Fish/Bloom queries (F10, F15), SOS menu (F16-F21, F24), Opt-in (F18)
# TECH:                  Interactive WhatsApp buttons/lists, `advisory/service.py`, `safety/sos.py`, `safety/routing.py`, `safety/trips.py`, `safety/helplines.py`, `voice_rag/service.py`.
# CONTENTS TO IMPLEMENT:
#   - `async def handle_safety_qa(db, user: User, msg_text: str, reply_as_voice: bool, messaging: MessagingProvider) -> None`
#     (routes via `voice_rag/service.py` / `advisory/service.py`; reads strictly from `status_cache` and returns localized `NO_DATA` if missing/stale; includes `source` & `last_updated`)
#   - `async def send_sos_menu(phone: str, lang: str, messaging: MessagingProvider) -> None`
#     (interactive menu: 1) Call Coast Guard/helpline, 2) Manage emergency contacts, 3) Route to safer location, plus Direct SOS trigger/cancel)
#   - `async def handle_sos_menu_selection(db, session, user, selection_id: str, messaging) -> ConversationState`
#     (dispatches helplines list, contact add/list/remove prompts, transitions to `AWAITING_SAFE_ROUTE_PIN`, or triggers/cancels SOS)
#   - `async def handle_location_pin(db, session, user, lat: float, lon: float, messaging) -> ConversationState`
#     (if in SOS confirmation -> triggers `SosService.trigger_sos`; otherwise calls `SafeRoutingService.compute_safe_route` and sends concise guidance, map link, helplines, and `"guidance, not navigation"`)
#   - `async def handle_contact_opt_in_reply(db, phone: str, text: str, messaging) -> bool` (handles `"YES"` reply to activate `EmergencyContact`)
# INPUTS:                User messages, interactive selections, GPS location pins, `status_cache`, `helplines`, `safe_locations`.
# OUTPUTS:               Concise localized WhatsApp text/button/list or voice-note replies.
# CONNECTS TO:           app/whatsapp/state_machine.py, app/advisory/service.py, app/safety/*.py, app/satellite/*.py, app/voice_rag/service.py, app/users/service.py.
# DATA NOTES:            Every status Q&A reply must state `source` and `last_updated`; every safe-route reply must include `"guidance, not navigation"` and helpline numbers.
# GOTCHAS:               If `status_cache` is missing or older than `MAX_FORECAST_AGE_H`, MUST emit localized `NO_DATA`—never guess safety from RAG or satellite layers.
# TODO:                  1) Implement status/EO/RAG Q&A handler 2) Implement F24 SOS interactive menu & F18 contact add/remove/opt-in
#                        3) Implement F19 location-pin safe-route response and F16 SOS trigger/cancel.

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.templates import get_disclaimer
from app.core.protocols import InteractiveButton, ListRow, ListSection, MessagingProvider
from app.safety.routing import SafeRoutingService
from app.safety.schemas import SosTriggerIn
from app.safety.service import HelplineService, SosService
from app.users.models import User
from app.users.schemas import EmergencyContactCreateIn
from app.users.service import UserService, parse_opt_in_reply
from app.voice_rag.service import VoiceRagAssistantService
from app.whatsapp.menu_templates import format_sos_reply
from app.whatsapp.models import SessionState as ConversationState
from app.whatsapp.models import WhatsAppSession

_VOICE_RAG = VoiceRagAssistantService()
_HELPLINES = HelplineService()
_ROUTING = SafeRoutingService()
_SOS = SosService()
_USERS = UserService()

SOS_HELPLINES = "SOS_HELPLINES"
SOS_CONTACTS = "SOS_CONTACTS"
SOS_SAFE_ROUTE = "SOS_SAFE_ROUTE"
SOS_TRIGGER = "SOS_TRIGGER"
SOS_CANCEL = "SOS_CANCEL"
MENU_BACK = "MENU"

# (now active, preference updated) in the language the contact replied in.
_OPT_IN_ACKS: dict[str, tuple[str, str]] = {
    "en": (
        "You are now ACTIVE as an emergency contact. Send STOP anytime to opt out.",
        "Your emergency contact preference has been updated.",
    ),
    "hi": (
        "अब आप आपातकालीन संपर्क के रूप में सक्रिय हैं। हटने के लिए कभी भी STOP भेजें।",
        "आपकी आपातकालीन संपर्क पसंद अपडेट कर दी गई है।",
    ),
    "kn": (
        "ನೀವು ಈಗ ತುರ್ತು ಸಂಪರ್ಕವಾಗಿ ಸಕ್ರಿಯರಾಗಿದ್ದೀರಿ. ಹೊರಬರಲು ಯಾವಾಗ ಬೇಕಾದರೂ STOP ಕಳುಹಿಸಿ.",
        "ನಿಮ್ಮ ತುರ್ತು ಸಂಪರ್ಕ ಆಯ್ಕೆಯನ್ನು ನವೀಕರಿಸಲಾಗಿದೆ.",
    ),
}


async def handle_safety_qa(
    db: AsyncSession,
    user: User,
    msg_text: str,
    reply_as_voice: bool,
    messaging: MessagingProvider,
) -> None:
    """Answer safety, fish-zone, bloom, or RAG questions via VoiceRagAssistantService."""
    phone = user.phone_number or ""
    lang = user.language or "kn"
    result = await _VOICE_RAG.handle_text_query(
        db,
        msg_text,
        lang=lang,
        channel="WHATSAPP",
        user=user,
        site_id=user.home_site_id,
        with_tts=reply_as_voice,
    )
    await messaging.send_text(phone, result.answer[:1000])


async def send_sos_menu(
    phone: str, lang: str, messaging: MessagingProvider
) -> None:
    """Send interactive SOS & safety assistance menu."""
    del lang
    sections = [
        ListSection(
            title="Safety & SOS",
            rows=[
                ListRow(id=SOS_HELPLINES, title="Coast Guard / Helplines"),
                ListRow(id=SOS_SAFE_ROUTE, title="Route to Safe Harbour"),
                ListRow(id=SOS_CONTACTS, title="Emergency Contacts"),
                ListRow(id=SOS_TRIGGER, title="Send SOS Alert Now"),
                ListRow(id=SOS_CANCEL, title="Cancel Active SOS"),
                ListRow(id=MENU_BACK, title="Back to Main Menu"),
            ],
        )
    ]
    await messaging.send_interactive_list(
        phone,
        "Emergency & Safety Menu. Choose an option:",
        "Open Menu",
        sections,
    )


async def handle_sos_menu_selection(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    selection_id: str,
    messaging: MessagingProvider,
) -> ConversationState:
    """Handle interactive SOS menu actions and safe-route prompts."""
    phone = user.phone_number or ""
    lang = user.language or "kn"
    ctx: dict[str, Any] = dict(session.context_jsonb or {})
    sel = selection_id.strip()

    if sel == MENU_BACK:
        ctx.pop("awaiting_sos_pin", None)
        ctx.pop("awaiting_contact_add", None)
        session.context_jsonb = ctx
        return ConversationState.IDLE_MENU

    if sel == SOS_HELPLINES:
        helplines = await _HELPLINES.list_active_helplines(db, lang=lang)
        lines = [f"- {h.name}: {h.phone_number}" for h in helplines[:5]]
        body = "Official Helplines:\n" + ("\n".join(lines) if lines else "1554 (Coast Guard), 1093 (Coastal Police)")
        await messaging.send_text(phone, body)
        return ConversationState.SOS_MENU

    if sel == SOS_SAFE_ROUTE:
        ctx["awaiting_sos_pin"] = False
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            "Please share your GPS location pin using WhatsApp's Location attachment.",
        )
        return ConversationState.AWAITING_SAFE_ROUTE_PIN

    if sel == SOS_TRIGGER:
        ctx["awaiting_sos_pin"] = True
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            "Share your GPS location pin now to broadcast SOS to your active emergency contacts.",
        )
        return ConversationState.AWAITING_SAFE_ROUTE_PIN

    if sel == SOS_CANCEL:
        ctx.pop("awaiting_sos_pin", None)
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            "If you triggered an SOS in the web app, cancel it there or contact your family directly.",
        )
        return ConversationState.SOS_MENU

    if sel == SOS_CONTACTS:
        ctx["awaiting_contact_add"] = True
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            "To add an emergency contact, reply with: Name, +91XXXXXXXXXX",
        )
        return ConversationState.SOS_MENU

    if ctx.get("awaiting_contact_add") and "," in sel:
        name_part, phone_part = [p.strip() for p in sel.split(",", 1)]
        await _USERS.add_emergency_contact(
            db,
            user,
            EmergencyContactCreateIn(name=name_part, phone_number=phone_part),
            messaging=messaging,
        )
        ctx.pop("awaiting_contact_add", None)
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            f"Opt-in request sent to {name_part}. They must reply YES to become active.",
        )
        return ConversationState.SOS_MENU

    await send_sos_menu(phone, lang, messaging)
    return ConversationState.SOS_MENU


async def handle_location_pin(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    lat: float,
    lon: float,
    messaging: MessagingProvider,
) -> ConversationState:
    """Handle GPS location pins for either SOS broadcast or safe-harbour routing."""
    phone = user.phone_number or ""
    lang = user.language or "kn"
    ctx: dict[str, Any] = dict(session.context_jsonb or {})

    if ctx.pop("awaiting_sos_pin", False):
        session.context_jsonb = ctx
        sos_out = await _SOS.trigger_sos(
            db, user, SosTriggerIn(lat=lat, lon=lon), messaging=messaging
        )
        disc = get_disclaimer("not_epirb_vhf", lang)
        await messaging.send_text(
            phone,
            format_sos_reply(
                notified=sos_out.notified_contacts_count, lat=lat, lon=lon, lang=lang
            )
            + f"\n{disc}",
        )
        return ConversationState.IDLE_MENU

    route = await _ROUTING.compute_safe_route(
        db, user_id=user.id, lat=lat, lon=lon, lang=lang
    )
    disc = get_disclaimer("guidance_not_navigation", lang)
    helpline_str = ", ".join(f"{h.name}: {h.phone_number}" for h in route.helplines[:2])
    body = (
        f"Nearest safe harbour: {route.nearest_safe_location.name} "
        f"({route.distance_km:.1f} km, {route.bearing_deg:.0f} deg).\n"
        f"Helplines: {helpline_str}\n{disc}"
    )
    await messaging.send_interactive_buttons(
        phone,
        body,
        [InteractiveButton(id=MENU_BACK, title="Main Menu")],
    )
    return ConversationState.IDLE_MENU


async def handle_contact_opt_in_reply(
    db: AsyncSession,
    phone: str,
    text: str,
    messaging: MessagingProvider,
) -> bool:
    """Handle YES/NO/STOP opt-in replies from invited emergency contacts."""
    handled = await _USERS.handle_contact_opt_in_reply(db, phone, text)
    parsed = parse_opt_in_reply(text)
    if handled and parsed is not None:
        decision, lang = parsed
        accepted, updated = _OPT_IN_ACKS[lang]
        await messaging.send_text(phone, accepted if decision == "YES" else updated)
    return handled

