# FILE:                  backend/app/whatsapp/state_machine.py
# PURPOSE:               Finite-state machine orchestrating all WhatsApp conversations and gracefully routing free text, voice notes, and GPS pins from any state.
# FEATURES:              WhatsApp sign-up (F22), Safety Q&A (F23), SOS menu (F24), Account changes (F25), Web login (F26)
# TECH:                  PostgreSQL-backed FSM (`whatsapp_sessions`), `voice_rag/speech.py`, `voice_rag/intent.py`, modular flow handlers.
# CONTENTS TO IMPLEMENT:
#   - `ConversationState(str, Enum)`: `NEW_USER`, `IDLE_MENU`, `SAFETY_QA`, `SOS_MENU`, `AWAITING_SAFE_ROUTE_PIN`, `ACCOUNT_MENU`, `NUMBER_CHANGE_2FA`, `WEB_LOGIN_CODE`
#   - `class WhatsAppStateMachine`:
#     * `async def handle_inbound(db, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> None`:
#       1. Load or create `User` & `WhatsAppSession`, update `last_inbound_at`
#       2. Check global interrupts first: contact opt-in `YES`/`NO` reply (F18), web login one-time code match (F26), or direct SOS keyword/button
#       3. If `msg_type == "audio"`: download media -> STT (`voice_rag/speech.py`) -> process transcribed text & optionally reply with TTS voice note
#       4. If `msg_type == "location"`: route directly to `flows_safety.handle_location_pin(...)` (F19 safe route or F16 SOS) regardless of current state
#       5. Dispatch by `session.state` to `flows_onboarding`, `flows_safety`, or `flows_account`; fallback on free text via `voice_rag/intent.py`
#       6. Persist updated `session.state` and `context_jsonb`
#     * `async def send_main_menu(phone, lang, messaging)` (concise ~3-line reply + interactive reply buttons/list)
# INPUTS:                `InboundWhatsAppMessage` from `webhook.py`, `whatsapp_sessions`, `voice_rag` STT/intent/RAG services.
# OUTPUTS:               Updated `whatsapp_sessions` state and concise interactive/text/voice WhatsApp replies.
# CONNECTS TO:           app/whatsapp/models.py, app/whatsapp/flows_onboarding.py, app/whatsapp/flows_safety.py, app/whatsapp/flows_account.py, app/voice_rag/service.py, app/users/service.py.
# DATA NOTES:            Keep every WhatsApp text message concise (~3 short lines) and prefer interactive buttons/lists over free-text prompts.
# GOTCHAS:               Handle free text, voice notes, and location pins gracefully from ANY state—a fisherman in distress might send a GPS pin or voice SOS while mid-onboarding.
# TODO:                  1) Implement global interrupt checks (opt-in `YES`, login code, location pin, audio STT)
#                        2) Implement state dispatcher across `flows_onboarding`, `flows_safety`, `flows_account` 3) Persist state transitions atomically.
# FILE:                  backend/app/whatsapp/state_machine.py
# PURPOSE:               Finite-state machine orchestrating all WhatsApp conversations and gracefully routing free text, voice notes, and GPS pins from any state.
# FEATURES:              WhatsApp sign-up (F22), Safety Q&A (F23), SOS menu (F24), Account changes (F25), Web login (F26)
# TECH:                  PostgreSQL-backed FSM (`whatsapp_sessions`), `voice_rag/speech.py`, `voice_rag/intent.py`, modular flow handlers.
# CONTENTS TO IMPLEMENT:
#   - `ConversationState(str, Enum)`: `NEW_USER`, `IDLE_MENU`, `SAFETY_QA`, `SOS_MENU`, `AWAITING_SAFE_ROUTE_PIN`, `ACCOUNT_MENU`, `NUMBER_CHANGE_2FA`, `WEB_LOGIN_CODE`
#   - `class WhatsAppStateMachine`:
#     * `async def handle_inbound(db, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> None`:
#       1. Load or create `User` & `WhatsAppSession`, update `last_inbound_at`
#       2. Check global interrupts first: contact opt-in `YES`/`NO` reply (F18), web login one-time code match (F26), or direct SOS keyword/button
#       3. If `msg_type == "audio"`: download media -> STT (`voice_rag/speech.py`) -> process transcribed text & optionally reply with TTS voice note
#       4. If `msg_type == "location"`: route directly to `flows_safety.handle_location_pin(...)` (F19 safe route or F16 SOS) regardless of current state
#       5. Dispatch by `session.state` to `flows_onboarding`, `flows_safety`, or `flows_account`; fallback on free text via `voice_rag/intent.py`
#       6. Persist updated `session.state` and `context_jsonb`
#     * `async def send_main_menu(phone, lang, messaging)` (concise ~3-line reply + interactive reply buttons/list)
# INPUTS:                `InboundWhatsAppMessage` from `webhook.py`, `whatsapp_sessions`, `voice_rag` STT/intent/RAG services.
# OUTPUTS:               Updated `whatsapp_sessions` state and concise interactive/text/voice WhatsApp replies.
# CONNECTS TO:           app/whatsapp/models.py, app/whatsapp/flows_onboarding.py, app/whatsapp/flows_safety.py, app/whatsapp/flows_account.py, app/voice_rag/service.py, app/users/service.py.
# DATA NOTES:            Keep every WhatsApp text message concise (~3 short lines) and prefer interactive buttons/lists over free-text prompts.
# GOTCHAS:               Handle free text, voice notes, and location pins gracefully from ANY state—a fisherman in distress might send a GPS pin or voice SOS while mid-onboarding.
# TODO:                  1) Implement global interrupt checks (opt-in `YES`, login code, location pin, audio STT)
#                        2) Implement state dispatcher across `flows_onboarding`, `flows_safety`, `flows_account` 3) Persist state transitions atomically.
#
# ---- EXTRA NOTES (added during implementation, version 2) ----
# DECISIONS
#   * `ConversationState` is an alias of `models.SessionState` (same members), so the flows can import it from
#     `app.whatsapp.models` without a circular import on this module.
#   * Voice SOS is NOT enabled. A voice note is transcribed here (STT) and then handled like ordinary text; the interrupt
#     checks, including SOS keywords, are skipped for it (see `TODO(voice-SOS)`). The state machine passes
#     `reply_as_voice=True` to `flows_safety.handle_safety_qa`; creating the TTS voice reply is that flow's job.
#   * SOS: the keyword or the `SOS` button opens `SOS_MENU` (`send_sos_menu`). Everything after that (the "Send SOS" pin
#     confirmation, cancel, helplines, contacts) lives in `flows_safety.handle_sos_menu_selection`/`handle_location_pin`.
#   * Interrupt order differs slightly from steps 1-2 on purpose:
#       a) BEFORE a User exists: a 6-digit number-change code, and contact opt-in replies. The new number of a change
#          request and an emergency contact are not users, and `UserService` says confirmation must run before
#          `get_or_create_by_phone`, otherwise those numbers would get their own account.
#       b) AFTER the User is loaded: SOS keyword/button, then `LOGIN <code>`, then `MENU`.
#   * Plain-text YES/NO/STOP only counts as an opt-in reply in NEW_USER or IDLE_MENU, so a YES typed inside another flow
#     is never swallowed. Template button taps always count. The reply itself is handled by
#     `flows_safety.handle_contact_opt_in_reply`, which also sends the acknowledgement.
#   * Web login: `LOGIN <code>` stores the code in `context_jsonb` (keys `web_login_code`, `web_login_prev_state`),
#     moves to `WEB_LOGIN_CODE` and asks "Is this you?". Only the "Yes" button calls
#     `flows_onboarding.handle_web_login_code`, which protects against someone tricking a user into approving a stranger's
#     login. The code sits unhashed in the session row for a few minutes and is removed as soon as it is used or denied.
#   * Number-change codes are confirmed here (before user creation); `flows_account.handle_number_change_flow` only
#     collects the new number and handles cancel. The swap after the cooling-off period (and the notice to the old
#     number) is done by `UserService.finalize_due_number_changes`, which MUST be scheduled in `jobs/safety_jobs.py`.
#   * `last_inbound_at` only moves forward (retries and out-of-order deliveries cannot shrink the 24h window).
#   * `_ReplyChannel` wraps the provider for each inbound message and injects `session.last_inbound_at` into every
#     free-form send, so flows can call plain `messaging.send_text(to, body)`.
#   * SOS keywords: whole-message match (case-insensitive, edge punctuation ignored). Default is "sos"; pass kn/hi words
#     through the constructor once their config location is decided. Nothing is matched as a substring.
#   * Per-user ordering uses an in-process asyncio lock; it does NOT cover several uvicorn workers handling one user.
#   * User-facing strings used by this module are inline in `_TEXT`. TODO: move to message_templates.yaml; native-speaker review.
#
# FLOW FUNCTIONS CALLED (names and signatures taken from the flow files' comment blocks)
#   flows_onboarding.handle_onboarding_step(db, session, user, msg, messaging) -> ConversationState     # state NEW_USER
#   flows_onboarding.handle_web_login_code(db, user, code_text, messaging) -> bool                      # after the "Yes, it's me" tap
#   flows_account.send_account_menu(phone, lang, messaging) -> None                                     # tap MENU_ACCOUNT, then state ACCOUNT_MENU
#   flows_account.handle_account_action(db, session, user, msg, messaging) -> ConversationState         # state ACCOUNT_MENU, and tap WEB_LOGIN_REVOKE
#   flows_account.handle_number_change_flow(db, session, user, msg, messaging) -> ConversationState     # state NUMBER_CHANGE_2FA, and taps NUMBER_CHANGE_CONFIRM/CANCEL
#   flows_safety.handle_safety_qa(db, user, msg_text, reply_as_voice, messaging) -> None                # free text in IDLE_MENU / SAFETY_QA
#   flows_safety.send_sos_menu(phone, lang, messaging) -> None                                          # SOS interrupt, or text typed in SOS states
#   flows_safety.handle_sos_menu_selection(db, session, user, selection_id, messaging) -> ConversationState   # taps in SOS_MENU / AWAITING_SAFE_ROUTE_PIN
#   flows_safety.handle_location_pin(db, session, user, lat, lon, messaging) -> ConversationState       # any state
#   flows_safety.handle_contact_opt_in_reply(db, phone, text, messaging) -> bool                        # YES / NO / STOP, or the template buttons
#   Interactive ids owned by this module: MENU, MENU_SAFETY_QA, MENU_ACCOUNT, SOS, CONTACT_OPTIN_YES, CONTACT_OPTIN_NO,
#   WEB_LOGIN_CONFIRM, WEB_LOGIN_DENY. The id "SOS" is reserved for the interrupt; the SOS menu must use other ids.
#   The state machine only sends the main menu, and only when a handler moves the session INTO IDLE_MENU from another
#   state (or the user taps/types MENU). Handlers send their own replies and must NOT import this module.

