"""FastAPI router for user alert subscriptions, alert events, and delivery logs."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.alerts.schemas import (
    AlertEventCreateIn,
    AlertEventOut,
    AlertEventStatusUpdateIn,
    AlertLogOut,
    SubscriptionCreate,
    SubscriptionOut,
    SubscriptionUpdate,
)
from app.alerts.service import AlertService
from app.core.dependencies import DbSession, get_current_user
from app.users.models import User

router = APIRouter(prefix="/api/v1", tags=["alerts"])
service = AlertService()
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get("/subscriptions", response_model=list[SubscriptionOut])
async def list_subscriptions(user: CurrentUser, db: DbSession) -> list[SubscriptionOut]:
    """List active alert subscriptions for the authenticated user."""
    return await service.list_subscriptions(db, user.id)


@router.post(
    "/subscriptions",
    response_model=SubscriptionOut,
    status_code=status.HTTP_201_CREATED,
)
async def upsert_subscription(
    body: SubscriptionCreate, user: CurrentUser, db: DbSession
) -> SubscriptionOut:
    """Create or update an active alert subscription for (user, site, channel)."""
    return await service.upsert_subscription(db, user.id, body)


@router.patch("/subscriptions/{subscription_id}", response_model=SubscriptionOut)
async def update_subscription(
    subscription_id: UUID,
    body: SubscriptionUpdate,
    user: CurrentUser,
    db: DbSession,
) -> SubscriptionOut:
    """Update an owned subscription's send time, site, or active status."""
    return await service.update_subscription(db, user.id, subscription_id, body)


@router.delete(
    "/subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_subscription(
    subscription_id: UUID, user: CurrentUser, db: DbSession
) -> None:
    """Soft-deactivate an owned subscription."""
    await service.delete_subscription(db, user.id, subscription_id)


@router.get("/alerts/history", response_model=list[AlertLogOut])
async def get_alert_history(
    user: CurrentUser, db: DbSession, limit: int = 50
) -> list[AlertLogOut]:
    """Return recent alert delivery logs for the authenticated user."""
    return await service.list_user_alert_history(db, user.id, limit=limit)


@router.post(
    "/alerts/events",
    response_model=AlertEventOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_alert_event(
    body: AlertEventCreateIn, user: CurrentUser, db: DbSession
) -> AlertEventOut:
    """Create a new alert lifecycle event."""
    return await service.create_alert_event(db, user.id, body)


@router.patch("/alerts/events/{event_id}", response_model=AlertEventOut)
async def update_alert_event_status(
    event_id: UUID,
    body: AlertEventStatusUpdateIn,
    user: CurrentUser,
    db: DbSession,
) -> AlertEventOut:
    """Transition an owned alert event through its lifecycle status."""
    return await service.transition_alert_event(db, user.id, event_id, body.status)
