# FILE:                  backend/app/whatsapp/flows_account.py
# PURPOSE:               Handles WhatsApp account management: display name/ID, language, home site, alert schedule, unsubscribe, and two-sided phone number change.
# FEATURES:              Account changes on WhatsApp (F25)
# TECH:                  Interactive WhatsApp menus, `users/service.py`, `alerts/service.py`, `NUMBER_CHANGE_COOLING_OFF_H`.
# CONTENTS TO IMPLEMENT:
#   - `async def send_account_menu(phone: str, lang: str, messaging: MessagingProvider) -> None`
#     (interactive list: Change Language, Change Home Site, Change Daily Alert Time, Update Display Name/ID, Change Phone Number, Unsubscribe)
#   - `async def handle_account_action(db, session, user, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> ConversationState`
#   - `async def handle_number_change_flow(db, session, user, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> ConversationState`:
#     * Collects new phone number -> invokes `UserService.initiate_number_change`
#     * Sends confirmation code to OLD number and confirmation code to NEW number
#     * Confirms each side independently; enforces `NUMBER_CHANGE_COOLING_OFF_H` cooling-off window; sends final security notice to old number upon completion
# INPUTS:                `WhatsAppSession` state (`ACCOUNT_MENU`, `NUMBER_CHANGE_2FA`), interactive selections, OTP codes.
# OUTPUTS:               Updated `User` preferences, `Subscription` schedule/unsubscription, and `NumberChangeRequest` audit state.
# CONNECTS TO:           app/whatsapp/state_machine.py, app/users/service.py, app/alerts/service.py, app/jobs/safety_jobs.py.
# DATA NOTES:            Do not mutate `users.phone_number` immediately; wait until both old and new codes are verified AND `NUMBER_CHANGE_COOLING_OFF_H` elapses.
# GOTCHAS:               Always send a final security notice to the old WhatsApp number when the swap completes so account hijacking is detectable.
# TODO:                  1) Implement interactive account settings menu 2) Implement unsubscribe confirmation 3) Implement two-sided number change FSM steps.
#
# ---- EXTRA NOTES (added during implementation) ----
# DIVISION OF WORK WITH state_machine.py
#   * The 6-digit number-change codes are confirmed by the STATE MACHINE (before any user is created). This module only
#     collects the new number, starts the change, reports its status and cancels it.
#   * The swap after the cooling-off period and the notice to the old number are done by
#     `UserService.finalize_due_number_changes`, which must be scheduled in `jobs/safety_jobs.py`.
#   * `handle_account_action` is also called for the `WEB_LOGIN_REVOKE` button (the "Not me" button on the web-login
#     notice). It signs the user out everywhere and expires any login code that is verified but not yet collected.
#   * The `NUMBER_CHANGE_CONFIRM` button cannot confirm anything by itself (confirmation needs the code), so it only
#     reminds the user to send the code.
# SUB-STEPS
#   Multi-message actions keep their step in `session.context_jsonb["account_step"]`, which expires after 10 minutes
#   (`_STEP_TTL`, a UX default to review). Tapping any menu row restarts that action.
# ASSUMED INTERFACES (not shown yet; they fail softly with "not available now" until they exist)
#   app.advisory.models.LandingSite            columns: id (UUID), name, district
#   app.alerts.service.set_daily_alert_time(db, user, at: datetime.time)
#   app.alerts.service.unsubscribe_user(db, user)
#   See the ADAPTERS section at the bottom. Replace these three once the real modules are known.
# COPY
#   Strings are inline in `_TEXT` (message_templates.yaml is empty). Kannada and Hindi were drafted without native
#   review: a native speaker must check them. Titles are checked against WhatsApp's limits in the tests.

# ruff: noqa: E501

"""WhatsApp account settings and phone number change flows."""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.protocols import (
    InteractiveButton,
    ListRow,
    ListSection,
    MessagingProvider,
    SendResult,
)
from app.users.models import NumberChangeRequest, User, WebsiteLoginCode
from app.users.schemas import UserProfileUpdateIn, normalize_phone_number
from app.users.service import UserService, UserServiceError
from app.whatsapp.models import SessionState as ConversationState
from app.whatsapp.models import WhatsAppSession
from app.whatsapp.schemas import InboundWhatsAppMessage

logger = logging.getLogger(__name__)

__all__ = ["send_account_menu", "handle_account_action", "handle_number_change_flow"]

_users = UserService()

_LANGS = ("kn", "en", "hi")
_STEP_TTL = timedelta(minutes=10)
_SITE_PAGE_SIZE = 9  # 9 sites + a "More" row = WhatsApp's limit of 10 rows

