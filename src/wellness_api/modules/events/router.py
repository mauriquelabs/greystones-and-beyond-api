from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.events import service
from wellness_api.modules.events.schemas import EventRead, RegistrationCreate
from wellness_api.shared.db import get_db
from wellness_api.shared.idempotency import require_idempotency_key
from wellness_api.shared.pagination import DataResponse, PaginatedResponse

router = APIRouter(tags=["events"])


@router.get("/events", response_model=PaginatedResponse[EventRead])
async def list_events(
    db: Annotated[AsyncSession, Depends(get_db)],
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: Annotated[datetime | None, Query(alias="to")] = None,
    membership_offer: bool | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[EventRead]:
    return await service.list_events_public(
        db,
        starts_from=from_,
        starts_to=to,
        membership_offer=membership_offer,
        cursor=cursor,
        limit=limit,
    )


@router.get("/events/{slug}", response_model=DataResponse[EventRead])
async def get_event(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[EventRead]:
    return DataResponse(data=await service.get_published_event_by_slug(db, slug))


@router.post(
    "/events/{event_id}/registrations",
    status_code=201,
    summary="Register for an event",
    description=(
        "Requires an Idempotency-Key UUID header. "
        "members_offer events do not check membership in Phase 1. "
        "paid_ticket registrations are stored as pending_payment and hold capacity "
        "until a later payments slice confirms or cancels them."
    ),
)
async def register(
    event_id: UUID,
    payload: RegistrationCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    idempotency_key: Annotated[UUID, Depends(require_idempotency_key)],
) -> JSONResponse:
    status, body = await service.register(db, event_id, payload, idempotency_key)
    return JSONResponse(status_code=status, content=body)