# ruff: noqa: E501

"""WhatsApp conversation state machine."""

from __future__ import annotations

import asyncio
import logging
import re
import weakref
from collections.abc import Iterable, MutableMapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import get_settings
from app.core.protocols import (
    InteractiveButton,
    ListSection,
    MessagingProvider,
    SendResult,
    STTProvider,
)
from app.users.models import NumberChangeRequest, User
from app.users.service import UserService, UserServiceError
from app.whatsapp import flows_account, flows_onboarding, flows_safety
from app.whatsapp.menu_engine import WhatsAppMenuEngine
from app.whatsapp.models import SessionState, WhatsAppSession
from app.whatsapp.schemas import InboundWhatsAppMessage

logger = logging.getLogger(__name__)

__all__ = [
    "ConversationState",
    "WhatsAppMenuEngine",
    "WhatsAppStateMachine",
    "DEFAULT_SOS_KEYWORDS",
]

# Same members as SessionState (see EXTRA NOTES).
ConversationState = SessionState

DEFAULT_SOS_KEYWORDS: frozenset[str] = frozenset({"sos"})

_SUPPORTED_TYPES = frozenset({"text", "interactive", "button", "audio", "location"})
_NUMBER_CHANGE_PAYLOADS = frozenset({"NUMBER_CHANGE_CONFIRM", "NUMBER_CHANGE_CANCEL"})
_ACCOUNT_PAYLOADS = frozenset({"WEB_LOGIN_REVOKE"})
_OPT_IN_PAYLOADS = {"CONTACT_OPTIN_YES": "YES", "CONTACT_OPTIN_NO": "NO"}
_OPT_IN_TEXTS = frozenset({"YES", "NO", "STOP"})
_OPT_IN_TEXT_STATES = frozenset({SessionState.NEW_USER.value, SessionState.IDLE_MENU.value})
_WEB_LOGIN_CONFIRM = "WEB_LOGIN_CONFIRM"
_WEB_LOGIN_DENY = "WEB_LOGIN_DENY"