# Interactive ids owned by this module.
ACC_LANG = "ACC_LANG"
ACC_SITE = "ACC_SITE"
ACC_ALERT_TIME = "ACC_ALERT_TIME"
ACC_NAME = "ACC_NAME"
ACC_PHONE = "ACC_PHONE"
ACC_UNSUB = "ACC_UNSUB"
ACC_SKIP_ID = "ACC_SKIP_ID"
ACC_UNSUB_YES = "ACC_UNSUB_YES"
ACC_UNSUB_NO = "ACC_UNSUB_NO"
_ID_SET_LANG = "ACC_SET_LANG_"
_ID_SITE = "ACC_SITE_"
_ID_SITE_MORE = "ACC_SITE_MORE_"
# Ids owned by state_machine.py / the Meta template buttons.
ID_MENU = "MENU"
ID_NUMBER_CHANGE_CONFIRM = "NUMBER_CHANGE_CONFIRM"
ID_NUMBER_CHANGE_CANCEL = "NUMBER_CHANGE_CANCEL"
ID_WEB_LOGIN_REVOKE = "WEB_LOGIN_REVOKE"

_MENU_ROWS = (
    (ACC_LANG, "row_lang"),
    (ACC_SITE, "row_site"),
    (ACC_ALERT_TIME, "row_time"),
    (ACC_NAME, "row_name"),
    (ACC_PHONE, "row_phone"),
    (ACC_UNSUB, "row_unsub"),
    (ID_MENU, "row_back"),
)
_ACTION_IDS = frozenset(row_id for row_id, _ in _MENU_ROWS if row_id != ID_MENU)

