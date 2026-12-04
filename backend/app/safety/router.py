"""FastAPI router for SOS, safe-harbour routing, trips, geofence checks, and helplines."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.core.dependencies import (
    DbSession,
    get_current_user,
    get_optional_user,
)
from app.core.protocols import MessagingProvider
from app.safety.routing import SafeRoutingService
from app.safety.schemas import (
    GeofenceCheckOut,
    HelplineOut,
    OverdueCheckOut,
    SafeLocationOut,
    SafeRouteIn,
    SafeRouteOut,
    SosEventOut,
    SosTriggerIn,
    TripExtendIn,
    TripLocationPingIn,
    TripLocationPingOut,
    TripOut,
    TripStartIn,
)
from app.safety.service import (
    GeofenceService,
    HelplineService,
    SosService,
    TripService,
)
from app.users.models import User

router = APIRouter(prefix="/api/v1/safety", tags=["safety"])

CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]

routing_service = SafeRoutingService()
geofence_service = GeofenceService()
helpline_service = HelplineService()
trip_service = TripService()
sos_service = SosService()


def _optional_messaging(request: Request) -> MessagingProvider | None:
    return getattr(request.app.state, "messaging", None)


@router.post("/sos", response_model=SosEventOut, status_code=201)
async def trigger_sos(
    body: SosTriggerIn,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> SosEventOut:
    """Trigger one-tap SOS broadcast to ACTIVE opted-in emergency contacts."""
    return await sos_service.trigger_sos(
        db, user, body, messaging=_optional_messaging(request)
    )


@router.post("/sos/{sos_id}/cancel", response_model=SosEventOut)
async def cancel_sos(
    sos_id: UUID,
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> SosEventOut:
    """Cancel an active SOS and notify ACTIVE opted-in emergency contacts."""
    return await sos_service.cancel_sos(
        db, user, sos_id, messaging=_optional_messaging(request)
    )


@router.post("/route", response_model=SafeRouteOut)
async def compute_safe_route(
    body: SafeRouteIn,
    db: DbSession,
    user: OptionalUser,
) -> SafeRouteOut:
    """Compute distance, bearing, and route guidance to the nearest safe harbour/shelter."""
    return await routing_service.compute_safe_route(
        db,
        user_id=user.id if user is not None else None,
        lat=body.lat,
        lon=body.lon,
        prefer_type=body.prefer_type,
        lang=user.language if user is not None else "en",
    )


@router.get("/safe-locations", response_model=list[SafeLocationOut])
async def list_safe_locations(
    db: DbSession,
    lang: Literal["kn", "en", "hi"] = "en",
) -> list[SafeLocationOut]:
    """List active sheltered harbours, landing sites, and relief shelters."""
    return await routing_service.list_safe_locations(db, lang=lang)


@router.post("/trips", response_model=TripOut, status_code=201)
async def start_trip(
    body: TripStartIn,
    user: CurrentUser,
    db: DbSession,
) -> TripOut:
    """Start a sea trip / float-plan check-in timer."""
    return await trip_service.start_trip(db, user, body)


@router.get("/trips/active", response_model=TripOut | None)
async def get_active_trip(user: CurrentUser, db: DbSession) -> TripOut | None:
    """Return the authenticated user's active trip, if any."""
    return await trip_service.get_active_trip(db, user.id)


@router.post("/trips/{trip_id}/pings", response_model=TripLocationPingOut, status_code=201)
async def record_trip_ping(
    trip_id: UUID,
    body: TripLocationPingIn,
    user: CurrentUser,
    db: DbSession,
) -> TripLocationPingOut:
    """Record a GPS telemetry breadcrumb ping for an active trip."""
    return await trip_service.record_ping(db, user, trip_id, body)


@router.post("/trips/{trip_id}/extend", response_model=TripOut)
async def extend_trip(
    trip_id: UUID,
    body: TripExtendIn,
    user: CurrentUser,
    db: DbSession,
) -> TripOut:
    """Extend a trip's expected return time."""
    return await trip_service.extend_trip(db, user, trip_id, body.new_expected_return_at)


@router.post("/trips/{trip_id}/checkin", response_model=TripOut)
async def checkin_trip(
    trip_id: UUID,
    user: CurrentUser,
    db: DbSession,
) -> TripOut:
    """Mark a trip as safely returned."""
    return await trip_service.checkin_safe(db, user, trip_id)


@router.post("/trips/check-overdue", response_model=OverdueCheckOut)
async def check_overdue_trips(
    user: CurrentUser,
    db: DbSession,
    request: Request,
) -> OverdueCheckOut:
    """Evaluate overdue trips and run reminder/escalation state transitions."""
    del user
    return await trip_service.process_overdue_trips(
        db, messaging=_optional_messaging(request)
    )


@router.get("/geofence/check", response_model=GeofenceCheckOut)
async def check_geofence(
    db: DbSession,
    lat: float = Query(ge=-90.0, le=90.0),
    lon: float = Query(ge=-180.0, le=180.0),
) -> GeofenceCheckOut:
    """Check whether coordinates fall inside an active restricted marine zone."""
    return await geofence_service.check_point(db, lat, lon)


@router.get("/helplines", response_model=list[HelplineOut])
async def list_helplines(
    db: DbSession,
    lang: Literal["kn", "en", "hi"] = "en",
) -> list[HelplineOut]:
    """List verified official emergency helpline numbers."""
    return await helpline_service.list_active_helplines(db, lang=lang)


@router.post("/broadcast")
async def broadcast_coastal_alert(
    message: str = Query(min_length=1, max_length=1000),
    phone_numbers: list[str] = Query(default=[]),
) -> dict[str, object]:
    """Dispatch coastal advisory broadcast via TwilioMessagingService (WhatsApp + SMS fallback)."""
    from app.services.twilio_service import TwilioMessagingService

    twilio_svc = TwilioMessagingService()
    results = []
    for phone in phone_numbers:
        res = await twilio_svc.send_alert(phone, message, channel="both")
        results.append({"phone_suffix": phone[-4:], **res})
    return {"dispatched_count": len(results), "results": results}
