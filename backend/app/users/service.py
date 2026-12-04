# FILE:                  backend/app/users/service.py
# PURPOSE:               Business logic for WhatsApp-keyed user onboarding, emergency contact opt-in `YES` workflow, two-sided phone number change, and web login code verification.
# FEATURES:              Emergency contacts (F18), WhatsApp sign-up (F22), Account changes (F25), Website login via WhatsApp (F26)
# TECH:                  SQLAlchemy async queries, `core/security.py` (JWT & OTP hashing), `MessagingProvider`, `NUMBER_CHANGE_COOLING_OFF_H`.
# CONTENTS TO IMPLEMENT:
#   - `class UserService`:
#     * `async def get_or_create_by_phone(db, phone_number: str) -> tuple[User, bool]`
#     * `async def update_profile(db, user: User, data: UserProfileUpdateIn) -> UserProfileOut`
#     * `async def add_emergency_contact(db, user: User, data: EmergencyContactCreateIn, messaging: MessagingProvider) -> EmergencyContactOut`
#       (creates `PENDING` contact and dispatches Meta opt-in request template asking contact to reply `YES`)
#     * `async def handle_contact_opt_in_reply(db, contact_phone: str, reply_text: str) -> bool`
#       (if `YES`, sets `opt_in_status="ACTIVE"` and `opted_in_at=now`; if `NO`/`STOP`, sets `DECLINED`/`REVOKED`)
#     * `async def remove_emergency_contact(db, user_id: UUID, contact_id: UUID) -> None`
#     * `async def initiate_number_change(db, user: User, new_phone: str, messaging: MessagingProvider) -> NumberChangeRequest`
#       (generates separate confirmation codes for old & new numbers)
#     * `async def confirm_number_change_side(db, phone: str, code: str, messaging: MessagingProvider) -> NumberChangeRequest`
#       (marks old/new confirmed; once both confirmed, starts `NUMBER_CHANGE_COOLING_OFF_H` timer; finalizes swap after cooling-off and sends security notice to old number)
#     * `async def start_whatsapp_web_login(db) -> WebLoginStartOut`
#     * `async def verify_whatsapp_web_login_code(db, phone_number: str, code: str) -> bool`
#     * `async def poll_whatsapp_web_login(db, login_id: UUID) -> WebLoginStatusOut`
# INPUTS:                Phone numbers, OTP codes, `UserProfileUpdateIn`, `EmergencyContactCreateIn`, `NUMBER_CHANGE_COOLING_OFF_H`.
# OUTPUTS:               Updated user/contact/auth rows, JWT pairs, and outbound WhatsApp security/opt-in templates.
# CONNECTS TO:           app/users/models.py, app/users/router.py, app/core/security.py, app/whatsapp/flows_*.py, app/jobs/safety_jobs.py.
# DATA NOTES:            All codes (`WebsiteLoginCode`, `NumberChangeRequest`) are stored hashed and expire automatically.
# GOTCHAS:               Two-sided number change MUST require BOTH old and new confirmations AND wait `NUMBER_CHANGE_COOLING_OFF_H` before swapping `users.phone_number`, then notify the old number.
# TODO:                  1) Implement `get_or_create_by_phone` and profile updates 2) Implement emergency contact opt-in `YES` workflow
#                        3) Implement two-sided number change with cooling-off finalization 4) Implement WhatsApp web login start/verify/poll.

"""User onboarding, emergency contacts, number change and web login.

ASSUMED INTERFACES (check these against the real files):
  core/security.py
    hash_otp_code(code: str) -> str
    create_access_token(user_id: UUID) -> str
    create_refresh_token(user_id: UUID) -> str
  core/protocols.py
    MessagingProvider.send_template(to, template_name, language_code, body_parameters)
      returning SendResult (a failure raises or sets accepted=False)
  core/config.py
    get_settings() with NUMBER_CHANGE_COOLING_OFF_H, WHATSAPP_BUSINESS_NUMBER
  users/models.py
    User, EmergencyContact, NumberChangeRequest, WebsiteLoginCode with the
    columns used below. User.phone_number is UNIQUE; User.language has a default.

Every public method that writes commits the session itself, so that no message
is sent about data that has not been saved. The session should use
expire_on_commit=False.
"""

import hmac
import logging
import secrets
import unicodedata
from datetime import UTC, datetime, timedelta
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ExternalProviderError
from app.core.protocols import MessagingProvider
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_otp_code,
)
from app.users.models import (
    EmergencyContact,
    NumberChangeRequest,
    User,
    WebsiteLoginCode,
)
from app.users.schemas import (
    EmergencyContactCreateIn,
    EmergencyContactOut,
    UserProfileOut,
    UserProfileUpdateIn,
    WebLoginStartOut,
    WebLoginStatusOut,
    mask_phone_number,
    normalize_phone_number,
)

