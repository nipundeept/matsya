"""Safety domain services: geofencing, helplines, trip lifecycle, and SOS alerts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.models import (
    AlertDeliveryStatus,
    AlertEvent,
    AlertEventStatus,
    AlertEventType,
    AlertSeverity,
    AlertType,
)
from app.alerts.service import AlertService
from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.protocols import MessagingProvider
from app.safety.models import (
    Helpline,
    RestrictedZone,
    SosEvent,
    SosStatus,
    Trip,
    TripLocationPing,
    TripStatus,
)
from app.safety.schemas import (
    CELLULAR_WARNING,
    SOS_DISCLAIMER,
    GeofenceCheckOut,
    HelplineAdminIn,
    HelplineOut,
    OverdueCheckOut,
    SosEventOut,
    SosTriggerIn,
    TripLocationPingIn,
    TripLocationPingOut,
    TripOut,
    TripStartIn,
)
from app.users.models import User

_SOS_TEMPLATE = "sos_emergency_alert"
_SOS_CANCEL_TEMPLATE = "sos_cancelled_alert"
_SOS_HELPLINES = "Indian Coast Guard 1554, Emergency 112."
_LOCATION_UNKNOWN = {
    "en": "unknown (no GPS from the phone)",
    "hi": "अज्ञात (फ़ोन से GPS नहीं मिला)",
    "kn": "ತಿಳಿದಿಲ್ಲ (ಫೋನ್‌ನಿಂದ GPS ಸಿಗಲಿಲ್ಲ)",
}


def _point(lat: float | None, lon: float | None) -> WKTElement | None:
    if lat is None or lon is None:
        return None
    return WKTElement(f"POINT({lon} {lat})", srid=4326)


def _sos_location_text(lat: float | None, lon: float | None, lang: str) -> str:
    if lat is None or lon is None:
        return _LOCATION_UNKNOWN.get(lang, _LOCATION_UNKNOWN["en"])
    position = f"{lat:.5f},{lon:.5f}"
    return f"{position} https://maps.google.com/?q={position}"


def _localized_helpline_name(h: Helpline, lang: str) -> str:
    if lang == "kn" and h.name_kn:
        return h.name_kn
    if lang == "hi" and h.name_hi:
        return h.name_hi
    return h.name_en


class GeofenceService:
    """Checks GPS points against authoritative restricted_zones polygons."""

    async def check_point(
        self,
        db: AsyncSession,
        lat: float,
        lon: float,
        now: datetime | None = None,
    ) -> GeofenceCheckOut:
        ts = now or datetime.now(UTC)
        total_active = await db.scalar(
            select(func.count()).select_from(RestrictedZone).where(RestrictedZone.is_active.is_(True))
        )
        if not total_active:
            return GeofenceCheckOut(
                in_restricted_zone=False,
                zones=[],
                dataset_populated=False,
            )

        pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        rows = list(
            await db.scalars(
                select(RestrictedZone).where(
                    RestrictedZone.is_active.is_(True),
                    (RestrictedZone.active_from.is_(None)) | (RestrictedZone.active_from <= ts),
                    (RestrictedZone.active_to.is_(None)) | (RestrictedZone.active_to >= ts),
                    func.ST_Intersects(RestrictedZone.geom, pt),
                )
            )
        )
        zones = [
            {
                "id": str(z.id),
                "name": z.name,
                "zone_type": z.zone_type,
                "authority": z.authority,
            }
            for z in rows
        ]
        return GeofenceCheckOut(
            in_restricted_zone=bool(zones),
            zones=zones,
            dataset_populated=True,
        )


class HelplineService:
    """Manages official verified emergency helplines."""

    async def list_active_helplines(
        self, db: AsyncSession, lang: str = "en"
    ) -> list[HelplineOut]:
        rows = list(
            await db.scalars(
                select(Helpline)
                .where(Helpline.is_active.is_(True))
                .order_by(Helpline.display_order.asc(), Helpline.name_en.asc())
            )
        )
        return [
            HelplineOut(
                id=h.id,
                name=_localized_helpline_name(h, lang),
                category=h.category,  # type: ignore[arg-type]
                phone_number=h.phone_number,
                whatsapp_number=h.whatsapp_number,
                is_official=h.is_official,
            )
            for h in rows
        ]

    async def upsert_helpline(
        self,
        db: AsyncSession,
        data: HelplineAdminIn,
        helpline_id: UUID | None = None,
    ) -> HelplineOut:
        if helpline_id is not None:
            row = await db.get(Helpline, helpline_id)
            if row is None:
                raise NotFoundError("Helpline not found.", code="HELPLINE_NOT_FOUND")
            for field, val in data.model_dump().items():
                setattr(row, field, val)
        else:
            row = Helpline(**data.model_dump())
            db.add(row)
        await db.commit()
        await db.refresh(row)
        return HelplineOut(
            id=row.id,
            name=row.name_en,
            category=row.category,  # type: ignore[arg-type]
            phone_number=row.phone_number,
            whatsapp_number=row.whatsapp_number,
            is_official=row.is_official,
        )

    async def deactivate_helpline(self, db: AsyncSession, helpline_id: UUID) -> None:
        row = await db.get(Helpline, helpline_id)
        if row is None:
            raise NotFoundError("Helpline not found.", code="HELPLINE_NOT_FOUND")
        row.is_active = False
        await db.commit()


class TripService:
    """Manages fishing trips, GPS breadcrumb pings, and overdue escalation."""

    def __init__(self) -> None:
        self._alerts = AlertService()

    async def start_trip(
        self, db: AsyncSession, user: User, data: TripStartIn
    ) -> TripOut:
        open_statuses = [
            TripStatus.ACTIVE.value,
            TripStatus.EXTENDED.value,
            TripStatus.OVERDUE.value,
            TripStatus.OVERDUE_REMINDED.value,
        ]
        existing = list(
            await db.scalars(
                select(Trip).where(Trip.user_id == user.id, Trip.status.in_(open_statuses))
            )
        )
        now = datetime.now(UTC)
        for prev in existing:
            prev.status = TripStatus.COMPLETED.value
            prev.checked_in_at = now

        trip = Trip(
            user_id=user.id,
            site_id=data.site_id,
            expected_return_site_id=data.expected_return_site_id,
            crew_count=data.crew_count,
            vessel_info=data.vessel_info,
            expected_return_at=data.expected_return_at,
            status=TripStatus.ACTIVE.value,
        )
        db.add(trip)
        await db.commit()
        await db.refresh(trip)
        return TripOut.model_validate(trip)

    async def get_active_trip(self, db: AsyncSession, user_id: UUID) -> TripOut | None:
        trip = await db.scalar(
            select(Trip)
            .where(
                Trip.user_id == user_id,
                Trip.status.in_(
                    [
                        TripStatus.ACTIVE.value,
                        TripStatus.EXTENDED.value,
                        TripStatus.OVERDUE.value,
                        TripStatus.OVERDUE_REMINDED.value,
                        TripStatus.ESCALATED.value,
                        TripStatus.SOS.value,
                    ]
                ),
            )
            .order_by(Trip.started_at.desc())
            .limit(1)
        )
        return TripOut.model_validate(trip) if trip is not None else None

    async def record_ping(
        self,
        db: AsyncSession,
        user: User,
        trip_id: UUID,
        data: TripLocationPingIn,
    ) -> TripLocationPingOut:
        trip = await db.get(Trip, trip_id)
        if trip is None:
            raise NotFoundError("Trip not found.", code="TRIP_NOT_FOUND")
        if trip.user_id != user.id:
            raise AuthorizationError("Cannot record telemetry for another user's trip.")

        ping = TripLocationPing(
            trip_id=trip.id,
            geom=WKTElement(f"POINT({data.lon} {data.lat})", srid=4326),
            speed_knots=data.speed_knots,
            heading_deg=data.heading_deg,
            metadata_jsonb=data.metadata_jsonb,
            recorded_at=data.recorded_at or datetime.now(UTC),
        )
        db.add(ping)
        await db.commit()
        await db.refresh(ping)
        return TripLocationPingOut(
            id=ping.id,
            trip_id=ping.trip_id,
            lat=data.lat,
            lon=data.lon,
            speed_knots=ping.speed_knots,
            heading_deg=ping.heading_deg,
            metadata_jsonb=ping.metadata_jsonb,
            recorded_at=ping.recorded_at,
        )

    async def extend_trip(
        self,
        db: AsyncSession,
        user: User,
        trip_id: UUID,
        new_expected_return_at: datetime,
    ) -> TripOut:
        trip = await db.get(Trip, trip_id)
        if trip is None:
            raise NotFoundError("Trip not found.", code="TRIP_NOT_FOUND")
        if trip.user_id != user.id:
            raise AuthorizationError("Cannot extend another user's trip.")
        if trip.status in (TripStatus.SAFE.value, TripStatus.COMPLETED.value):
            raise ValidationDomainError("Trip is already completed.", code="TRIP_CLOSED")

        trip.extended_until = new_expected_return_at
        trip.status = TripStatus.EXTENDED.value
        await db.commit()
        await db.refresh(trip)
        return TripOut.model_validate(trip)

    async def checkin_safe(
        self, db: AsyncSession, user: User, trip_id: UUID
    ) -> TripOut:
        trip = await db.get(Trip, trip_id)
        if trip is None:
            raise NotFoundError("Trip not found.", code="TRIP_NOT_FOUND")
        if trip.user_id != user.id:
            raise AuthorizationError("Cannot check in another user's trip.")

        trip.status = TripStatus.SAFE.value
        trip.checked_in_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(trip)
        return TripOut.model_validate(trip)

    async def process_overdue_trips(
        self,
        db: AsyncSession,
        now: datetime | None = None,
        grace_minutes: int | None = None,
        messaging: MessagingProvider | None = None,
        escalation_delay_minutes: int = 30,
    ) -> OverdueCheckOut:
        ts = now or datetime.now(UTC)
        grace = grace_minutes if grace_minutes is not None else get_settings().TRIP_GRACE_MINUTES
        reminded_ids: list[UUID] = []
        escalated_ids: list[UUID] = []

        # Stage 1: ACTIVE / EXTENDED past deadline + TRIP_GRACE_MINUTES -> reminder to fisher.
        candidates = list(
            await db.scalars(
                select(Trip).where(
                    Trip.status.in_([TripStatus.ACTIVE.value, TripStatus.EXTENDED.value])
                )
            )
        )
        for trip in candidates:
            deadline = trip.extended_until or trip.expected_return_at
            if ts > deadline + timedelta(minutes=grace):
                user = await db.get(User, trip.user_id)
                if user is not None and messaging is not None:
                    await messaging.send_template(
                        user.phone_number,
                        "trip_overdue_reminder",
                        user.language,
                        [deadline.isoformat()],
                    )
                trip.status = TripStatus.OVERDUE_REMINDED.value
                trip.reminder_sent_at = ts
                reminded_ids.append(trip.id)

        # Stage 2: OVERDUE_REMINDED past escalation buffer -> escalate to ACTIVE contacts.
        reminded_trips = list(
            await db.scalars(
                select(Trip).where(Trip.status == TripStatus.OVERDUE_REMINDED.value)
            )
        )
        for trip in reminded_trips:
            if (
                trip.reminder_sent_at is not None
                and ts > trip.reminder_sent_at + timedelta(minutes=escalation_delay_minutes)
            ):
                user = await db.get(User, trip.user_id)
                if user is not None:
                    event = AlertEvent(
                        user_id=user.id,
                        trip_id=trip.id,
                        site_id=trip.site_id,
                        alert_type=AlertEventType.TRIP_OVERDUE.value,
                        severity=AlertSeverity.HIGH.value,
                        status=AlertEventStatus.ESCALATED.value,
                        escalated_at=ts,
                        details_jsonb={"trip_id": str(trip.id)},
                    )
                    db.add(event)
                    await db.flush()
                    await self._alerts.dispatch_to_emergency_contacts(
                        db,
                        user=user,
                        alert_event=event,
                        alert_type=AlertType.TRIP_OVERDUE.value,
                        template_name="trip_overdue_escalation",
                        message_body=(
                            f"Overdue sea trip alert for {user.display_name or user.phone_number}"
                        ),
                        idempotency_prefix=f"trip_overdue:{trip.id}",
                        messaging=messaging,
                        now=ts,
                    )
                trip.status = TripStatus.ESCALATED.value
                trip.escalated_at = ts
                escalated_ids.append(trip.id)

        await db.commit()
        return OverdueCheckOut(
            checked_at=ts,
            reminded_trip_ids=reminded_ids,
            escalated_trip_ids=escalated_ids,
        )


class SosService:
    """Triggers and cancels one-tap SOS broadcasts to ACTIVE opted-in contacts."""

    def __init__(self) -> None:
        self._alerts = AlertService()

    async def trigger_sos(
        self,
        db: AsyncSession,
        user: User,
        data: SosTriggerIn,
        messaging: MessagingProvider | None = None,
    ) -> SosEventOut:
        now = datetime.now(UTC)
        sos = SosEvent(
            user_id=user.id,
            trip_id=data.trip_id,
            location=_point(data.lat, data.lon),
            note=data.note,
            status=SosStatus.ACTIVE.value,
            triggered_at=now,
        )
        db.add(sos)
        await db.flush()

        if data.trip_id is not None:
            trip = await db.get(Trip, data.trip_id)
            if trip is not None and trip.user_id == user.id:
                trip.status = TripStatus.SOS.value

        sos.notified_contacts_count = await self._broadcast(
            db,
            user,
            sos,
            lat=data.lat,
            lon=data.lon,
            idempotency_prefix=f"sos:{sos.id}",
            messaging=messaging,
            now=now,
        )
        await db.commit()
        await db.refresh(sos)
        return self._to_out(sos, data.lat, data.lon)

    async def update_location(
        self,
        db: AsyncSession,
        user: User,
        sos_id: UUID,
        lat: float,
        lon: float,
        messaging: MessagingProvider | None = None,
    ) -> SosEventOut:
        """Attach a position to an active SOS and alert contacts again.

        `notified_contacts_count` in the result counts this send only.
        """
        sos = await self._owned_sos(db, user, sos_id)
        if sos.status != SosStatus.ACTIVE.value:
            raise ValidationDomainError("SOS is no longer active.", code="SOS_NOT_ACTIVE")
        now = datetime.now(UTC)
        sos.location = _point(lat, lon)
        delivered = await self._broadcast(
            db,
            user,
            sos,
            lat=lat,
            lon=lon,
            # Unique per attempt, so a failed send can be retried with the next pin.
            idempotency_prefix=f"sos_loc:{sos.id}:{int(now.timestamp() * 1000)}",
            messaging=messaging,
            now=now,
        )
        sos.notified_contacts_count = max(sos.notified_contacts_count, delivered)
        await db.commit()
        await db.refresh(sos)
        return self._to_out(sos, lat, lon).model_copy(
            update={"notified_contacts_count": delivered}
        )

    async def cancel_sos(
        self,
        db: AsyncSession,
        user: User,
        sos_id: UUID,
        messaging: MessagingProvider | None = None,
    ) -> SosEventOut:
        sos = await self._owned_sos(db, user, sos_id)
        sos.status = SosStatus.CANCELLED.value
        sos.cancelled_at = datetime.now(UTC)
        # Save the cancellation first: a messaging failure must never undo it.
        await db.commit()
        await db.refresh(sos)

        coords = (
            await db.execute(
                select(func.ST_Y(SosEvent.location), func.ST_X(SosEvent.location)).where(
                    SosEvent.id == sos.id
                )
            )
        ).first()
        lat = float(coords[0]) if coords and coords[0] is not None else None
        lon = float(coords[1]) if coords and coords[1] is not None else None

        logs = await self._alerts.dispatch_to_emergency_contacts(
            db,
            user=user,
            alert_event=None,
            alert_type=AlertType.SOS.value,
            template_name=_SOS_CANCEL_TEMPLATE,
            message_body="",
            template_params=[user.display_name or user.phone_number, _SOS_HELPLINES],
            idempotency_prefix=f"sos_cancel:{sos.id}",
            messaging=messaging,
            now=sos.cancelled_at,
        )
        delivered = sum(log.status != AlertDeliveryStatus.FAILED.value for log in logs)
        return self._to_out(sos, lat, lon).model_copy(
            update={"cancel_notified_contacts_count": delivered}
        )

    async def _broadcast(
        self,
        db: AsyncSession,
        user: User,
        sos: SosEvent,
        *,
        lat: float | None,
        lon: float | None,
        idempotency_prefix: str,
        messaging: MessagingProvider | None,
        now: datetime,
    ) -> int:
        """Record the alert event, message ACTIVE contacts, and return how many were sent to."""
        event = AlertEvent(
            user_id=user.id,
            trip_id=sos.trip_id,
            site_id=user.home_site_id,
            alert_type=AlertEventType.SOS.value,
            severity=AlertSeverity.CRITICAL.value,
            status=AlertEventStatus.TRIGGERED.value,
            last_known_location=_point(lat, lon),
            triggered_at=now,
            details_jsonb={"sos_id": str(sos.id), "note": sos.note},
        )
        db.add(event)
        await db.flush()

        sent_at = now.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %H:%M IST")
        logs = await self._alerts.dispatch_to_emergency_contacts(
            db,
            user=user,
            alert_event=event,
            alert_type=AlertType.SOS.value,
            template_name=_SOS_TEMPLATE,
            message_body="",
            template_params=[
                user.display_name or user.phone_number,
                sent_at,
                _sos_location_text(lat, lon, user.language),
                _SOS_HELPLINES,
            ],
            idempotency_prefix=idempotency_prefix,
            messaging=messaging,
            now=now,
        )
        return sum(log.status != AlertDeliveryStatus.FAILED.value for log in logs)

    @staticmethod
    async def _owned_sos(db: AsyncSession, user: User, sos_id: UUID) -> SosEvent:
        sos = await db.get(SosEvent, sos_id)
        if sos is None:
            raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
        if sos.user_id != user.id:
            raise AuthorizationError("Cannot change another user's SOS event.")
        return sos

    @staticmethod
    def _to_out(sos: SosEvent, lat: float | None, lon: float | None) -> SosEventOut:
        return SosEventOut(
            id=sos.id,
            status=sos.status,  # type: ignore[arg-type]
            lat=lat,
            lon=lon,
            notified_contacts_count=sos.notified_contacts_count,
            triggered_at=sos.triggered_at,
            cancelled_at=sos.cancelled_at,
            cellular_warning=CELLULAR_WARNING,
            disclaimer=SOS_DISCLAIMER,
        )
