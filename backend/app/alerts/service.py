"""Service layer for alert subscriptions, event lifecycle, and idempotent dispatch."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import (
    AlertDeliveryStatus,
    AlertEvent,
    AlertEventStatus,
    AlertLog,
    AlertType,
    Subscription,
)
from app.alerts.schemas import (
    AlertEventCreateIn,
    AlertEventOut,
    AlertLogOut,
    SubscriptionCreate,
    SubscriptionOut,
    SubscriptionUpdate,
)
from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.protocols import MessagingProvider, SendResult
from app.users.models import (
    EmergencyContact,
    NumberChangeRequest,
    NumberChangeStatus,
    OptInStatus,
    User,
)

logger = logging.getLogger(__name__)

_VALID_EVENT_TRANSITIONS: dict[str, set[str]] = {
    AlertEventStatus.TRIGGERED.value: {
        AlertEventStatus.ACKNOWLEDGED.value,
        AlertEventStatus.ESCALATED.value,
        AlertEventStatus.RESOLVED.value,
    },
    AlertEventStatus.ACKNOWLEDGED.value: {
        AlertEventStatus.ESCALATED.value,
        AlertEventStatus.RESOLVED.value,
    },
    AlertEventStatus.ESCALATED.value: {
        AlertEventStatus.RESOLVED.value,
    },
    AlertEventStatus.RESOLVED.value: set(),
}


def _was_handed_over(result: SendResult) -> bool:
    """True only if a provider took the message and reported no failure.

    Dry runs (Twilio not configured) do not count.
    """
    return result.accepted and not str(result.message_id or "").startswith("dry-run")


def _to_event_out(
    event: AlertEvent, *, lat: float | None = None, lon: float | None = None
) -> AlertEventOut:
    return AlertEventOut(
        id=event.id,
        user_id=event.user_id,
        trip_id=event.trip_id,
        site_id=event.site_id,
        alert_type=event.alert_type,  # type: ignore[arg-type]
        severity=event.severity,  # type: ignore[arg-type]
        status=event.status,  # type: ignore[arg-type]
        lat=lat,
        lon=lon,
        details_jsonb=event.details_jsonb,
        triggered_at=event.triggered_at,
        acknowledged_at=event.acknowledged_at,
        escalated_at=event.escalated_at,
        resolved_at=event.resolved_at,
    )


class AlertService:
    """Manages subscriptions, alert events, and idempotent emergency contact dispatches."""

    async def list_subscriptions(
        self, db: AsyncSession, user_id: UUID
    ) -> list[SubscriptionOut]:
        rows = list(
            await db.scalars(
                select(Subscription)
                .where(Subscription.user_id == user_id, Subscription.is_active.is_(True))
                .order_by(Subscription.created_at.desc())
            )
        )
        return [SubscriptionOut.model_validate(row) for row in rows]

    async def upsert_subscription(
        self, db: AsyncSession, user_id: UUID, data: SubscriptionCreate
    ) -> SubscriptionOut:
        """Create or update the single active subscription for (user_id, site_id, channel)."""
        existing = await db.scalar(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.site_id == data.site_id,
                Subscription.channel == data.channel,
                Subscription.is_active.is_(True),
            )
        )
        if existing is not None:
            existing.preferred_send_time_ist = data.preferred_send_time_ist
            await db.commit()
            await db.refresh(existing)
            return SubscriptionOut.model_validate(existing)

        sub = Subscription(
            user_id=user_id,
            site_id=data.site_id,
            channel=data.channel,
            preferred_send_time_ist=data.preferred_send_time_ist,
            is_active=True,
        )
        db.add(sub)
        await db.commit()
        await db.refresh(sub)
        return SubscriptionOut.model_validate(sub)

    async def update_subscription(
        self,
        db: AsyncSession,
        user_id: UUID,
        subscription_id: UUID,
        data: SubscriptionUpdate,
    ) -> SubscriptionOut:
        sub = await db.get(Subscription, subscription_id)
        if sub is None:
            raise NotFoundError("Subscription not found.", code="SUBSCRIPTION_NOT_FOUND")
        if sub.user_id != user_id:
            raise AuthorizationError("Cannot modify another user's subscription.")

        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(sub, field, value)
        await db.commit()
        await db.refresh(sub)
        return SubscriptionOut.model_validate(sub)

    async def delete_subscription(
        self, db: AsyncSession, user_id: UUID, subscription_id: UUID
    ) -> None:
        sub = await db.get(Subscription, subscription_id)
        if sub is None:
            raise NotFoundError("Subscription not found.", code="SUBSCRIPTION_NOT_FOUND")
        if sub.user_id != user_id:
            raise AuthorizationError("Cannot delete another user's subscription.")
        sub.is_active = False
        await db.commit()

    async def create_alert_event(
        self, db: AsyncSession, user_id: UUID, data: AlertEventCreateIn
    ) -> AlertEventOut:
        loc_geom = (
            WKTElement(f"POINT({data.lon} {data.lat})", srid=4326)
            if data.lat is not None and data.lon is not None
            else None
        )
        event = AlertEvent(
            user_id=user_id,
            trip_id=data.trip_id,
            site_id=data.site_id,
            alert_type=data.alert_type,
            severity=data.severity,
            status=AlertEventStatus.TRIGGERED.value,
            last_known_location=loc_geom,
            details_jsonb=data.details_jsonb,
        )
        db.add(event)
        await db.commit()
        await db.refresh(event)
        return _to_event_out(event, lat=data.lat, lon=data.lon)

    async def transition_alert_event(
        self,
        db: AsyncSession,
        user_id: UUID,
        event_id: UUID,
        new_status: str,
        *,
        now: datetime | None = None,
    ) -> AlertEventOut:
        event = await db.get(AlertEvent, event_id)
        if event is None:
            raise NotFoundError("Alert event not found.", code="ALERT_EVENT_NOT_FOUND")
        if event.user_id != user_id:
            raise AuthorizationError("Cannot modify another user's alert event.")

        allowed = _VALID_EVENT_TRANSITIONS.get(event.status, set())
        if new_status not in allowed:
            raise ValidationDomainError(
                f"Invalid alert status transition: {event.status} -> {new_status}",
                code="INVALID_ALERT_TRANSITION",
            )

        ts = now or datetime.now(UTC)
        event.status = new_status
        if new_status == AlertEventStatus.ACKNOWLEDGED.value:
            event.acknowledged_at = ts
        elif new_status == AlertEventStatus.ESCALATED.value:
            event.escalated_at = ts
        elif new_status == AlertEventStatus.RESOLVED.value:
            event.resolved_at = ts

        await db.commit()
        await db.refresh(event)

        coords = (
            await db.execute(
                select(
                    func.ST_Y(AlertEvent.last_known_location),
                    func.ST_X(AlertEvent.last_known_location),
                ).where(AlertEvent.id == event.id)
            )
        ).first()
        lat = float(coords[0]) if coords and coords[0] is not None else None
        lon = float(coords[1]) if coords and coords[1] is not None else None
        return _to_event_out(event, lat=lat, lon=lon)

    async def _is_phone_in_cooling_off(
        self, db: AsyncSession, user_id: UUID, phone_number: str, now: datetime
    ) -> bool:
        settings = get_settings()
        cooling_cutoff = now - timedelta(hours=settings.NUMBER_CHANGE_COOLING_OFF_H)
        pending_req = await db.scalar(
            select(NumberChangeRequest).where(
                NumberChangeRequest.user_id == user_id,
                NumberChangeRequest.new_phone == phone_number,
                NumberChangeRequest.status.in_(
                    [NumberChangeStatus.PENDING.value, NumberChangeStatus.COOLING_OFF.value]
                ),
            )
        )
        if pending_req is None:
            return False
        if pending_req.cooling_off_until is not None:
            return pending_req.cooling_off_until > now
        return pending_req.expires_at > cooling_cutoff

    async def dispatch_to_emergency_contacts(
        self,
        db: AsyncSession,
        *,
        user: User,
        alert_event: AlertEvent | None,
        alert_type: str,
        template_name: str,
        message_body: str,
        idempotency_prefix: str,
        messaging: MessagingProvider | None = None,
        now: datetime | None = None,
        template_params: Sequence[str] | None = None,
    ) -> list[AlertLog]:
        """Send alerts to ACTIVE opted-in contacts, respecting cooling-off and idempotency.

        Every attempt is logged; a log is `SENT` only if a provider accepted the message
        and reported no delivery failure, otherwise `FAILED`.
        SMS fallback for critical templates is the provider's job.
        """
        ts = now or datetime.now(UTC)
        params = list(template_params) if template_params is not None else [message_body]
        contacts = list(
            await db.scalars(
                select(EmergencyContact).where(
                    EmergencyContact.user_id == user.id,
                    EmergencyContact.opt_in_status == OptInStatus.ACTIVE.value,
                )
            )
        )

        due: list[tuple[EmergencyContact, str]] = []
        for contact in contacts:
            if await self._is_phone_in_cooling_off(db, user.id, contact.phone_number, ts):
                continue

            idem_key = f"{idempotency_prefix}:{contact.id}"
            existing = await db.scalar(
                select(AlertLog).where(AlertLog.idempotency_key == idem_key)
            )
            if existing is None:
                due.append((contact, idem_key))

        async def _send(phone: str) -> str:
            if messaging is None:
                return AlertDeliveryStatus.FAILED.value
            try:
                res = await messaging.send_template(phone, template_name, user.language, params)
            except Exception:
                logger.exception("Alert %s failed for contact suffix=%s", template_name, phone[-4:])
                return AlertDeliveryStatus.FAILED.value
            if _was_handed_over(res):
                return AlertDeliveryStatus.SENT.value
            return AlertDeliveryStatus.FAILED.value

        # Send to everyone at once: confirming one delivery must not delay the next alert.
        # Only the network calls run concurrently; the database session stays sequential.
        statuses = await asyncio.gather(*(_send(contact.phone_number) for contact, _ in due))

        created_logs: list[AlertLog] = []
        for (contact, idem_key), delivery_status in zip(due, statuses, strict=True):
            log_row = AlertLog(
                user_id=user.id,
                site_id=alert_event.site_id if alert_event is not None else user.home_site_id,
                alert_event_id=alert_event.id if alert_event is not None else None,
                emergency_contact_id=contact.id,
                alert_type=alert_type,
                channel="WHATSAPP",
                template_name=template_name,
                status=delivery_status,
                idempotency_key=idem_key,
                sent_at=ts,
            )
            db.add(log_row)
            created_logs.append(log_row)

        await db.commit()
        return created_logs

    async def dispatch_daily_due_alerts(
        self,
        db: AsyncSession,
        now_ist: datetime,
        messaging: MessagingProvider | None = None,
    ) -> int:
        """Dispatch daily site advisories for subscriptions matching the IST minute."""
        target_hour = now_ist.hour
        target_minute = now_ist.minute
        subs = list(
            await db.scalars(select(Subscription).where(Subscription.is_active.is_(True)))
        )
        sent_count = 0
        date_str = now_ist.date().isoformat()
        for sub in subs:
            if (
                sub.preferred_send_time_ist.hour != target_hour
                or sub.preferred_send_time_ist.minute != target_minute
            ):
                continue
            idem_key = f"daily:{sub.user_id}:{sub.site_id}:{date_str}"
            if await db.scalar(select(AlertLog).where(AlertLog.idempotency_key == idem_key)):
                continue
            user = await db.get(User, sub.user_id)
            if user is None or not user.is_active:
                continue
            if messaging is not None:
                await messaging.send_template(
                    user.phone_number, "daily_advisory", user.language, [str(sub.site_id)]
                )
            db.add(
                AlertLog(
                    user_id=user.id,
                    site_id=sub.site_id,
                    alert_type=AlertType.DAILY.value,
                    channel=sub.channel,
                    template_name="daily_advisory",
                    status=AlertDeliveryStatus.SENT.value,
                    idempotency_key=idem_key,
                    sent_at=now_ist,
                )
            )
            sent_count += 1
        await db.commit()
        return sent_count

    async def dispatch_urgent_alerts(
        self,
        db: AsyncSession,
        transitions: Sequence[object],
        new_warnings: Sequence[object],
        messaging: MessagingProvider | None = None,
    ) -> int:
        """Placeholder-safe urgent alert dispatcher invoked on NO_GO transitions."""
        del transitions, new_warnings, messaging, db
        return 0

    async def list_user_alert_history(
        self, db: AsyncSession, user_id: UUID, limit: int = 50
    ) -> list[AlertLogOut]:
        rows = list(
            await db.scalars(
                select(AlertLog)
                .where(AlertLog.user_id == user_id)
                .order_by(AlertLog.sent_at.desc())
                .limit(limit)
            )
        )
        return [AlertLogOut.model_validate(row) for row in rows]