logger = logging.getLogger(__name__)

# Defaults chosen for this file. Review them, or move them to config.
NUMBER_CHANGE_CODE_TTL = timedelta(minutes=15)
WEB_LOGIN_TTL = timedelta(minutes=5)
MAX_CODE_ATTEMPTS = 5
MAX_EMERGENCY_CONTACTS = 5
_LOGIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_LOGIN_CODE_LENGTH = 8

# TODO: these must match approved Meta templates and their languages.
TEMPLATE_CONTACT_OPT_IN = "emergency_contact_opt_in"
TEMPLATE_NUMBER_CHANGE_CODE = "number_change_code"
TEMPLATE_NUMBER_CHANGE_PENDING = "number_change_pending"
TEMPLATE_NUMBER_CHANGED = "number_changed_notice"


# Whole replies a contact may send, mapped to (decision, language of the reply).
_OPT_IN_REPLIES: dict[str, tuple[str, str]] = {
    "yes": ("YES", "en"),
    "contact_optin_yes": ("YES", "en"),
    "no": ("NO", "en"),
    "contact_optin_no": ("NO", "en"),
    "stop": ("STOP", "en"),
    "हाँ": ("YES", "hi"),
    "हां": ("YES", "hi"),
    "नहीं": ("NO", "hi"),
    "ಹೌದು": ("YES", "kn"),
    "ಇಲ್ಲ": ("NO", "kn"),
}


def parse_opt_in_reply(text: str) -> tuple[str, str] | None:
    """Read an opt-in answer. Only a clear whole reply counts, never a word inside a sentence."""
    cleaned = unicodedata.normalize("NFC", text).strip(" \t\r\n.,!?*'\"।")
    return _OPT_IN_REPLIES.get(cleaned.casefold())


class UserServiceError(Exception):
    """A request that cannot be carried out. The message is safe to show."""


def _now() -> datetime:
    return datetime.now(UTC)


async def _send_safely(
    messaging: MessagingProvider,
    to: str,
    template: str,
    language: str,
    parameters: list[str],
) -> bool:
    try:
        result = await messaging.send_template(to, template, language, parameters)
        if not result.accepted:
            logger.error(
                "Template %s to %s was not accepted", template, mask_phone_number(to)
            )
        return result.accepted
    except Exception as exc:  # provider errors vary
        # The exception text may contain the code or number, so log only its type.
        logger.error(
            "Template %s to %s failed (%s)",
            template,
            mask_phone_number(to),
            type(exc).__name__,
        )
        return False


