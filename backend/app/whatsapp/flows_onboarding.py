# FILE:                  backend/app/whatsapp/flows_onboarding.py
# PURPOSE:               Handles WhatsApp first-contact guided sign-up (language, home site, alert time, explicit consent) and website login code verification.
# FEATURES:              Sign-up via WhatsApp (F22), Website login via WhatsApp (F26)
# TECH:                  Interactive WhatsApp buttons/lists, `users/service.py`, `alerts/service.py`, `advisory/service.py`.
# CONTENTS TO IMPLEMENT:
#   - `async def handle_onboarding_step(db, session: WhatsAppSession, user: User, msg: InboundWhatsAppMessage, messaging: MessagingProvider) -> ConversationState`:
#     * Step 1 (`SELECT_LANG`): interactive buttons for Kannada (`kn`), English (`en`), Hindi (`hi`)
#     * Step 2 (`SELECT_SITE`): interactive list of Karnataka `landing_sites`
#     * Step 3 (`SELECT_ALERT_TIME`): interactive quick choices / HH:MM input in `Asia/Kolkata`
#     * Step 4 (`CONSENT`): explicit opt-in consent to store phone number and location (`consent_phone_at`, `consent_location_at`), creates active `Subscription`, transitions to `IDLE_MENU`
#   - `async def handle_web_login_code(db, user: User, code_text: str, messaging: MessagingProvider) -> bool`:
#     * Validates one-time code from `"Login with WhatsApp"` deep link via `UserService.verify_whatsapp_web_login_code`, confirms login in chat
# INPUTS:                `WhatsAppSession.context_jsonb` step state, interactive button/list IDs, login deep-link code text.
# OUTPUTS:               Populated `User` profile, explicit consent timestamps, `Subscription` row, or verified `WebsiteLoginCode`.
# CONNECTS TO:           app/whatsapp/state_machine.py, app/users/service.py, app/alerts/service.py, app/advisory/service.py.
# DATA NOTES:            Store explicit UTC timestamps for `consent_phone_at` and `consent_location_at`; never auto-subscribe without user consent.
# GOTCHAS:               WhatsApp interactive list messages support at most 10 rows per section—paginate or group Karnataka landing sites by district if > 10 sites.
# TODO:                  1) Implement 4-step interactive onboarding flow with district-grouped site lists 2) Implement web login code extraction and verification.

from __future__ import annotations

import re
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.advisory.models import LandingSite
from app.alerts.models import AlertChannel
from app.alerts.schemas import SubscriptionCreate
from app.alerts.service import AlertService
from app.core.protocols import InteractiveButton, ListRow, ListSection, MessagingProvider
from app.users.models import User
from app.users.schemas import UserProfileUpdateIn
from app.users.service import UserService
from app.whatsapp.models import SessionState as ConversationState
from app.whatsapp.models import WhatsAppSession
from app.whatsapp.schemas import InboundWhatsAppMessage

_USERS = UserService()
_ALERTS = AlertService()

_STEP_LANG = "SELECT_LANG"
_STEP_SITE = "SELECT_SITE"
_STEP_ALERT_TIME = "SELECT_ALERT_TIME"
_STEP_CONSENT = "CONSENT"


