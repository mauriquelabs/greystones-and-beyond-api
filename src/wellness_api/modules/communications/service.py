from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.communications.models import Enquiry, NewsletterSubscription
from wellness_api.modules.communications.schemas import (
    ContactRecord,
    EnquiryCreate,
    EnquiryCreated,
    EnquiryRead,
    EnquiryUpdate,
    NewsletterRequest,
    Subscribed,
)
from wellness_api.modules.communications.tasks import (
    send_enquiry_notification,
    send_registration_confirmation,
)
from wellness_api.modules.identity import service as identity_service
from wellness_api.shared.db import on_after_commit
from wellness_api.shared.emails import normalize_email
from wellness_api.shared.errors import NotFoundError
from wellness_api.shared.pagination import (
    PageMeta,
    PaginatedResponse,
    decode_cursor,
    parse_cursor_datetime,
    parse_cursor_uuid,
    take_page,
)


async def subscribe(db: AsyncSession, payload: NewsletterRequest) -> Subscribed:
    email = normalize_email(str(payload.email))
    existing = await db.scalar(
        select(NewsletterSubscription).where(NewsletterSubscription.email == email)
    )
    if existing is None:
        db.add(NewsletterSubscription(email=email, source=payload.source))
    else:
        existing.unsubscribed_at = None
        existing.source = payload.source
    await db.flush()
    return Subscribed()


async def create_enquiry(db: AsyncSession, payload: EnquiryCreate) -> EnquiryCreated:
    enquiry = Enquiry(
        name=payload.name,
        email=normalize_email(str(payload.email)),
        phone=payload.phone,
        topic=payload.topic,
        body=payload.body,
        status="new",
    )
    db.add(enquiry)
    await db.flush()
    await db.refresh(enquiry)
    await enqueue_enquiry_notification(
        db,
        enquiry_id=enquiry.id,
        email=enquiry.email,
        topic=enquiry.topic,
        name=enquiry.name,
    )
    return EnquiryCreated(id=enquiry.id, created_at=enquiry.created_at)


async def list_enquiries(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[EnquiryRead]:
    stmt = select(Enquiry).order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
    if cursor:
        payload = decode_cursor(cursor)
        created_at = parse_cursor_datetime(payload.get("created_at"), "created_at")
        enquiry_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                Enquiry.created_at < created_at,
                and_(Enquiry.created_at == created_at, Enquiry.id < enquiry_id),
            )
        )
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"created_at": item.created_at, "id": item.id},
    )
    return PaginatedResponse(
        data=[EnquiryRead.model_validate(row) for row in visible],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def update_enquiry(db: AsyncSession, enquiry_id: UUID, payload: EnquiryUpdate) -> EnquiryRead:
    enquiry = await db.get(Enquiry, enquiry_id)
    if enquiry is None:
        raise NotFoundError("Enquiry not found")
    enquiry.status = payload.status
    await db.flush()
    await db.refresh(enquiry)
    return EnquiryRead.model_validate(enquiry)


async def export_contacts(db: AsyncSession) -> list[ContactRecord]:
    users = await identity_service.list_marketing_contacts(db)
    subscribers = list(
        await db.scalars(
            select(NewsletterSubscription).where(NewsletterSubscription.unsubscribed_at.is_(None))
        )
    )
    by_email: dict[str, ContactRecord] = {}
    for user in users:
        by_email[user.email] = ContactRecord(
            email=user.email,
            name=user.name,
            phone=user.phone,
            source="user",
            marketing_opt_in=True,
        )
    for subscriber in subscribers:
        current = by_email.get(subscriber.email)
        if current is None:
            by_email[subscriber.email] = ContactRecord(
                email=subscriber.email,
                name=None,
                phone=None,
                source="newsletter",
                marketing_opt_in=True,
            )
        else:
            by_email[subscriber.email] = current.model_copy(update={"source": "user+newsletter"})
    return [by_email[email] for email in sorted(by_email)]


async def enqueue_registration_email(
    db: AsyncSession,
    *,
    email: str,
    name: str,
    event_title: str,
    registration_id: UUID,
) -> None:
    async def _defer() -> None:
        await send_registration_confirmation.defer_async(
            email=email,
            name=name,
            event_title=event_title,
            registration_id=str(registration_id),
        )

    on_after_commit(db, _defer)


async def enqueue_enquiry_notification(
    db: AsyncSession,
    *,
    enquiry_id: UUID,
    email: str,
    topic: str,
    name: str,
) -> None:
    async def _defer() -> None:
        await send_enquiry_notification.defer_async(
            enquiry_id=str(enquiry_id),
            email=email,
            topic=topic,
            name=name,
        )

    on_after_commit(db, _defer)