_NUMBER_CODE_RE = re.compile(r"\d{6}")  # matches the 6-digit codes UserService generates
_LOGIN_RE = re.compile(r"LOGIN\s+([A-Za-z0-9]{8})", re.IGNORECASE)  # deep link text is "LOGIN <8-char code>"
_EDGE_PUNCTUATION = " \t\r\n.,!?;:\"'’‘“”।"


def _norm(text: str | None) -> str:
    """Casefold and trim edge punctuation. Never strips inside the word (Kannada/Hindi vowel signs are not word characters)."""
    return (text or "").strip(_EDGE_PUNCTUATION).casefold()


# --------------------------------------------------------------------------------------
# Inline strings (TODO: move to message_templates.yaml; native-speaker review needed)
# --------------------------------------------------------------------------------------
_TEXT: dict[str, dict[str, str]] = {
    "menu_body": {
        "en": "How can I help you?\nTap an option below.",
        "kn": "ನಾನು ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?\nಕೆಳಗಿನ ಆಯ್ಕೆಯನ್ನು ಒತ್ತಿ.",
        "hi": "मैं आपकी कैसे मदद कर सकता हूँ?\nनीचे एक विकल्प दबाएं।",
    },
    "btn_safety": {"en": "Ask a question", "kn": "ಪ್ರಶ್ನೆ ಕೇಳಿ", "hi": "सवाल पूछें"},
    "btn_account": {"en": "My account", "kn": "ನನ್ನ ಖಾತೆ", "hi": "मेरा खाता"},
    "ask_question": {
        "en": "Ask me about sea conditions, fishing zones or safety. Type MENU to go back.",
        "kn": "ಸಮುದ್ರ ಸ್ಥಿತಿ, ಮೀನುಗಾರಿಕೆ ವಲಯ ಅಥವಾ ಸುರಕ್ಷತೆಯ ಬಗ್ಗೆ ಕೇಳಿ. ಹಿಂತಿರುಗಲು MENU ಎಂದು ಟೈಪ್ ಮಾಡಿ.",
        "hi": "समुद्र की स्थिति, मछली पकड़ने के क्षेत्र या सुरक्षा के बारे में पूछें। वापस जाने के लिए MENU लिखें।",
    },
    "code_ok": {
        "en": "Code confirmed.",
        "kn": "ಕೋಡ್ ದೃಢೀಕರಿಸಲಾಗಿದೆ.",
        "hi": "कोड की पुष्टि हो गई।",
    },
    "code_ok_both": {
        "en": "Both numbers are confirmed. The change will complete after the waiting period.",
        "kn": "ಎರಡೂ ಸಂಖ್ಯೆಗಳನ್ನು ದೃಢೀಕರಿಸಲಾಗಿದೆ. ಕಾಯುವ ಅವಧಿಯ ನಂತರ ಬದಲಾವಣೆ ಪೂರ್ಣಗೊಳ್ಳುತ್ತದೆ.",
        "hi": "दोनों नंबर की पुष्टि हो गई। प्रतीक्षा अवधि के बाद बदलाव पूरा होगा।",
    },
    "code_bad": {
        "en": "The code is wrong or has expired.",
        "kn": "ಕೋಡ್ ತಪ್ಪಾಗಿದೆ ಅಥವಾ ಅವಧಿ ಮುಗಿದಿದೆ.",
        "hi": "कोड गलत है या समाप्त हो गया है।",
    },
    "web_login_ask": {
        "en": "Someone is trying to log in to the website with your number. Is this you?",
        "kn": "ವೆಬ್ ಪುಟಕ್ಕೆ ಲಾಗಿನ್ ಮಾಡಲು ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಬಳಸಿ ಯಾರೋ ಪ್ರಯತ್ನಿಸುತ್ತಿದ್ದಾರೆ. ಇದು ನೀವೇ?",
        "hi": "कोई आपके नंबर से वेबसाइट पर लॉगिन करने की कोशिश कर रहा है। क्या यह आप हैं?",
    },
    "web_login_yes": {"en": "Yes, it's me", "kn": "ಹೌದು, ನಾನೇ", "hi": "हाँ, मैं हूँ"},
    "web_login_no": {"en": "No", "kn": "ಇಲ್ಲ", "hi": "नहीं"},
    "web_login_cancelled": {
        "en": "Login cancelled. No one was signed in.",
        "kn": "ಲಾಗಿನ್ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ. ಯಾರನ್ನೂ ಸೈನ್ ಇನ್ ಮಾಡಿಲ್ಲ.",
        "hi": "लॉगिन रद्द किया गया। किसी को साइन इन नहीं किया गया।",
    },
    "web_login_failed": {
        "en": "This login code is wrong or has expired. Please start again on the website.",
        "kn": "ಈ ಲಾಗಿನ್ ಕೋಡ್ ತಪ್ಪಾಗಿದೆ ಅಥವಾ ಅವಧಿ ಮುಗಿದಿದೆ. ದಯವಿಟ್ಟು ವೆಬ್ ಪುಟದಲ್ಲಿ ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಿ.",
        "hi": "इस लॉगिन कोड की अवधि समाप्त हो गई है या यह गलत है। कृपया वेबसाइट पर फिर से शुरू करें।",
    },
    "voice_unavailable": {
        "en": "Voice notes are not available right now. Please send a text message.",
        "kn": "ಧ್ವನಿ ಸಂದೇಶಗಳು ಈಗ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಪಠ್ಯ ಸಂದೇಶ ಕಳುಹಿಸಿ.",
        "hi": "वॉइस नोट अभी उपलब्ध नहीं हैं। कृपया टेक्स्ट संदेश भेजें।",
    },
    "voice_failed": {
        "en": "I could not understand the voice note. Please try again or send text.",
        "kn": "ಧ್ವನಿ ಸಂದೇಶ ಅರ್ಥವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ ಅಥವಾ ಪಠ್ಯ ಕಳುಹಿಸಿ.",
        "hi": "वॉइस नोट समझ नहीं आया। कृपया फिर कोशिश करें या टेक्स्ट भेजें।",
    },
    "unsupported": {
        "en": "Please send text, a voice note or your location.",
        "kn": "ದಯವಿಟ್ಟು ಪಠ್ಯ, ಧ್ವನಿ ಸಂದೇಶ ಅಥವಾ ನಿಮ್ಮ ಸ್ಥಳ ಕಳುಹಿಸಿ.",
        "hi": "कृपया टेक्स्ट, वॉइस नोट या अपनी लोकेशन भेजें।",
    },
    "error": {
        "en": "Sorry, something went wrong. Please try again.",
        "kn": "ಕ್ಷಮಿಸಿ, ಏನೋ ತಪ್ಪಾಗಿದೆ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "hi": "क्षमा करें, कुछ गलत हो गया। कृपया फिर कोशिश करें।",
    },
}