# --------------------------------------------------------------------------------------
# Inline strings (native-speaker review needed for kn and hi)
# --------------------------------------------------------------------------------------
_TEXT: dict[str, dict[str, str]] = {
    "section_title": {"en": "Account settings", "kn": "ಖಾತೆ ಸೆಟ್ಟಿಂಗ್", "hi": "खाता सेटिंग्स"},
    "menu_body": {
        "en": "My account\nChoose what to change.",
        "kn": "ನನ್ನ ಖಾತೆ\nಏನು ಬದಲಾಯಿಸಬೇಕು ಆರಿಸಿ.",
        "hi": "मेरा खाता\nक्या बदलना है, चुनें।",
    },
    "menu_button": {"en": "Options", "kn": "ಆಯ್ಕೆಗಳು", "hi": "विकल्प"},
    "row_lang": {"en": "Language", "kn": "ಭಾಷೆ", "hi": "भाषा"},
    "row_site": {"en": "Home site", "kn": "ನನ್ನ ಬಂದರು", "hi": "मेरा बंदरगाह"},
    "row_time": {"en": "Alert time", "kn": "ಎಚ್ಚರಿಕೆ ಸಮಯ", "hi": "अलर्ट समय"},
    "row_name": {"en": "Name / ID", "kn": "ಹೆಸರು / ಐಡಿ", "hi": "नाम / आईडी"},
    "row_phone": {"en": "Phone number", "kn": "ಫೋನ್ ಸಂಖ್ಯೆ", "hi": "फ़ोन नंबर"},
    "row_unsub": {"en": "Unsubscribe", "kn": "ಚಂದಾ ರದ್ದು", "hi": "सदस्यता रद्द करें"},
    "row_back": {"en": "Back to menu", "kn": "ಮೆನುಗೆ ಹಿಂತಿರುಗಿ", "hi": "मेनू पर वापस"},
    "unavailable": {
        "en": "This option is not available right now. Please try later.",
        "kn": "ಈ ಆಯ್ಕೆ ಈಗ ಲಭ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ನಂತರ ಪ್ರಯತ್ನಿಸಿ.",
        "hi": "यह विकल्प अभी उपलब्ध नहीं है। कृपया बाद में कोशिश करें।",
    },
    "save_failed": {
        "en": "Could not save. Please try again.",
        "kn": "ಉಳಿಸಲು ಆಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "hi": "सहेज नहीं सके। कृपया फिर कोशिश करें।",
    },
    # language
    "lang_prompt": {"en": "Choose your language.", "kn": "ನಿಮ್ಮ ಭಾಷೆಯನ್ನು ಆರಿಸಿ.", "hi": "अपनी भाषा चुनें।"},
    "lang_saved": {"en": "Language changed.", "kn": "ಭಾಷೆ ಬದಲಾಯಿಸಲಾಗಿದೆ.", "hi": "भाषा बदल दी गई।"},
    # name and id
    "name_prompt": {"en": "Send your name.", "kn": "ನಿಮ್ಮ ಹೆಸರನ್ನು ಕಳುಹಿಸಿ.", "hi": "अपना नाम भेजें।"},
    "name_invalid": {
        "en": "That name is not valid. Please send a shorter name.",
        "kn": "ಈ ಹೆಸರು ಸರಿಯಿಲ್ಲ. ದಯವಿಟ್ಟು ಚಿಕ್ಕ ಹೆಸರು ಕಳುಹಿಸಿ.",
        "hi": "यह नाम सही नहीं है। कृपया छोटा नाम भेजें।",
    },
    "name_saved_ask_id": {
        "en": "Name saved.\nSend your fisher ID, or tap Skip.",
        "kn": "ಹೆಸರನ್ನು ಉಳಿಸಲಾಗಿದೆ.\nನಿಮ್ಮ ಮೀನುಗಾರರ ಐಡಿ ಕಳುಹಿಸಿ ಅಥವಾ ಬಿಟ್ಟುಬಿಡಿ ಒತ್ತಿ.",
        "hi": "नाम सहेज लिया गया।\nअपनी मछुआरा आईडी भेजें, या छोड़ें दबाएं।",
    },
    "btn_skip": {"en": "Skip", "kn": "ಬಿಟ್ಟುಬಿಡಿ", "hi": "छोड़ें"},
    "id_saved": {"en": "Fisher ID saved.", "kn": "ಮೀನುಗಾರರ ಐಡಿ ಉಳಿಸಲಾಗಿದೆ.", "hi": "मछुआरा आईडी सहेज ली गई।"},
    "id_invalid": {
        "en": "That ID is not valid or is already used.",
        "kn": "ಈ ಐಡಿ ಸರಿಯಿಲ್ಲ ಅಥವಾ ಈಗಾಗಲೇ ಬಳಕೆಯಲ್ಲಿದೆ.",
        "hi": "यह आईडी सही नहीं है या पहले से उपयोग में है।",
    },
    # home site
    "section_sites": {"en": "Landing sites", "kn": "ಬಂದರುಗಳು", "hi": "स्थान"},
    "site_prompt": {"en": "Choose your home site.", "kn": "ನಿಮ್ಮ ಬಂದರನ್ನು ಆರಿಸಿ.", "hi": "अपना बंदरगाह चुनें।"},
    "site_button": {"en": "Sites", "kn": "ಬಂದರುಗಳು", "hi": "स्थान"},
    "site_more": {"en": "More sites…", "kn": "ಇನ್ನಷ್ಟು…", "hi": "और…"},
    "site_saved": {"en": "Home site saved.", "kn": "ಬಂದರು ಉಳಿಸಲಾಗಿದೆ.", "hi": "स्थान सहेज लिया गया।"},
    "site_none": {
        "en": "No sites are available now.",
        "kn": "ಈಗ ಯಾವುದೇ ಬಂದರು ಲಭ್ಯವಿಲ್ಲ.",
        "hi": "अभी कोई स्थान उपलब्ध नहीं है।",
    },
    # alert time
    "time_prompt": {
        "en": "Send the daily alert time in 24-hour format, like 05:30.",
        "kn": "ದಿನದ ಎಚ್ಚರಿಕೆಯ ಸಮಯವನ್ನು 24 ಗಂಟೆ ರೂಪದಲ್ಲಿ ಕಳುಹಿಸಿ, ಉದಾ. 05:30.",
        "hi": "रोज़ के अलर्ट का समय 24 घंटे के रूप में भेजें, जैसे 05:30।",
    },
    "time_invalid": {
        "en": "I could not read that time. Please send it like 05:30.",
        "kn": "ಆ ಸಮಯ ಓದಲಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು 05:30 ರೀತಿ ಕಳುಹಿಸಿ.",
        "hi": "वह समय समझ नहीं आया। कृपया 05:30 जैसे भेजें।",
    },
    "time_saved": {
        "en": "Daily alert time set to {time}.",
        "kn": "ದಿನದ ಎಚ್ಚರಿಕೆಯ ಸಮಯ {time} ಗೆ ಹೊಂದಿಸಲಾಗಿದೆ.",
        "hi": "रोज़ के अलर्ट का समय {time} पर सेट हो गया।",
    },
    # unsubscribe
    "unsub_ask": {
        "en": "Stop daily messages? You can start again anytime.",
        "kn": "ದಿನದ ಸಂದೇಶಗಳನ್ನು ನಿಲ್ಲಿಸಬೇಕೇ? ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಬಹುದು.",
        "hi": "रोज़ के संदेश बंद करें? आप कभी भी फिर शुरू कर सकते हैं।",
    },
    "btn_unsub_yes": {"en": "Yes, stop", "kn": "ಹೌದು, ನಿಲ್ಲಿಸಿ", "hi": "हाँ, बंद करें"},
    "btn_unsub_no": {"en": "Keep", "kn": "ಇರಲಿ", "hi": "रखें"},
    "unsub_done": {"en": "Daily messages stopped.", "kn": "ದಿನದ ಸಂದೇಶಗಳನ್ನು ನಿಲ್ಲಿಸಲಾಗಿದೆ.", "hi": "रोज़ के संदेश बंद कर दिए गए।"},
    "unsub_kept": {"en": "Okay, nothing changed.", "kn": "ಸರಿ, ಏನೂ ಬದಲಾಗಿಲ್ಲ.", "hi": "ठीक है, कुछ नहीं बदला।"},
    # phone number change
    "btn_cancel": {"en": "Cancel", "kn": "ರದ್ದುಮಾಡಿ", "hi": "रद्द करें"},
    "phone_prompt": {
        "en": "Send your new number with country code, like +91XXXXXXXXXX.\nCodes go to both numbers, then there is a {hours}-hour wait.",
        "kn": "ಹೊಸ ಸಂಖ್ಯೆಯನ್ನು ದೇಶ ಕೋಡ್ ಸಹಿತ ಕಳುಹಿಸಿ, ಉದಾ. +91XXXXXXXXXX.\nಎರಡೂ ಸಂಖ್ಯೆಗಳಿಗೆ ಕೋಡ್ ಬರುತ್ತದೆ, ನಂತರ {hours} ಗಂಟೆ ಕಾಯಬೇಕು.",
        "hi": "नया नंबर देश कोड के साथ भेजें, जैसे +91XXXXXXXXXX।\nदोनों नंबर पर कोड आएगा, फिर {hours} घंटे का इंतज़ार होगा।",
    },
    "phone_invalid": {
        "en": "That number is not valid. Include the country code, like +91XXXXXXXXXX.",
        "kn": "ಆ ಸಂಖ್ಯೆ ಸರಿಯಿಲ್ಲ. ದೇಶ ಕೋಡ್ ಸೇರಿಸಿ, ಉದಾ. +91XXXXXXXXXX.",
        "hi": "वह नंबर सही नहीं है। देश कोड जोड़ें, जैसे +91XXXXXXXXXX।",
    },
    "phone_failed": {
        "en": "Could not start the change. Check the number and try again.",
        "kn": "ಬದಲಾವಣೆ ಪ್ರಾರಂಭಿಸಲಾಗಲಿಲ್ಲ. ಸಂಖ್ಯೆ ಪರಿಶೀಲಿಸಿ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "hi": "बदलाव शुरू नहीं हो सका। नंबर जांचें और फिर कोशिश करें।",
    },
    "phone_started": {
        "en": "Codes sent to both numbers.\nSend each code here from its own number.",
        "kn": "ಎರಡೂ ಸಂಖ್ಯೆಗಳಿಗೆ ಕೋಡ್ ಕಳುಹಿಸಲಾಗಿದೆ.\nಪ್ರತಿ ಕೋಡ್ ಅನ್ನು ಆಯಾ ಸಂಖ್ಯೆಯಿಂದ ಇಲ್ಲಿ ಕಳುಹಿಸಿ.",
        "hi": "दोनों नंबर पर कोड भेजा गया।\nहर कोड उसी नंबर से यहाँ भेजें।",
    },
    "phone_pending": {
        "en": "Waiting for codes from both numbers.\nSend each code here from its own number.",
        "kn": "ಎರಡೂ ಸಂಖ್ಯೆಗಳ ಕೋಡ್‌ಗಾಗಿ ಕಾಯಲಾಗುತ್ತಿದೆ.\nಪ್ರತಿ ಕೋಡ್ ಅನ್ನು ಆಯಾ ಸಂಖ್ಯೆಯಿಂದ ಇಲ್ಲಿ ಕಳುಹಿಸಿ.",
        "hi": "दोनों नंबर के कोड का इंतज़ार है।\nहर कोड उसी नंबर से यहाँ भेजें।",
    },
    "phone_cooling": {
        "en": "Both numbers confirmed.\nThe change completes after {when}.",
        "kn": "ಎರಡೂ ಸಂಖ್ಯೆಗಳು ದೃಢೀಕೃತವಾಗಿವೆ.\n{when} ನಂತರ ಬದಲಾವಣೆ ಪೂರ್ಣಗೊಳ್ಳುತ್ತದೆ.",
        "hi": "दोनों नंबर की पुष्टि हो गई।\n{when} के बाद बदलाव पूरा होगा।",
    },
    "phone_cancelled": {"en": "Number change cancelled.", "kn": "ಸಂಖ್ಯೆ ಬದಲಾವಣೆ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ.", "hi": "नंबर बदलाव रद्द किया गया।"},
    "phone_nothing": {
        "en": "There is no number change to cancel.",
        "kn": "ರದ್ದುಗೊಳಿಸಲು ಯಾವುದೇ ಸಂಖ್ಯೆ ಬದಲಾವಣೆ ಇಲ್ಲ.",
        "hi": "रद्द करने के लिए कोई नंबर बदलाव नहीं है।",
    },
    "phone_need_code": {
        "en": "Please send the 6-digit code you received.",
        "kn": "ನಿಮಗೆ ಬಂದ 6 ಅಂಕೆಯ ಕೋಡ್ ಕಳುಹಿಸಿ.",
        "hi": "आपको मिला 6 अंकों का कोड भेजें।",
    },
    "phone_no_code_needed": {
        "en": "No number change is waiting for a code.",
        "kn": "ಯಾವುದೇ ಸಂಖ್ಯೆ ಬದಲಾವಣೆ ಕೋಡ್‌ಗಾಗಿ ಕಾಯುತ್ತಿಲ್ಲ.",
        "hi": "कोई नंबर बदलाव कोड का इंतज़ार नहीं कर रहा।",
    },
    # web login
    "revoke_done": {
        "en": "Web login signed out on all devices.",
        "kn": "ಎಲ್ಲಾ ಸಾಧನಗಳಲ್ಲಿ ವೆಬ್ ಲಾಗಿನ್ ಸೈನ್ ಔಟ್ ಆಗಿದೆ.",
        "hi": "सभी डिवाइस पर वेब लॉगिन साइन आउट हो गया।",
    },
}


