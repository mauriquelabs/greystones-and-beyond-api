from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.communications import service as communications_service
from wellness_api.modules.content import service as content_service
from wellness_api.modules.content.schemas import MediaRead
from wellness_api.modules.events.models import Event, Registration, TicketType, Venue
from wellness_api.modules.events.schemas import (
    EventCreate,
    EventRead,
    EventUpdate,
    RegistrationCreate,
    RegistrationRead,
    TicketTypeCreate,
    TicketTypeRead,
    TicketTypeUpdate,
    VenueCreate,
    VenueRead,
    VenueUpdate,
)
from wellness_api.shared.emails import normalize_email
from wellness_api.shared.errors import (
    CapacityExceededError,
    ConflictError,
    NotFoundError,
    ValidationDomainError,
)
from wellness_api.shared.idempotency import (
    get_idempotency,
    hash_payload,
    lock_idempotency_key,
    replay_or_conflict,
    store_idempotency,
)
from wellness_api.shared.pagination import (
    PageMeta,
    PaginatedResponse,
    decode_cursor,
    parse_cursor_datetime,
    parse_cursor_uuid,
    take_page,
)
from wellness_api.shared.slugs import resolve_slug

_ACTIVE = ("confirmed", "pending_payment")


def _float_or_none(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _decimal_or_none(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _venue_read(venue: Venue | None) -> VenueRead | None:
    if venue is None:
        return None
    return VenueRead(
        id=venue.id,
        name=venue.name,
        address=venue.address,
        locality=venue.locality,
        geo_lat=_float_or_none(venue.geo_lat),
        geo_lng=_float_or_none(venue.geo_lng),
        created_at=venue.created_at,
        updated_at=venue.updated_at,
    )


def _remaining(limit: int | None, used: int) -> int | None:
    if limit is None:
        return None
    return max(limit - used, 0)


def _membership_offer(kind: str, membership_offer: bool) -> bool:
    if kind == "members_offer":
        return True
    return membership_offer


def _ticket_read(ticket: TicketType, used: int) -> TicketTypeRead:
    data = TicketTypeRead.model_validate(ticket)
    return data.model_copy(update={"spots_remaining": _remaining(ticket.quantity_total, used)})


def _event_read(
    event: Event,
    *,
    event_used: int,
    ticket_used: dict[UUID, int],
) -> EventRead:
    cover = event.cover_media
    return EventRead(
        id=event.id,
        title=event.title,
        slug=event.slug,
        summary=event.summary,
        description=event.description,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        venue_id=event.venue_id,
        venue=_venue_read(event.venue),
        cover_media_id=event.cover_media_id,
        cover_image=MediaRead.model_validate(cover) if cover is not None else None,
        kind=event.kind,
        capacity=event.capacity,
        spots_remaining=_remaining(event.capacity, event_used),
        membership_offer=event.membership_offer,
        status=event.status,
        published_at=event.published_at,
        ticket_types=[
            _ticket_read(ticket, ticket_used.get(ticket.id, 0)) for ticket in event.ticket_types
        ],
        created_at=event.created_at,
        updated_at=event.updated_at,
    )


async def _event_usage(db: AsyncSession, event_ids: list[UUID]) -> dict[UUID, int]:
    if not event_ids:
        return {}
    rows = await db.execute(
        select(Registration.event_id, func.count())
        .where(Registration.event_id.in_(event_ids), Registration.status.in_(_ACTIVE))
        .group_by(Registration.event_id)
    )
    return {event_id: int(count) for event_id, count in rows.all()}


async def _ticket_usage(db: AsyncSession, ticket_ids: list[UUID]) -> dict[UUID, int]:
    if not ticket_ids:
        return {}
    rows = await db.execute(
        select(Registration.ticket_type_id, func.count())
        .where(
            Registration.ticket_type_id.in_(ticket_ids),
            Registration.status.in_(_ACTIVE),
        )
        .group_by(Registration.ticket_type_id)
    )
    return {ticket_id: int(count) for ticket_id, count in rows.all() if ticket_id is not None}


async def _reads(db: AsyncSession, events: list[Event]) -> list[EventRead]:
    event_ids = [event.id for event in events]
    ticket_ids = [ticket.id for event in events for ticket in event.ticket_types]
    event_used = await _event_usage(db, event_ids)
    ticket_used = await _ticket_usage(db, ticket_ids)
    return [
        _event_read(event, event_used=event_used.get(event.id, 0), ticket_used=ticket_used)
        for event in events
    ]


async def _require_venue(db: AsyncSession, venue_id: UUID) -> Venue:
    venue = await db.get(Venue, venue_id)
    if venue is None:
        raise NotFoundError("Venue not found")
    return venue


async def _require_event(db: AsyncSession, event_id: UUID) -> Event:
    event = await db.scalar(select(Event).where(Event.id == event_id))
    if event is None:
        raise NotFoundError("Event not found")
    return event


def _check_window(starts_at: datetime, ends_at: datetime | None) -> None:
    if ends_at is not None and ends_at < starts_at:
        raise ValidationDomainError(
            "ends_at must be on or after starts_at",
            details=[{"field": "ends_at", "issue": "before starts_at"}],
        )


async def create_venue(db: AsyncSession, payload: VenueCreate) -> VenueRead:
    data = payload.model_dump()
    data["geo_lat"] = _decimal_or_none(payload.geo_lat)
    data["geo_lng"] = _decimal_or_none(payload.geo_lng)
    venue = Venue(**data)
    db.add(venue)
    await db.flush()
    await db.refresh(venue)
    read = _venue_read(venue)
    assert read is not None
    return read


async def list_venues(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[VenueRead]:
    stmt = select(Venue).order_by(Venue.name.asc(), Venue.id.asc())
    if cursor:
        payload = decode_cursor(cursor)
        name = payload.get("name")
        venue_id = parse_cursor_uuid(payload.get("id"))
        if not isinstance(name, str):
            raise ValidationDomainError(
                "Invalid cursor", details=[{"field": "cursor", "issue": "malformed"}]
            )
        stmt = stmt.where(or_(Venue.name > name, and_(Venue.name == name, Venue.id > venue_id)))
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"name": item.name, "id": item.id},
    )
    data = [read for row in visible if (read := _venue_read(row)) is not None]
    return PaginatedResponse(data=data, meta=PageMeta(next_cursor=next_cursor, has_more=has_more))


async def get_venue(db: AsyncSession, venue_id: UUID) -> VenueRead:
    read = _venue_read(await _require_venue(db, venue_id))
    assert read is not None
    return read


async def update_venue(db: AsyncSession, venue_id: UUID, payload: VenueUpdate) -> VenueRead:
    venue = await _require_venue(db, venue_id)
    changes = payload.model_dump(exclude_unset=True)
    if "geo_lat" in changes:
        changes["geo_lat"] = _decimal_or_none(changes["geo_lat"])
    if "geo_lng" in changes:
        changes["geo_lng"] = _decimal_or_none(changes["geo_lng"])
    for key, value in changes.items():
        setattr(venue, key, value)
    await db.flush()
    await db.refresh(venue)
    read = _venue_read(venue)
    assert read is not None
    return read


async def delete_venue(db: AsyncSession, venue_id: UUID) -> None:
    venue = await _require_venue(db, venue_id)
    await db.delete(venue)
    await db.flush()


async def create_event(db: AsyncSession, payload: EventCreate) -> EventRead:
    _check_window(payload.starts_at, payload.ends_at)
    if payload.venue_id is not None:
        await _require_venue(db, payload.venue_id)
    if payload.cover_media_id is not None:
        await content_service.require_media(db, payload.cover_media_id)
    data = payload.model_dump()
    data["slug"] = await resolve_slug(
        db,
        Event.slug,
        Event.id,
        requested=payload.slug,
        source=payload.title,
    )
    data["membership_offer"] = _membership_offer(payload.kind, payload.membership_offer)
    event = Event(**data, status="draft")
    db.add(event)
    await db.flush()
    return (await _reads(db, [await _require_event(db, event.id)]))[0]


async def list_events_admin(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[EventRead]:
    stmt = select(Event).order_by(Event.starts_at.asc(), Event.id.asc())
    if cursor:
        payload = decode_cursor(cursor)
        starts_at = parse_cursor_datetime(payload.get("starts_at"), "starts_at")
        event_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                Event.starts_at > starts_at,
                and_(Event.starts_at == starts_at, Event.id > event_id),
            )
        )
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"starts_at": item.starts_at, "id": item.id},
    )
    return PaginatedResponse(
        data=await _reads(db, visible),
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def list_events_public(
    db: AsyncSession,
    *,
    starts_from: datetime | None,
    starts_to: datetime | None,
    membership_offer: bool | None,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[EventRead]:
    stmt = select(Event).where(Event.status == "published")
    if starts_from is not None:
        stmt = stmt.where(Event.starts_at >= starts_from)
    if starts_to is not None:
        stmt = stmt.where(Event.starts_at <= starts_to)
    if membership_offer is not None:
        stmt = stmt.where(Event.membership_offer.is_(membership_offer))
    if cursor:
        payload = decode_cursor(cursor)
        starts_at = parse_cursor_datetime(payload.get("starts_at"), "starts_at")
        event_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                Event.starts_at > starts_at,
                and_(Event.starts_at == starts_at, Event.id > event_id),
            )
        )
    stmt = stmt.order_by(Event.starts_at.asc(), Event.id.asc())
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"starts_at": item.starts_at, "id": item.id},
    )
    return PaginatedResponse(
        data=await _reads(db, visible),
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def get_event(db: AsyncSession, event_id: UUID) -> EventRead:
    return (await _reads(db, [await _require_event(db, event_id)]))[0]


async def get_published_event_by_slug(db: AsyncSession, slug: str) -> EventRead:
    event = await db.scalar(select(Event).where(Event.slug == slug, Event.status == "published"))
    if event is None:
        raise NotFoundError("Event not found")
    return (await _reads(db, [event]))[0]


async def update_event(db: AsyncSession, event_id: UUID, payload: EventUpdate) -> EventRead:
    event = await _require_event(db, event_id)
    changes = payload.model_dump(exclude_unset=True)
    if "venue_id" in changes and changes["venue_id"] is not None:
        await _require_venue(db, changes["venue_id"])
    if "cover_media_id" in changes and changes["cover_media_id"] is not None:
        await content_service.require_media(db, changes["cover_media_id"])
    if "slug" in changes:
        changes["slug"] = await resolve_slug(
            db,
            Event.slug,
            Event.id,
            requested=changes["slug"],
            source=str(changes.get("title", event.title)),
            ignore_id=event.id,
        )
    for key, value in changes.items():
        setattr(event, key, value)
    event.membership_offer = _membership_offer(event.kind, event.membership_offer)
    _check_window(event.starts_at, event.ends_at)
    await db.flush()
    return (await _reads(db, [await _require_event(db, event.id)]))[0]


async def delete_event(db: AsyncSession, event_id: UUID) -> None:
    event = await _require_event(db, event_id)
    await db.delete(event)
    await db.flush()


async def publish_event(db: AsyncSession, event_id: UUID) -> EventRead:
    event = await _require_event(db, event_id)
    event.status = "published"
    if event.published_at is None:
        event.published_at = datetime.now(UTC)
    await db.flush()
    return (await _reads(db, [event]))[0]


async def unpublish_event(db: AsyncSession, event_id: UUID) -> EventRead:
    event = await _require_event(db, event_id)
    event.status = "draft"
    await db.flush()
    return (await _reads(db, [event]))[0]


async def create_ticket(db: AsyncSession, payload: TicketTypeCreate) -> TicketTypeRead:
    await _require_event(db, payload.event_id)
    ticket = TicketType(**payload.model_dump())
    db.add(ticket)
    await db.flush()
    await db.refresh(ticket)
    used = await _ticket_usage(db, [ticket.id])
    return _ticket_read(ticket, used.get(ticket.id, 0))


async def list_tickets(
    db: AsyncSession,
    *,
    event_id: UUID | None,
) -> list[TicketTypeRead]:
    stmt = select(TicketType).order_by(TicketType.created_at.asc(), TicketType.id.asc())
    if event_id is not None:
        stmt = stmt.where(TicketType.event_id == event_id)
    tickets = list(await db.scalars(stmt))
    used = await _ticket_usage(db, [ticket.id for ticket in tickets])
    return [_ticket_read(ticket, used.get(ticket.id, 0)) for ticket in tickets]


async def get_ticket(db: AsyncSession, ticket_id: UUID) -> TicketTypeRead:
    ticket = await db.get(TicketType, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket type not found")
    used = await _ticket_usage(db, [ticket.id])
    return _ticket_read(ticket, used.get(ticket.id, 0))


async def update_ticket(
    db: AsyncSession,
    ticket_id: UUID,
    payload: TicketTypeUpdate,
) -> TicketTypeRead:
    ticket = await db.get(TicketType, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket type not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(ticket, key, value)
    await db.flush()
    await db.refresh(ticket)
    used = await _ticket_usage(db, [ticket.id])
    return _ticket_read(ticket, used.get(ticket.id, 0))


async def delete_ticket(db: AsyncSession, ticket_id: UUID) -> None:
    ticket = await db.get(TicketType, ticket_id)
    if ticket is None:
        raise NotFoundError("Ticket type not found")
    await db.delete(ticket)
    await db.flush()


async def list_registrations(db: AsyncSession, event_id: UUID) -> list[RegistrationRead]:
    await _require_event(db, event_id)
    rows = await db.scalars(
        select(Registration)
        .where(Registration.event_id == event_id)
        .order_by(Registration.created_at.asc(), Registration.id.asc())
    )
    return [RegistrationRead.model_validate(row) for row in rows]


def _validate_ticket_rules(event: Event, payload: RegistrationCreate) -> None:
    if event.kind == "paid_ticket" and payload.ticket_type_id is None:
        raise ValidationDomainError(
            "Paid events require a ticket type",
            details=[{"field": "ticket_type_id", "issue": "required"}],
        )
    if event.kind == "free_rsvp" and payload.ticket_type_id is not None:
        raise ValidationDomainError(
            "Free RSVP events do not take a ticket type",
            details=[{"field": "ticket_type_id", "issue": "not allowed"}],
        )


async def register(
    db: AsyncSession,
    event_id: UUID,
    payload: RegistrationCreate,
    idempotency_key: UUID,
) -> tuple[int, dict[str, Any]]:
    """Register for a published event.

    Locks the Idempotency-Key globally, then the event row, and checks event
    capacity and ticket capacity separately.

    Phase 1 notes:
    - ``members_offer`` events do not verify an active membership.
    - ``paid_ticket`` registrations stay ``pending_payment`` and hold capacity
      until a later payments slice cancels or confirms them.
    """
    route = f"/v1/events/{event_id}/registrations"
    body = payload.model_dump(mode="json")
    digest = hash_payload(body)

    await lock_idempotency_key(db, idempotency_key)
    existing = await get_idempotency(db, idempotency_key)
    if existing is not None:
        return replay_or_conflict(existing, route=route, request_hash=digest)

    event = await db.scalar(select(Event).where(Event.id == event_id).with_for_update())
    if event is None or event.status != "published":
        raise NotFoundError("Event not found")

    _validate_ticket_rules(event, payload)

    ticket: TicketType | None = None
    if payload.ticket_type_id is not None:
        ticket = await db.scalar(
            select(TicketType).where(TicketType.id == payload.ticket_type_id).with_for_update()
        )
        if ticket is None:
            raise NotFoundError("Ticket type not found")
        if ticket.event_id != event.id:
            raise ValidationDomainError(
                "Ticket type does not belong to this event",
                details=[{"field": "ticket_type_id", "issue": "event mismatch"}],
            )

    if event.capacity is not None:
        event_count = int(
            await db.scalar(
                select(func.count())
                .select_from(Registration)
                .where(Registration.event_id == event.id, Registration.status.in_(_ACTIVE))
            )
            or 0
        )
        if event_count >= event.capacity:
            raise CapacityExceededError("Event capacity has been reached")

    if ticket is not None and ticket.quantity_total is not None:
        ticket_count = int(
            await db.scalar(
                select(func.count())
                .select_from(Registration)
                .where(
                    Registration.ticket_type_id == ticket.id,
                    Registration.status.in_(_ACTIVE),
                )
            )
            or 0
        )
        if ticket_count >= ticket.quantity_total:
            raise CapacityExceededError("Ticket type capacity has been reached")

    # paid_ticket waits for the payments slice. free_rsvp and members_offer
    # are confirmed now; members_offer does not check membership yet.
    status = "pending_payment" if event.kind == "paid_ticket" else "confirmed"
    registration = Registration(
        event_id=event.id,
        ticket_type_id=ticket.id if ticket is not None else None,
        email=normalize_email(str(payload.email)),
        name=payload.name,
        status=status,
        source=payload.source,
    )
    db.add(registration)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("An active registration already exists for this email") from exc
    await db.refresh(registration)

    response: dict[str, Any] = {
        "data": RegistrationRead.model_validate(registration).model_dump(mode="json")
    }
    await store_idempotency(
        db,
        key=idempotency_key,
        route=route,
        request_hash=digest,
        status=201,
        body=response,
    )
    await communications_service.enqueue_registration_email(
        db,
        email=registration.email,
        name=registration.name,
        event_title=event.title,
        registration_id=registration.id,
    )
    return 201, response