async def handle_onboarding_step(
    db: AsyncSession,
    session: WhatsAppSession,
    user: User,
    msg: InboundWhatsAppMessage,
    messaging: MessagingProvider,
) -> ConversationState:
    """Guide new WhatsApp users through language, home site, alert time, and consent."""
    ctx: dict[str, Any] = dict(session.context_jsonb or {})
    step = str(ctx.get("onboarding_step") or "")
    phone = user.phone_number or msg.from_phone or ""
    lang = user.language or "kn"
    choice = (msg.interactive_id or msg.text or "").strip()

    if not step:
        ctx["onboarding_step"] = _STEP_LANG
        session.context_jsonb = ctx
        await messaging.send_interactive_buttons(
            phone,
            "Welcome to Matsya Safety! Choose your language:\n"
            "ಮತ್ಸ್ಯ ಸುರಕ್ಷತೆಗೆ ಸ್ವಾಗತ! ಭಾಷೆ ಆಯ್ಕೆಮಾಡಿ:",
            [
                InteractiveButton(id="ONB_LANG_kn", title="ಕನ್ನಡ (kn)"),
                InteractiveButton(id="ONB_LANG_en", title="English (en)"),
                InteractiveButton(id="ONB_LANG_hi", title="हिन्दी (hi)"),
            ],
        )
        return ConversationState.NEW_USER

    if step == _STEP_LANG:
        picked = choice.replace("ONB_LANG_", "").lower()
        if picked not in ("kn", "en", "hi"):
            picked = "kn"
        await _USERS.update_profile(db, user, UserProfileUpdateIn(language=picked))  # type: ignore[arg-type]
        await db.refresh(user)
        await db.refresh(session)
        ctx["onboarding_step"] = _STEP_SITE
        session.context_jsonb = ctx
        await _send_site_picker(db, phone, picked, messaging)
        return ConversationState.NEW_USER

    if step == _STEP_SITE:
        site_id_str = choice.replace("ONB_SITE_", "")
        try:
            site_uuid = UUID(site_id_str)
            site = await db.get(LandingSite, site_uuid)
        except ValueError:
            site = await db.scalar(
                select(LandingSite).where(LandingSite.name_en.ilike(f"%{choice}%")).limit(1)
            )
        if site is None:
            await _send_site_picker(db, phone, lang, messaging)
            return ConversationState.NEW_USER

        await _USERS.update_profile(db, user, UserProfileUpdateIn(home_site_id=site.id))
        await db.refresh(user)
        await db.refresh(session)
        ctx["home_site_id"] = str(site.id)
        ctx["onboarding_step"] = _STEP_ALERT_TIME
        session.context_jsonb = ctx
        await messaging.send_interactive_buttons(
            phone,
            "Select daily alert time (IST):",
            [
                InteractiveButton(id="ONB_TIME_05:30", title="05:30 AM"),
                InteractiveButton(id="ONB_TIME_06:00", title="06:00 AM"),
                InteractiveButton(id="ONB_TIME_18:00", title="06:00 PM"),
            ],
        )
        return ConversationState.NEW_USER

    if step == _STEP_ALERT_TIME:
        raw_time = choice.replace("ONB_TIME_", "").strip()
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", raw_time)
        parsed_time = (
            time(int(match.group(1)) % 24, int(match.group(2)) % 60)
            if match
            else time(6, 0)
        )
        ctx["alert_time_ist"] = parsed_time.strftime("%H:%M:%S")
        ctx["onboarding_step"] = _STEP_CONSENT
        session.context_jsonb = ctx
        await messaging.send_interactive_buttons(
            phone,
            "Do you consent to store your phone number and location for marine safety alerts?",
            [
                InteractiveButton(id="ONB_CONSENT_YES", title="Yes, I consent"),
                InteractiveButton(id="ONB_CONSENT_NO", title="No"),
            ],
        )
        return ConversationState.NEW_USER

    if step == _STEP_CONSENT:
        accepted = choice.upper() in ("ONB_CONSENT_YES", "YES", "Y")
        if not accepted:
            ctx.pop("onboarding_step", None)
            session.context_jsonb = ctx
            await messaging.send_text(
                phone,
                "Consent declined. We will not subscribe you to alerts. Reply MENU anytime.",
            )
            return ConversationState.IDLE_MENU

        now = datetime.now(UTC)
        user.consent_phone_at = now
        user.consent_location_at = now
        await db.flush()

        site_id_val = ctx.get("home_site_id") or (str(user.home_site_id) if user.home_site_id else None)
        if site_id_val:
            h, m, *_ = str(ctx.get("alert_time_ist") or "06:00:00").split(":")
            await _ALERTS.upsert_subscription(
                db,
                user.id,
                SubscriptionCreate(
                    site_id=UUID(site_id_val),
                    channel=AlertChannel.WHATSAPP.value,  # type: ignore[arg-type]
                    preferred_send_time_ist=time(int(h), int(m)),
                ),
            )
            await db.refresh(user)
            await db.refresh(session)
        ctx.pop("onboarding_step", None)
        session.context_jsonb = ctx
        await messaging.send_text(
            phone,
            "Setup complete! You are subscribed to daily marine safety advisories.",
        )
        return ConversationState.IDLE_MENU

    ctx.pop("onboarding_step", None)
    session.context_jsonb = ctx
    return ConversationState.IDLE_MENU


async def _send_site_picker(
    db: AsyncSession,
    phone: str,
    lang: str,
    messaging: MessagingProvider,
) -> None:
    sites = list(
        await db.scalars(
            select(LandingSite)
            .where(LandingSite.is_active.is_(True))
            .order_by(LandingSite.district.asc(), LandingSite.name_en.asc())
            .limit(10)
        )
    )
    if not sites:
        await messaging.send_text(phone, "Please reply with your landing site name.")
        return

    by_district: dict[str, list[ListRow]] = {}
    for site in sites:
        title = site.name_kn if lang == "kn" and site.name_kn else site.name_en
        by_district.setdefault(site.district or "Karnataka", []).append(
            ListRow(id=f"ONB_SITE_{site.id}", title=title[:24])
        )
    sections = [
        ListSection(title=district[:24], rows=rows[:10])
        for district, rows in by_district.items()
    ]
    await messaging.send_interactive_list(
        phone,
        "Choose your home landing site:",
        "Select Site",
        sections,
    )


async def handle_web_login_code(
    db: AsyncSession,
    user: User,
    code_text: str,
    messaging: MessagingProvider,
) -> bool:
    """Verify a one-time WhatsApp web login code and notify the user."""
    phone = user.phone_number or ""
    ok = await _USERS.verify_whatsapp_web_login_code(db, phone, code_text.strip())
    if ok:
        await messaging.send_text(
            phone,
            "Web login confirmed! You can now return to your browser.",
        )
    else:
        await messaging.send_text(
            phone,
            "Invalid or expired login code. Please request a new code on the website.",
        )
    return ok