class UserService:
    # --- Accounts -----------------------------------------------------------

    async def get_or_create_by_phone(
        self, db: AsyncSession, phone_number: str
    ) -> tuple[User, bool]:
        """Return (user, created).

        The webhook must try number-change confirmation BEFORE calling this,
        or the new number gets its own account and blocks the change.
        """
        user, created = await self._find_or_add_user(
            db, normalize_phone_number(phone_number)
        )
        await db.commit()
        return user, created

    async def _find_or_add_user(
        self, db: AsyncSession, phone: str
    ) -> tuple[User, bool]:
        query = select(User).where(User.phone_number == phone)
        user = await db.scalar(query)
        if user:
            return user, False

        reserved = await db.scalar(
            select(NumberChangeRequest.id)
            .where(
                NumberChangeRequest.new_phone == phone,
                NumberChangeRequest.status == "COOLING_OFF",
            )
            .limit(1)
        )
        if reserved:
            raise UserServiceError("This number is waiting to replace an old number.")

        try:
            async with db.begin_nested():
                user = User(phone_number=phone)
                db.add(user)
        except IntegrityError:
            # Another request created the same user first.
            user = await db.scalar(query)
            if user is None:
                raise
            return user, False
        await db.refresh(user)
        return user, True

    async def update_profile(
        self, db: AsyncSession, user: User, data: UserProfileUpdateIn
    ) -> UserProfileOut:
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(user, field, value)
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise UserServiceError("One of the profile values is not valid.") from exc
        await db.refresh(user)
        return UserProfileOut.model_validate(user)

    # --- Emergency contacts -------------------------------------------------

    async def add_emergency_contact(
        self,
        db: AsyncSession,
        user: User,
        data: EmergencyContactCreateIn,
        messaging: MessagingProvider,
    ) -> EmergencyContactOut:
        """Create a PENDING contact and ask them to opt in.

        If sending fails, opt_in_requested_at stays empty. Adding the same
        contact again retries.
        """
        if data.phone_number == user.phone_number:
            raise UserServiceError("You cannot add your own number.")

        # Lock the user so parallel requests cannot exceed the limit.
        await db.execute(select(User.id).where(User.id == user.id).with_for_update())
        contacts = (
            await db.scalars(
                select(EmergencyContact).where(EmergencyContact.user_id == user.id)
            )
        ).all()
        contact = next(
            (c for c in contacts if c.phone_number == data.phone_number), None
        )

        if contact is None:
            if len(contacts) >= MAX_EMERGENCY_CONTACTS:
                raise UserServiceError("Emergency contact limit reached.")
            contact = EmergencyContact(
                user_id=user.id,
                name=data.name,
                phone_number=data.phone_number,
                opt_in_status="PENDING",
            )
            db.add(contact)
        elif contact.opt_in_status in ("DECLINED", "REVOKED"):
            # Removing and re-adding bypasses this; rate-limit in the router.
            raise UserServiceError("This person has refused emergency alerts.")
        await db.commit()
        await db.refresh(contact)

        if contact.opt_in_status == "PENDING" and contact.opt_in_requested_at is None:
            sent = await _send_safely(
                messaging,
                contact.phone_number,
                TEMPLATE_CONTACT_OPT_IN,
                user.language,
                [contact.name, user.display_name or user.phone_number],
            )
            if sent:
                contact.opt_in_requested_at = _now()
                await db.commit()
        return EmergencyContactOut.model_validate(contact)

    async def handle_contact_opt_in_reply(
        self, db: AsyncSession, contact_phone: str, reply_text: str
    ) -> bool:
        """Apply a YES, NO or STOP reply. Return True if anything changed.

        YES and NO answer only the most recent request, so one reply never
        consents to several users. STOP applies to every user.
        """
        parsed = parse_opt_in_reply(reply_text)
        if parsed is None:
            return False
        reply = parsed[0]
        phone = normalize_phone_number(contact_phone)

        query = (
            select(EmergencyContact)
            .where(
                EmergencyContact.phone_number == phone,
                EmergencyContact.opt_in_status.in_(("PENDING", "ACTIVE")),
            )
            .with_for_update()
        )
        if reply != "STOP":
            query = (
                query.where(
                    EmergencyContact.opt_in_status == "PENDING",
                    EmergencyContact.opt_in_requested_at.is_not(None),
                )
                .order_by(EmergencyContact.opt_in_requested_at.desc())
                .limit(1)
            )
        contacts = (await db.scalars(query)).all()

        for contact in contacts:
            if reply == "YES":
                contact.opt_in_status = "ACTIVE"
                contact.opted_in_at = _now()
            elif contact.opt_in_status == "ACTIVE":
                contact.opt_in_status = "REVOKED"
            else:
                contact.opt_in_status = "DECLINED"
        await db.commit()
        return bool(contacts)

    async def remove_emergency_contact(
        self, db: AsyncSession, user_id: UUID, contact_id: UUID
    ) -> None:
        contact = await db.scalar(
            select(EmergencyContact).where(
                EmergencyContact.id == contact_id,
                EmergencyContact.user_id == user_id,
            )
        )
        if contact is None:
            raise UserServiceError("Contact not found.")
        await db.delete(contact)
        await db.commit()

    # --- Number change ------------------------------------------------------

    async def initiate_number_change(
        self,
        db: AsyncSession,
        user: User,
        new_phone: str,
        messaging: MessagingProvider,
    ) -> NumberChangeRequest:
        new_phone = normalize_phone_number(new_phone)
        old_phone = user.phone_number
        if new_phone == old_phone:
            raise UserServiceError("The new number is the same as the current one.")

        await db.execute(select(User.id).where(User.id == user.id).with_for_update())
        if await db.scalar(select(User.id).where(User.phone_number == new_phone)):
            raise UserServiceError("That number cannot be used.")

        # Only one open request per user.
        await db.execute(
            update(NumberChangeRequest)
            .where(
                NumberChangeRequest.user_id == user.id,
                NumberChangeRequest.status.in_(("PENDING", "COOLING_OFF")),
            )
            .values(status="CANCELLED")
        )

        old_code = f"{secrets.randbelow(1_000_000):06d}"
        new_code = f"{secrets.randbelow(1_000_000):06d}"
        request = NumberChangeRequest(
            user_id=user.id,
            old_phone=old_phone,
            new_phone=new_phone,
            old_code_hash=hash_otp_code(old_code),
            new_code_hash=hash_otp_code(new_code),
            status="PENDING",
            failed_attempts=0,
            expires_at=_now() + NUMBER_CHANGE_CODE_TTL,
        )
        db.add(request)
        await db.commit()
        await db.refresh(request)

        for phone, code in ((old_phone, old_code), (new_phone, new_code)):
            if not await _send_safely(
                messaging, phone, TEMPLATE_NUMBER_CHANGE_CODE, user.language, [code]
            ):
                request.status = "CANCELLED"
                await db.commit()
                raise UserServiceError("Could not send the codes. Please try again.")
        return request

    async def confirm_number_change_side(
        self,
        db: AsyncSession,
        phone: str,
        code: str,
        messaging: MessagingProvider,
    ) -> NumberChangeRequest:
        """Confirm one side. The swap itself happens in
        finalize_due_number_changes, after the cooling-off period."""
        phone = normalize_phone_number(phone)
        code_hash = hash_otp_code(code.strip())
        now = _now()
        requests = (
            await db.scalars(
                select(NumberChangeRequest)
                .where(
                    or_(
                        NumberChangeRequest.old_phone == phone,
                        NumberChangeRequest.new_phone == phone,
                    ),
                    NumberChangeRequest.status == "PENDING",
                    NumberChangeRequest.expires_at > now,
                )
                .with_for_update()
            )
        ).all()

        for request in requests:
            side = "old" if request.old_phone == phone else "new"
            expected = getattr(request, f"{side}_code_hash")
            if not hmac.compare_digest(expected, code_hash):
                continue
            if getattr(request, f"{side}_confirmed_at") is None:
                setattr(request, f"{side}_confirmed_at", now)

            both = bool(request.old_confirmed_at and request.new_confirmed_at)
            if both:
                request.status = "COOLING_OFF"
                request.cooling_off_until = now + timedelta(
                    hours=get_settings().NUMBER_CHANGE_COOLING_OFF_H
                )
            await db.commit()
            if both:
                user = await db.get(User, request.user_id)
                await _send_safely(
                    messaging,
                    request.old_phone,
                    TEMPLATE_NUMBER_CHANGE_PENDING,
                    user.language,
                    [mask_phone_number(request.new_phone)],
                )
            return request

        for request in requests:
            request.failed_attempts += 1
            if request.failed_attempts >= MAX_CODE_ATTEMPTS:
                request.status = "CANCELLED"
        await db.commit()
        raise UserServiceError("The code is wrong or has expired.")

    async def cancel_number_change(self, db: AsyncSession, user_id: UUID) -> bool:
        """Let the account owner stop a change, including during cooling-off."""
        result = await db.execute(
            update(NumberChangeRequest)
            .where(
                NumberChangeRequest.user_id == user_id,
                NumberChangeRequest.status.in_(("PENDING", "COOLING_OFF")),
            )
            .values(status="CANCELLED")
        )
        await db.commit()
        return result.rowcount > 0

    async def finalize_due_number_changes(
        self, db: AsyncSession, messaging: MessagingProvider
    ) -> int:
        """Swap numbers whose cooling-off has ended. Run from safety_jobs.py."""
        completed = 0
        while True:
            # One request per transaction; skip rows another worker holds.
            request = await db.scalar(
                select(NumberChangeRequest)
                .where(
                    NumberChangeRequest.status == "COOLING_OFF",
                    NumberChangeRequest.cooling_off_until <= _now(),
                )
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if request is None:
                return completed

            user = await db.scalar(
                select(User).where(User.id == request.user_id).with_for_update()
            )
            swapped = False
            if (
                user is not None
                and user.phone_number == request.old_phone
                and request.old_confirmed_at
                and request.new_confirmed_at
            ):
                try:
                    async with db.begin_nested():
                        user.phone_number = request.new_phone
                        # Sign out sessions opened under the old number.
                        user.tokens_valid_after = _now()
                    swapped = True
                except IntegrityError:
                    await db.refresh(user)

            request.status = "COMPLETED" if swapped else "CANCELLED"
            old_phone, new_phone = request.old_phone, request.new_phone
            language = user.language if swapped else None
            await db.commit()

            if swapped:
                completed += 1
                await _send_safely(
                    messaging,
                    old_phone,
                    TEMPLATE_NUMBER_CHANGED,
                    language,
                    [mask_phone_number(new_phone)],
                )

    # --- Web login ----------------------------------------------------------

    async def start_whatsapp_web_login(
        self, db: AsyncSession, phone_number: str | None = None
    ) -> WebLoginStartOut:
        settings = get_settings()
        business_number = settings.WHATSAPP_BUSINESS_NUMBER or settings.TWILIO_WHATSAPP_FROM
        if not business_number:
            raise ExternalProviderError(
                "WhatsApp login is not configured.", http_status=503
            )
        code = "".join(
            secrets.choice(_LOGIN_ALPHABET) for _ in range(_LOGIN_CODE_LENGTH)
        )
        login = WebsiteLoginCode(
            code_hash=hash_otp_code(code),
            status="PENDING",
            expires_at=_now() + WEB_LOGIN_TTL,
        )
        db.add(login)
        await db.commit()
        await db.refresh(login)

        otp_sent = False
        if phone_number:
            from app.services.twilio_service import TwilioMessagingService

            twilio_svc = TwilioMessagingService(settings)
            if twilio_svc.is_configured:
                try:
                    await twilio_svc.send_whatsapp(
                        phone_number,
                        f"Matsya Coastal Safety login code: {code}\n"
                        f"Reply with LOGIN {code} or tap Verify in the app.",
                    )
                    otp_sent = True
                except Exception as exc:
                    logger.warning(
                        "Outbound Twilio WhatsApp login skipped (%s); deep link remains valid.",
                        type(exc).__name__,
                    )

        number = "".join(ch for ch in business_number if ch.isdigit())
        return WebLoginStartOut(
            login_id=login.id,
            code=code,
            whatsapp_deep_link=f"https://wa.me/{number}?text={quote('LOGIN ' + code)}",
            expires_at=login.expires_at,
            otp_sent=otp_sent,
        )

    async def verify_whatsapp_web_login_code(
        self, db: AsyncSession, phone_number: str, code: str
    ) -> bool:
        """Link a login code to the sender of a WhatsApp message.

        `phone_number` must come from a signature-verified webhook. Ask the
        user to confirm the login before calling this (phishing protection).
        """
        phone = normalize_phone_number(phone_number)
        login = await db.scalar(
            select(WebsiteLoginCode)
            .where(
                WebsiteLoginCode.code_hash == hash_otp_code(code.strip().upper()),
                WebsiteLoginCode.status == "PENDING",
                WebsiteLoginCode.expires_at > _now(),
            )
            .with_for_update()
        )
        if login is None:
            await db.rollback()
            return False
        user, _ = await self._find_or_add_user(db, phone)
        if not user.is_active:
            await db.rollback()
            return False
        login.user_id = user.id
        login.phone_number = phone
        login.verified_at = _now()
        login.status = "VERIFIED"
        await db.commit()
        return True

    async def dev_verify_and_issue_tokens(
        self, db: AsyncSession, phone_number: str, code: str
    ) -> WebLoginStatusOut | None:
        """Verify login code in PostgreSQL and issue JWT tokens directly in local dev."""
        phone = normalize_phone_number(phone_number)
        login = await db.scalar(
            select(WebsiteLoginCode)
            .where(
                WebsiteLoginCode.code_hash == hash_otp_code(code.strip().upper()),
                WebsiteLoginCode.status == "PENDING",
                WebsiteLoginCode.expires_at > _now(),
            )
            .with_for_update()
        )
        if login is None:
            await db.rollback()
            return None
        user, _ = await self._find_or_add_user(db, phone)
        if not user.is_active:
            await db.rollback()
            return None
        login.user_id = user.id
        login.phone_number = phone
        login.verified_at = _now()
        login.status = "CONSUMED"
        tokens = WebLoginStatusOut(
            status="VERIFIED",
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )
        await db.commit()
        return tokens

    async def poll_whatsapp_web_login(
        self, db: AsyncSession, login_id: UUID
    ) -> WebLoginStatusOut:
        """Issue tokens exactly once for a VERIFIED login."""
        now = _now()
        # A single conditional UPDATE: only one concurrent poll can win.
        user_id = await db.scalar(
            update(WebsiteLoginCode)
            .where(
                WebsiteLoginCode.id == login_id,
                WebsiteLoginCode.status == "VERIFIED",
                WebsiteLoginCode.expires_at > now,
            )
            .values(status="CONSUMED")
            .returning(WebsiteLoginCode.user_id)
        )
        if user_id is not None:
            # If token creation fails, nothing is committed.
            result = WebLoginStatusOut(
                status="VERIFIED",
                access_token=create_access_token(user_id),
                refresh_token=create_refresh_token(user_id),
            )
            await db.commit()
            return result

        pending = await db.scalar(
            select(WebsiteLoginCode.id).where(
                WebsiteLoginCode.id == login_id,
                WebsiteLoginCode.status == "PENDING",
                WebsiteLoginCode.expires_at > now,
            )
        )
        return WebLoginStatusOut(status="PENDING" if pending else "EXPIRED")