def _t(key: str, lang: str, **fmt: Any) -> str:
    variants = _TEXT[key]
    text = variants.get(lang) or variants["en"]
    return text.format(**fmt) if fmt else text


# --------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------
def _lang(user: User) -> str:
    return user.language if user.language in _LANGS else get_settings().DEFAULT_LANGUAGE


def _state_of(session: WhatsAppSession) -> ConversationState:
    try:
        return ConversationState(session.state)
    except ValueError:
        return ConversationState.IDLE_MENU


def _log_failed(result: SendResult, what: str) -> None:
    if not result.accepted:
        logger.warning("WhatsApp send failed (%s): %s", what, result.error)


async def _say(messaging: MessagingProvider, phone: str, key: str, lang: str, **fmt: Any) -> None:
    _log_failed(await messaging.send_text(phone, _t(key, lang, **fmt)), key)


async def _ask(
    messaging: MessagingProvider,
    phone: str,
    body_key: str,
    lang: str,
    buttons: list[tuple[str, str]],
    **fmt: Any,
) -> None:
    """Send `body_key` with reply buttons. `buttons` holds (id, title)."""
    result = await messaging.send_interactive_buttons(
        phone, _t(body_key, lang, **fmt), [InteractiveButton(id=i, title=title) for i, title in buttons]
    )
    _log_failed(result, body_key)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _ascii_digits(text: str) -> str:
    """Turn Kannada, Devanagari and other decimal digits into 0-9 so '೦೫:೩೦' parses."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdecimal() else ch for ch in text)


def _text_of(msg: InboundWhatsAppMessage) -> str | None:
    """Typed (or transcribed) text only. Button taps are not text answers."""
    if msg.msg_type != "text":
        return None
    return (msg.text or "").strip() or None


_TIME_RE = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?", re.IGNORECASE)


def _parse_time(raw: str) -> time | None:
    match = _TIME_RE.fullmatch(_ascii_digits(raw).strip())
    if not match:
        return None
    hour, minute, suffix = int(match[1]), int(match[2] or 0), (match[3] or "").lower()
    if minute > 59:
        return None
    if suffix:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if suffix == "pm" else 0)
    elif hour > 23:
        return None
    return time(hour, minute)


def _local_text(moment: datetime) -> str:
    """Day/month and 24h time in the configured zone (IST if the zone database is missing)."""
    try:
        zone: Any = ZoneInfo(get_settings().TZ)
    except Exception:
        zone = timezone(timedelta(hours=5, minutes=30))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(zone).strftime("%d/%m %H:%M")


# ---- step bookkeeping (stored in the session's JSON context) -------------------------
def _set_step(session: WhatsAppSession, step: str, **extra: Any) -> None:
    context = session.context_jsonb
    context["account_step"] = step
    context["account_step_at"] = datetime.now(UTC).isoformat()
    context.update(extra)


def _clear_step(session: WhatsAppSession) -> None:
    for key in ("account_step", "account_step_at", "site_page"):
        session.context_jsonb.pop(key, None)


def _current_step(session: WhatsAppSession) -> str | None:
    context = session.context_jsonb
    step, stamp = context.get("account_step"), context.get("account_step_at")
    if not step or not stamp:
        return None
    try:
        started = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if datetime.now(UTC) - started > _STEP_TTL:
        _clear_step(session)
        return None
    return str(step)


async def _save_profile(db: AsyncSession, user: User, **fields: Any) -> str | None:
    """Update the profile. Returns None on success, else 'invalid' or 'rejected'."""
    try:
        data = UserProfileUpdateIn(**fields)
    except ValidationError:
        return "invalid"
    try:
        await _users.update_profile(db, user, data)
    except UserServiceError:
        return "rejected"
    return None


async def _back_to_menu(
    messaging: MessagingProvider, phone: str, lang: str, key: str | None = None, **fmt: Any
) -> ConversationState:
    """Optional confirmation, then the account menu again. The session stays in ACCOUNT_MENU."""
    if key:
        await _say(messaging, phone, key, lang, **fmt)
    await send_account_menu(phone, lang, messaging)
    return ConversationState.ACCOUNT_MENU


# --------------------------------------------------------------------------------------
# Menu
# --------------------------------------------------------------------------------------
async def send_account_menu(phone: str, lang: str, messaging: MessagingProvider) -> None:
    rows = [ListRow(id=row_id, title=_t(key, lang)) for row_id, key in _MENU_ROWS]
    result = await messaging.send_interactive_list(
        phone,
        _t("menu_body", lang),
        _t("menu_button", lang),
        [ListSection(title=_t("section_title", lang), rows=rows)],
    )
    _log_failed(result, "account_menu")


# --------------------------------------------------------------------------------------
# Account actions (state ACCOUNT_MENU, and the WEB_LOGIN_REVOKE button)
# --------------------------------------------------------------------------------------
async def handle_account_action(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    msg: InboundWhatsAppMessage,
    messaging: MessagingProvider,
) -> ConversationState:
    current = _state_of(session)
    phone = msg.from_phone or session.phone_number
    if not phone:
        return current
    lang = _lang(user)
    tap = msg.interactive_id

    if tap == ID_WEB_LOGIN_REVOKE:
        await _revoke_web_login(db, user)
        await _say(messaging, phone, "revoke_done", lang)
        return current  # this button can arrive in any state; do not move the session

    if tap in _ACTION_IDS:
        return await _start_action(db, session, user, phone, lang, tap, messaging)

    step = _current_step(session)
    if step == "LANG":
        return await _step_language(db, session, user, phone, lang, msg, messaging)
    if step == "NAME":
        return await _step_name(db, session, user, phone, lang, msg, messaging)
    if step == "FISHER_ID":
        return await _step_fisher_id(db, session, user, phone, lang, msg, messaging)
    if step == "SITE":
        return await _step_site(db, session, user, phone, lang, msg, messaging)
    if step == "ALERT_TIME":
        return await _step_alert_time(db, session, user, phone, lang, msg, messaging)
    if step == "UNSUB":
        return await _step_unsubscribe(db, session, user, phone, lang, msg, messaging)

    await send_account_menu(phone, lang, messaging)
    return ConversationState.ACCOUNT_MENU


async def _start_action(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    phone: str,
    lang: str,
    tap: str,
    messaging: MessagingProvider,
) -> ConversationState:
    _clear_step(session)

    if tap == ACC_LANG:
        _set_step(session, "LANG")
        await _send_language_prompt(messaging, phone, lang)
    elif tap == ACC_NAME:
        _set_step(session, "NAME")
        await _say(messaging, phone, "name_prompt", lang)
    elif tap == ACC_SITE:
        sites = await _load_sites(db)
        if sites is None:
            return await _back_to_menu(messaging, phone, lang, "unavailable")
        if not sites:
            return await _back_to_menu(messaging, phone, lang, "site_none")
        await _send_site_page(session, messaging, phone, lang, sites, 0)
    elif tap == ACC_ALERT_TIME:
        _set_step(session, "ALERT_TIME")
        await _say(messaging, phone, "time_prompt", lang)
    elif tap == ACC_UNSUB:
        _set_step(session, "UNSUB")
        await _ask(
            messaging, phone, "unsub_ask", lang,
            [(ACC_UNSUB_YES, _t("btn_unsub_yes", lang)), (ACC_UNSUB_NO, _t("btn_unsub_no", lang))],
        )
    elif tap == ACC_PHONE:
        return await _start_number_change(db, user, phone, lang, messaging)
    return ConversationState.ACCOUNT_MENU


async def _send_language_prompt(messaging: MessagingProvider, phone: str, lang: str) -> None:
    await _ask(
        messaging, phone, "lang_prompt", lang,
        [(_ID_SET_LANG + "kn", "ಕನ್ನಡ"), (_ID_SET_LANG + "en", "English"), (_ID_SET_LANG + "hi", "हिन्दी")],
    )


async def _step_language(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    tap = msg.interactive_id or ""
    code = tap.removeprefix(_ID_SET_LANG) if tap.startswith(_ID_SET_LANG) else None
    if code not in _LANGS:
        await _send_language_prompt(messaging, phone, lang)
        return ConversationState.ACCOUNT_MENU
    if await _save_profile(db, user, language=code):
        await _say(messaging, phone, "save_failed", lang)
        return ConversationState.ACCOUNT_MENU
    _clear_step(session)
    return await _back_to_menu(messaging, phone, code, "lang_saved")  # confirm in the NEW language


async def _step_name(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    text = _text_of(msg)
    if text is None:
        await _say(messaging, phone, "name_prompt", lang)
        return ConversationState.ACCOUNT_MENU
    if await _save_profile(db, user, display_name=text):
        await _say(messaging, phone, "name_invalid", lang)
        return ConversationState.ACCOUNT_MENU
    _set_step(session, "FISHER_ID")
    await _ask(messaging, phone, "name_saved_ask_id", lang, [(ACC_SKIP_ID, _t("btn_skip", lang))])
    return ConversationState.ACCOUNT_MENU


async def _step_fisher_id(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    if msg.interactive_id == ACC_SKIP_ID:
        _clear_step(session)
        return await _back_to_menu(messaging, phone, lang)
    text = _text_of(msg)
    if text is None:
        await _ask(messaging, phone, "name_saved_ask_id", lang, [(ACC_SKIP_ID, _t("btn_skip", lang))])
        return ConversationState.ACCOUNT_MENU
    if await _save_profile(db, user, fisher_id_code=text):
        await _say(messaging, phone, "id_invalid", lang)
        return ConversationState.ACCOUNT_MENU
    _clear_step(session)
    return await _back_to_menu(messaging, phone, lang, "id_saved")


async def _step_site(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    sites = await _load_sites(db)
    if sites is None:
        _clear_step(session)
        return await _back_to_menu(messaging, phone, lang, "unavailable")

    tap = msg.interactive_id or ""
    if tap.startswith(_ID_SITE_MORE):
        try:
            page = int(tap.removeprefix(_ID_SITE_MORE))
        except ValueError:
            page = 0
        await _send_site_page(session, messaging, phone, lang, sites, page)
        return ConversationState.ACCOUNT_MENU

    if tap.startswith(_ID_SITE):
        try:
            site_id = UUID(tap.removeprefix(_ID_SITE))
        except ValueError:
            site_id = None
        if site_id is not None and any(site.id == site_id for site in sites):
            if await _save_profile(db, user, home_site_id=site_id):
                await _say(messaging, phone, "save_failed", lang)
                return ConversationState.ACCOUNT_MENU
            _clear_step(session)
            return await _back_to_menu(messaging, phone, lang, "site_saved")

    page = session.context_jsonb.get("site_page", 0)
    await _send_site_page(session, messaging, phone, lang, sites, page if isinstance(page, int) else 0)
    return ConversationState.ACCOUNT_MENU


async def _send_site_page(
    session: WhatsAppSession,
    messaging: MessagingProvider,
    phone: str,
    lang: str,
    sites: list[_Site],
    page: int,
) -> None:
    """One WhatsApp list page. More than 10 sites are paged 9 at a time with a wrap-around 'More' row."""
    if len(sites) <= _SITE_PAGE_SIZE + 1:
        chosen, more_row = sites, None
        page = 0
    else:
        pages = -(-len(sites) // _SITE_PAGE_SIZE)
        page %= pages
        chosen = sites[page * _SITE_PAGE_SIZE : (page + 1) * _SITE_PAGE_SIZE]
        more_row = ListRow(id=f"{_ID_SITE_MORE}{(page + 1) % pages}", title=_t("site_more", lang))

    rows = [
        ListRow(
            id=f"{_ID_SITE}{site.id}",
            title=_clip(site.name, 24),
            description=_clip(site.district, 72) if site.district else None,
        )
        for site in chosen
    ]
    if more_row is not None:
        rows.append(more_row)
    result = await messaging.send_interactive_list(
        phone,
        _t("site_prompt", lang),
        _t("site_button", lang),
        [ListSection(title=_t("section_sites", lang), rows=rows)],
    )
    _log_failed(result, "site_list")
    _set_step(session, "SITE", site_page=page)


async def _step_alert_time(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    text = _text_of(msg)
    parsed = _parse_time(text) if text else None
    if parsed is None:
        await _say(messaging, phone, "time_invalid", lang)
        return ConversationState.ACCOUNT_MENU
    _clear_step(session)
    if not await _set_alert_time(db, user, parsed):
        return await _back_to_menu(messaging, phone, lang, "unavailable")
    return await _back_to_menu(messaging, phone, lang, "time_saved", time=parsed.strftime("%H:%M"))


async def _step_unsubscribe(
    db: AsyncSession, session: WhatsAppSession, user: User, phone: str, lang: str,
    msg: InboundWhatsAppMessage, messaging: MessagingProvider,
) -> ConversationState:
    tap = msg.interactive_id
    if tap == ACC_UNSUB_YES:
        _clear_step(session)
        if not await _unsubscribe(db, user):
            return await _back_to_menu(messaging, phone, lang, "unavailable")
        return await _back_to_menu(messaging, phone, lang, "unsub_done")
    if tap == ACC_UNSUB_NO:
        _clear_step(session)
        return await _back_to_menu(messaging, phone, lang, "unsub_kept")
    # Anything else: ask again. Typed text is never read as a "yes".
    await _ask(
        messaging, phone, "unsub_ask", lang,
        [(ACC_UNSUB_YES, _t("btn_unsub_yes", lang)), (ACC_UNSUB_NO, _t("btn_unsub_no", lang))],
    )
    return ConversationState.ACCOUNT_MENU


async def _revoke_web_login(db: AsyncSession, user: User) -> None:
    """Sign out every web session and expire logins that were approved but not collected yet."""
    user.tokens_valid_after = datetime.now(UTC)
    await db.execute(
        update(WebsiteLoginCode)
        .where(WebsiteLoginCode.user_id == user.id, WebsiteLoginCode.status == "VERIFIED")
        .values(status="EXPIRED")
    )
    await db.commit()


# --------------------------------------------------------------------------------------
# Phone number change (state NUMBER_CHANGE_2FA, and the NUMBER_CHANGE_* buttons)
# --------------------------------------------------------------------------------------
async def _open_request(db: AsyncSession, user_id: UUID) -> NumberChangeRequest | None:
    now = datetime.now(UTC)
    return await db.scalar(
        select(NumberChangeRequest)
        .where(
            NumberChangeRequest.user_id == user_id,
            or_(
                and_(NumberChangeRequest.status == "PENDING", NumberChangeRequest.expires_at > now),
                NumberChangeRequest.status == "COOLING_OFF",
            ),
        )
        .order_by(NumberChangeRequest.expires_at.desc())
        .limit(1)
    )


async def _start_number_change(
    db: AsyncSession, user: User, phone: str, lang: str, messaging: MessagingProvider
) -> ConversationState:
    open_request = await _open_request(db, user.id)
    if open_request is not None:
        await _send_change_status(open_request, phone, lang, messaging)
    else:
        await _ask(
            messaging, phone, "phone_prompt", lang,
            [(ID_NUMBER_CHANGE_CANCEL, _t("btn_cancel", lang))],
            hours=get_settings().NUMBER_CHANGE_COOLING_OFF_H,
        )
    return ConversationState.NUMBER_CHANGE_2FA


async def _send_change_status(
    request: NumberChangeRequest, phone: str, lang: str, messaging: MessagingProvider
) -> None:
    cancel = [(ID_NUMBER_CHANGE_CANCEL, _t("btn_cancel", lang))]
    if request.status == "COOLING_OFF" and request.cooling_off_until is not None:
        await _ask(messaging, phone, "phone_cooling", lang, cancel, when=_local_text(request.cooling_off_until))
    else:
        await _ask(messaging, phone, "phone_pending", lang, cancel)


async def handle_number_change_flow(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    msg: InboundWhatsAppMessage,
    messaging: MessagingProvider,
) -> ConversationState:
    current = _state_of(session)
    phone = msg.from_phone or session.phone_number
    if not phone:
        return current
    lang = _lang(user)
    tap = msg.interactive_id
    in_flow = current is ConversationState.NUMBER_CHANGE_2FA

    if tap == ID_NUMBER_CHANGE_CANCEL:
        cancelled = await _users.cancel_number_change(db, user.id)
        if cancelled or in_flow:
            await _say(messaging, phone, "phone_cancelled", lang)
        else:
            await _say(messaging, phone, "phone_nothing", lang)
        if in_flow:
            await send_account_menu(phone, lang, messaging)
            return ConversationState.ACCOUNT_MENU
        return current

    open_request = await _open_request(db, user.id)

    if tap == ID_NUMBER_CHANGE_CONFIRM:
        # A button cannot prove ownership of a number: only the code can.
        if open_request is not None and open_request.status == "PENDING":
            await _say(messaging, phone, "phone_need_code", lang)
        else:
            await _say(messaging, phone, "phone_no_code_needed", lang)
        return current

    if open_request is not None:
        await _send_change_status(open_request, phone, lang, messaging)
        return ConversationState.NUMBER_CHANGE_2FA

    text = _ascii_digits(_text_of(msg) or "")
    cancel = [(ID_NUMBER_CHANGE_CANCEL, _t("btn_cancel", lang))]
    try:
        new_phone = normalize_phone_number(text)
    except ValueError:
        await _ask(messaging, phone, "phone_invalid", lang, cancel)
        return ConversationState.NUMBER_CHANGE_2FA

    try:
        await _users.initiate_number_change(db, user, new_phone, messaging)
    except UserServiceError:
        await _ask(messaging, phone, "phone_failed", lang, cancel)
        return ConversationState.NUMBER_CHANGE_2FA

    await _ask(messaging, phone, "phone_started", lang, cancel)
    return ConversationState.NUMBER_CHANGE_2FA


# --------------------------------------------------------------------------------------
# ADAPTERS: placeholders for modules that have not been shown yet.
# Imports happen inside the functions so a missing module disables one action
# instead of breaking the whole WhatsApp app at startup.
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Site:
    id: UUID
    name: str
    district: str | None


async def _load_sites(db: AsyncSession) -> list[_Site] | None:
    """Landing sites ordered by district then name, or None if the model is not usable."""
    try:
        from app.advisory.models import LandingSite  # ASSUMED columns: id, name, district
    except ImportError:
        logger.error("LandingSite model is not available; home site change disabled")
        return None
    try:
        query = select(LandingSite).order_by(LandingSite.district, LandingSite.name)
    except AttributeError:
        logger.error("LandingSite has no district/name column; home site change disabled")
        return None
    rows = (await db.scalars(query)).all()
    return [_Site(id=row.id, name=str(row.name), district=getattr(row, "district", None)) for row in rows]


async def _set_alert_time(db: AsyncSession, user: User, at: time) -> bool:
    try:
        from app.alerts.service import set_daily_alert_time  # ASSUMED signature
    except ImportError:
        logger.error("alerts.service.set_daily_alert_time is not available")
        return False
    await set_daily_alert_time(db, user, at)
    await db.commit()
    return True


async def _unsubscribe(db: AsyncSession, user: User) -> bool:
    try:
        from app.alerts.service import unsubscribe_user  # ASSUMED signature
    except ImportError:
        logger.error("alerts.service.unsubscribe_user is not available")
        return False
    await unsubscribe_user(db, user)
    await db.commit()
    return True