def _t(key: str, lang: str | None) -> str:
    variants = _TEXT[key]
    return variants.get(lang or "") or variants["en"]


# --------------------------------------------------------------------------------------
# Reply channel: injects the 24h-window timestamp into free-form sends
# --------------------------------------------------------------------------------------
class _ReplyChannel(MessagingProvider):
    """Wraps the real provider for one inbound message. Flows use it like any MessagingProvider."""

    def __init__(self, inner: MessagingProvider, last_inbound_at: datetime | None) -> None:
        self._inner = inner
        self._last_inbound_at = last_inbound_at

    def _window(self, explicit: datetime | None) -> datetime | None:
        return explicit if explicit is not None else self._last_inbound_at

    async def send_text(
        self, to: str, body: str, session_last_inbound_at: datetime | None = None
    ) -> SendResult:
        return await self._inner.send_text(
            to, body, session_last_inbound_at=self._window(session_last_inbound_at)
        )

    async def send_interactive_buttons(
        self,
        to: str,
        body: str,
        buttons: Sequence[InteractiveButton],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._inner.send_interactive_buttons(
            to, body, buttons, session_last_inbound_at=self._window(session_last_inbound_at)
        )

    async def send_interactive_list(
        self,
        to: str,
        body: str,
        button_label: str,
        sections: Sequence[ListSection],
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._inner.send_interactive_list(
            to, body, button_label, sections, session_last_inbound_at=self._window(session_last_inbound_at)
        )

    async def send_template(
        self, to: str, template_name: str, lang: str, params: Sequence[str]
    ) -> SendResult:
        return await self._inner.send_template(to, template_name, lang, params)

    async def send_audio(
        self,
        to: str,
        audio_bytes: bytes,
        mime_type: str,
        session_last_inbound_at: datetime | None = None,
    ) -> SendResult:
        return await self._inner.send_audio(
            to, audio_bytes, mime_type, session_last_inbound_at=self._window(session_last_inbound_at)
        )

    async def download_media(self, media_id: str) -> tuple[bytes, str]:
        return await self._inner.download_media(media_id)


# --------------------------------------------------------------------------------------
# State machine
# --------------------------------------------------------------------------------------
class WhatsAppStateMachine:
    """Routes every inbound WhatsApp message. One instance can be shared by all requests."""

    def __init__(
        self,
        user_service: UserService | None = None,
        *,
        stt: STTProvider | None = None,
        sos_keywords: Iterable[str] | None = None,
    ) -> None:
        self._users = user_service or UserService()
        self._stt = stt
        extra = {_norm(k) for k in (sos_keywords or ()) if k and k.strip()}
        self._sos_keywords = frozenset(DEFAULT_SOS_KEYWORDS | extra)
        self._locks: weakref.WeakValueDictionary[str, asyncio.Lock] = weakref.WeakValueDictionary()

    # ---- entry point ---------------------------------------------------------------
    async def handle_inbound(
        self, db: AsyncSession, msg: InboundWhatsAppMessage, messaging: MessagingProvider
    ) -> None:
        """Process one message. Never raises: failures are logged and the user gets a generic reply."""
        key = msg.from_phone or msg.from_user_id or msg.wa_message_id
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        async with lock:
            try:
                await self._handle(db, msg, messaging)
            except Exception:
                await db.rollback()
                logger.exception("WhatsApp handler failed (wa_message_id=%s)", msg.wa_message_id)
                await self._send_error_reply(msg, messaging)

    async def send_main_menu(
        self,
        phone: str,
        lang: str,
        messaging: MessagingProvider,
        *,
        last_inbound_at: datetime | None = None,
    ) -> None:
        """Short prompt plus three reply buttons (WhatsApp's maximum)."""
        buttons = [
            InteractiveButton(id="SOS", title="SOS"),
            InteractiveButton(id="MENU_SAFETY_QA", title=_t("btn_safety", lang)),
            InteractiveButton(id="MENU_ACCOUNT", title=_t("btn_account", lang)),
        ]
        result = await messaging.send_interactive_buttons(
            phone, _t("menu_body", lang), buttons, session_last_inbound_at=last_inbound_at
        )
        self._log_failed_send(result, "main_menu")

    # ---- core flow -----------------------------------------------------------------
    async def _handle(
        self, db: AsyncSession, msg: InboundWhatsAppMessage, messaging: MessagingProvider
    ) -> None:
        # 1. Session first: it records the 24h window even if everything after this fails.
        session = await self._load_or_create_session(db, msg)
        if session.last_inbound_at is None or msg.timestamp > session.last_inbound_at:
            session.last_inbound_at = msg.timestamp
        await db.commit()

        phone = session.phone_number or msg.from_phone
        if not phone:
            # Users who hide their number cannot be answered through the phone-based provider interface yet.
            logger.warning("Inbound WhatsApp message has no phone number; cannot reply (wa_message_id=%s)", msg.wa_message_id)
            return

        channel = _ReplyChannel(messaging, session.last_inbound_at)
        lang = get_settings().DEFAULT_LANGUAGE
        previous = self._state_of(session)
        is_voice = msg.msg_type == "audio"

        # 2a. Interrupts that must run before any User row exists.
        if not is_voice and await self._pre_user_interrupts(db, session, phone, msg, channel):
            return

        try:
            user, _created = await self._users.get_or_create_by_phone(db, phone)
        except UserServiceError:
            await self._say(channel, phone, "error", lang)
            return
        if session.user_id != user.id:
            session.user_id = user.id
        lang = user.language or lang

        # 2b. Interrupts that need the User (SOS first).
        if not is_voice:
            handled, next_state = await self._post_user_interrupts(db, session, phone, lang, msg, channel)
            if handled:
                await self._finish(db, session, phone, lang, channel, previous, next_state, False)
                return

        # 3. Voice note: transcribe, then treat as ordinary text.
        # TODO(voice-SOS): when spoken SOS is required, run the SOS keyword check on the transcript here.
        if is_voice:
            transcript = await self._transcribe(msg, channel, phone, lang)
            if transcript is None:
                return
            msg = msg.model_copy(update={"msg_type": "text", "text": transcript, "media_id": None})

        # 4-5. Location pin from any state, then state dispatch.
        next_state, show_menu = await self._route(
            db, session, user, msg, channel, phone, lang, previous, reply_as_voice=is_voice
        )

        # 6. Persist.
        await self._finish(db, session, phone, lang, channel, previous, next_state, show_menu)

    # ---- interrupts ----------------------------------------------------------------
    async def _pre_user_interrupts(
        self,
        db: AsyncSession,
        session: WhatsAppSession,
        phone: str,
        msg: InboundWhatsAppMessage,
        channel: _ReplyChannel,
    ) -> bool:
        text = (msg.text or "").strip() if msg.msg_type == "text" else ""

        # Number-change confirmation code (sent from the old OR the new number).
        if _NUMBER_CODE_RE.fullmatch(text):
            pending = await db.scalar(
                select(NumberChangeRequest.id)
                .where(
                    or_(NumberChangeRequest.old_phone == phone, NumberChangeRequest.new_phone == phone),
                    NumberChangeRequest.status == "PENDING",
                    NumberChangeRequest.expires_at > datetime.now(UTC),
                )
                .limit(1)
            )
            if pending is not None:
                lang = await self._language_for(db, phone)
                try:
                    request = await self._users.confirm_number_change_side(db, phone, text, channel)
                except UserServiceError:
                    await self._say(channel, phone, "code_bad", lang)
                    return True
                both = request.status == "COOLING_OFF"
                if both and session.state == SessionState.NUMBER_CHANGE_2FA.value:
                    session.state = SessionState.IDLE_MENU.value
                    await db.commit()
                await self._say(channel, phone, "code_ok_both" if both else "code_ok", lang)
                return True

        # Emergency-contact opt-in reply (F18). The flow answers the contact itself.
        reply: str | None = _OPT_IN_PAYLOADS.get(msg.interactive_id or "")
        if reply is None and text and session.state in _OPT_IN_TEXT_STATES:
            candidate = text.strip(_EDGE_PUNCTUATION).upper()
            if candidate in _OPT_IN_TEXTS:
                reply = candidate
        if reply is not None:
            return await flows_safety.handle_contact_opt_in_reply(db, phone, reply, channel)
        return False

    async def _post_user_interrupts(
        self,
        db: AsyncSession,
        session: WhatsAppSession,
        phone: str,
        lang: str,
        msg: InboundWhatsAppMessage,
        channel: _ReplyChannel,
    ) -> tuple[bool, SessionState | None]:
        # SOS keyword or button: open the SOS menu (nothing is sent to authorities from here).
        if msg.interactive_id == "SOS" or (
            msg.msg_type == "text" and _norm(msg.text) in self._sos_keywords
        ):
            await flows_safety.send_sos_menu(phone, lang, channel)
            return True, SessionState.SOS_MENU

        # Web login: ask the owner to confirm before the code is verified.
        if msg.msg_type == "text":
            match = _LOGIN_RE.fullmatch((msg.text or "").strip())
            if match:
                return True, await self._start_web_login(session, phone, lang, channel, match.group(1).upper())
        return False, None

    # ---- web login confirmation ----------------------------------------------------
    async def _start_web_login(
        self, session: WhatsAppSession, phone: str, lang: str, channel: _ReplyChannel, code: str
    ) -> SessionState:
        context = session.context_jsonb
        current = self._state_of(session)
        if current is not SessionState.WEB_LOGIN_CODE:
            context["web_login_prev_state"] = current.value  # restored when the login is confirmed or denied
        context["web_login_code"] = code
        await self._send_web_login_prompt(phone, lang, channel)
        return SessionState.WEB_LOGIN_CODE

    async def _send_web_login_prompt(self, phone: str, lang: str, channel: _ReplyChannel) -> None:
        buttons = [
            InteractiveButton(id=_WEB_LOGIN_CONFIRM, title=_t("web_login_yes", lang)),
            InteractiveButton(id=_WEB_LOGIN_DENY, title=_t("web_login_no", lang)),
        ]
        result = await channel.send_interactive_buttons(phone, _t("web_login_ask", lang), buttons)
        self._log_failed_send(result, "web_login_prompt")

    async def _handle_web_login_state(
        self,
        db: AsyncSession,
        session: WhatsAppSession,
        user: User,
        msg: InboundWhatsAppMessage,
        channel: _ReplyChannel,
        phone: str,
        lang: str,
    ) -> SessionState:
        context = session.context_jsonb
        code = context.get("web_login_code")
        resume = self._resume_state(context)
        if not code:  # stale state (for example the code was already used)
            self._clear_web_login(context)
            return resume

        tap = msg.interactive_id
        if tap == _WEB_LOGIN_CONFIRM:
            self._clear_web_login(context)  # the code is never reused, even if verification fails
            verified = await flows_onboarding.handle_web_login_code(db, user, str(code), channel)
            if not verified:
                await self._say(channel, phone, "web_login_failed", lang)
            return resume
        if tap == _WEB_LOGIN_DENY:
            self._clear_web_login(context)
            await self._say(channel, phone, "web_login_cancelled", lang)
            return resume

        await self._send_web_login_prompt(phone, lang, channel)  # anything else: ask again
        return SessionState.WEB_LOGIN_CODE

    @staticmethod
    def _resume_state(context: MutableMapping[str, Any]) -> SessionState:
        try:
            state = SessionState(context.get("web_login_prev_state") or SessionState.IDLE_MENU.value)
        except ValueError:
            return SessionState.IDLE_MENU
        return SessionState.IDLE_MENU if state is SessionState.WEB_LOGIN_CODE else state

    @staticmethod
    def _clear_web_login(context: MutableMapping[str, Any]) -> None:
        context.pop("web_login_code", None)
        context.pop("web_login_prev_state", None)

    # ---- routing -------------------------------------------------------------------
    async def _route(
        self,
        db: AsyncSession,
        session: WhatsAppSession,
        user: User,
        msg: InboundWhatsAppMessage,
        channel: _ReplyChannel,
        phone: str,
        lang: str,
        state: SessionState,
        *,
        reply_as_voice: bool,
    ) -> tuple[SessionState | None, bool]:
        """Return (next_state, show_menu)."""
        # Location pins are handled from ANY state.
        if msg.msg_type == "location" and msg.lat is not None and msg.lon is not None:
            return await flows_safety.handle_location_pin(db, session, user, msg.lat, msg.lon, channel), False

        if msg.msg_type not in _SUPPORTED_TYPES or msg.msg_type == "location":
            # A location message whose coordinates were unusable also ends up here.
            await self._say(channel, phone, "unsupported", lang)
            return None, False

        tap = msg.interactive_id
        text = (msg.text or "").strip()

        if state is not SessionState.NEW_USER:
            if tap == "MENU" or (msg.msg_type == "text" and _norm(msg.text) == "menu"):
                return SessionState.IDLE_MENU, True
            if tap == "MENU_SAFETY_QA":
                await self._say(channel, phone, "ask_question", lang)
                return SessionState.SAFETY_QA, False
            if tap == "MENU_ACCOUNT":
                await flows_account.send_account_menu(phone, lang, channel)
                return SessionState.ACCOUNT_MENU, False
            if tap in _NUMBER_CHANGE_PAYLOADS:
                return await flows_account.handle_number_change_flow(db, session, user, msg, channel), False
            if tap in _ACCOUNT_PAYLOADS:
                return await flows_account.handle_account_action(db, session, user, msg, channel), False

        if state is SessionState.NEW_USER:
            return await flows_onboarding.handle_onboarding_step(db, session, user, msg, channel), False

        if state is SessionState.WEB_LOGIN_CODE:
            return await self._handle_web_login_state(db, session, user, msg, channel, phone, lang), False

        if state is SessionState.ACCOUNT_MENU:
            return await flows_account.handle_account_action(db, session, user, msg, channel), False

        if state is SessionState.NUMBER_CHANGE_2FA:
            return await flows_account.handle_number_change_flow(db, session, user, msg, channel), False

        if state in (SessionState.SOS_MENU, SessionState.AWAITING_SAFE_ROUTE_PIN):
            if tap:
                return await flows_safety.handle_sos_menu_selection(db, session, user, tap, channel), False
            # Typed text where a button or a pin was expected: show the options again.
            await flows_safety.send_sos_menu(phone, lang, channel)
            return SessionState.SOS_MENU, False

        # IDLE_MENU and SAFETY_QA
        if tap or not text:
            return None, True  # an unknown or stale button: show the menu
        await flows_safety.handle_safety_qa(db, user, text, reply_as_voice, channel)
        return None, False

    async def _finish(
        self,
        db: AsyncSession,
        session: WhatsAppSession,
        phone: str,
        lang: str,
        channel: _ReplyChannel,
        previous: SessionState,
        next_state: SessionState | None,
        show_menu: bool,
    ) -> None:
        """Persist state and context in one commit, then show the menu if the session just returned to it."""
        if next_state is not None and next_state.value != session.state:
            session.state = next_state.value
        flag_modified(session, "context_jsonb")  # also covers nested edits made by flows
        await db.commit()

        now_state = self._state_of(session)
        if show_menu or (now_state is SessionState.IDLE_MENU and previous is not SessionState.IDLE_MENU):
            await self.send_main_menu(phone, lang, channel)

    # ---- voice ---------------------------------------------------------------------
    async def _transcribe(
        self, msg: InboundWhatsAppMessage, channel: _ReplyChannel, phone: str, lang: str
    ) -> str | None:
        if self._stt is None or not msg.media_id:
            await self._say(channel, phone, "voice_unavailable", lang)
            return None
        try:
            audio_bytes, mime_type = await channel.download_media(msg.media_id)
            result = await self._stt.transcribe(audio_bytes, mime_type, lang)
            text = (result.text or "").strip()
        except Exception as exc:  # download and STT errors differ per provider; the user only needs to retry
            logger.warning("Voice note processing failed (%s)", type(exc).__name__)
            text = ""
        if not text:
            await self._say(channel, phone, "voice_failed", lang)
            return None
        return text

    # ---- session / helpers ---------------------------------------------------------
    async def _load_or_create_session(
        self, db: AsyncSession, msg: InboundWhatsAppMessage
    ) -> WhatsAppSession:
        conditions = []
        if msg.from_phone:
            conditions.append(WhatsAppSession.phone_number == msg.from_phone)
        if msg.from_user_id:
            conditions.append(WhatsAppSession.wa_user_id == msg.from_user_id)

        async def find() -> WhatsAppSession | None:
            rows = (await db.scalars(select(WhatsAppSession).where(or_(*conditions)))).all()
            by_phone = next((r for r in rows if msg.from_phone and r.phone_number == msg.from_phone), None)
            return by_phone or (rows[0] if rows else None)

        session = await find()
        if session is None:
            try:
                async with db.begin_nested():
                    session = WhatsAppSession(
                        phone_number=msg.from_phone,
                        wa_user_id=msg.from_user_id,
                        state=SessionState.NEW_USER.value,
                        context_jsonb={},
                    )
                    db.add(session)
            except IntegrityError:
                session = await find()  # a parallel request created it first
                if session is None:
                    raise

        # Save whichever identifier we just learned.
        if msg.from_phone and session.phone_number is None:
            session.phone_number = msg.from_phone
        if msg.from_user_id and session.wa_user_id is None:
            session.wa_user_id = msg.from_user_id
        return session

    @staticmethod
    def _state_of(session: WhatsAppSession) -> SessionState:
        try:
            return SessionState(session.state)
        except ValueError:  # the DB CHECK should make this impossible
            return SessionState.NEW_USER

    @staticmethod
    async def _language_for(db: AsyncSession, phone: str) -> str:
        language = await db.scalar(select(User.language).where(User.phone_number == phone))
        return language or get_settings().DEFAULT_LANGUAGE

    async def _say(self, channel: MessagingProvider, phone: str, key: str, lang: str) -> None:
        result = await channel.send_text(phone, _t(key, lang))
        self._log_failed_send(result, key)

    @staticmethod
    def _log_failed_send(result: SendResult, what: str) -> None:
        if not result.accepted:
            logger.warning("WhatsApp send failed (%s): %s", what, result.error)

    async def _send_error_reply(self, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> None:
        if not msg.from_phone:
            return
        try:
            await messaging.send_text(
                msg.from_phone,
                _t("error", get_settings().DEFAULT_LANGUAGE),
                session_last_inbound_at=msg.timestamp,
            )
        except Exception as exc:
            logger.warning("Error reply failed (%s)", type(exc).__name__)