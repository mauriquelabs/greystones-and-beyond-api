from __future__ import annotations

import csv
import io
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.admin import schemas
from wellness_api.modules.communications import service as communications_service
from wellness_api.modules.content import service as content_service
from wellness_api.modules.directory import service as directory_service
from wellness_api.modules.events import service as events_service
from wellness_api.modules.identity import schemas as identity_schemas
from wellness_api.modules.identity import service as identity_service
from wellness_api.modules.identity.models import User
from wellness_api.modules.identity.router import require_admin, require_operator
from wellness_api.modules.memberships import service as memberships_service
from wellness_api.shared.db import get_db
from wellness_api.shared.pagination import DataResponse, PaginatedResponse

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_operator)])


@router.get("/venues", response_model=PaginatedResponse[schemas.VenueRead])
async def list_venues(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.VenueRead]:
    return await events_service.list_venues(db, cursor=cursor, limit=limit)


@router.post("/venues", status_code=201, response_model=DataResponse[schemas.VenueRead])
async def create_venue(
    payload: schemas.VenueCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.VenueRead]:
    return DataResponse(data=await events_service.create_venue(db, payload))


@router.get("/venues/{venue_id}", response_model=DataResponse[schemas.VenueRead])
async def get_venue(
    venue_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.VenueRead]:
    return DataResponse(data=await events_service.get_venue(db, venue_id))


@router.patch("/venues/{venue_id}", response_model=DataResponse[schemas.VenueRead])
async def update_venue(
    venue_id: UUID,
    payload: schemas.VenueUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.VenueRead]:
    return DataResponse(data=await events_service.update_venue(db, venue_id, payload))


@router.delete("/venues/{venue_id}", status_code=204)
async def delete_venue(
    venue_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await events_service.delete_venue(db, venue_id)
    return Response(status_code=204)


@router.get("/events", response_model=PaginatedResponse[schemas.EventRead])
async def list_events(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.EventRead]:
    return await events_service.list_events_admin(db, cursor=cursor, limit=limit)


@router.post("/events", status_code=201, response_model=DataResponse[schemas.EventRead])
async def create_event(
    payload: schemas.EventCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EventRead]:
    return DataResponse(data=await events_service.create_event(db, payload))


@router.get("/events/{event_id}", response_model=DataResponse[schemas.EventRead])
async def get_event(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EventRead]:
    return DataResponse(data=await events_service.get_event(db, event_id))


@router.patch("/events/{event_id}", response_model=DataResponse[schemas.EventRead])
async def update_event(
    event_id: UUID,
    payload: schemas.EventUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EventRead]:
    return DataResponse(data=await events_service.update_event(db, event_id, payload))


@router.delete("/events/{event_id}", status_code=204)
async def delete_event(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await events_service.delete_event(db, event_id)
    return Response(status_code=204)


@router.post("/events/{event_id}/publish", response_model=DataResponse[schemas.EventRead])
async def publish_event(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EventRead]:
    return DataResponse(data=await events_service.publish_event(db, event_id))


@router.post("/events/{event_id}/unpublish", response_model=DataResponse[schemas.EventRead])
async def unpublish_event(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EventRead]:
    return DataResponse(data=await events_service.unpublish_event(db, event_id))


@router.get(
    "/events/{event_id}/registrations",
    response_model=DataResponse[list[schemas.RegistrationRead]],
)
async def list_registrations(
    event_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[list[schemas.RegistrationRead]]:
    return DataResponse(data=await events_service.list_registrations(db, event_id))


@router.get("/ticket-types", response_model=DataResponse[list[schemas.TicketTypeRead]])
async def list_tickets(
    db: Annotated[AsyncSession, Depends(get_db)],
    event_id: UUID | None = None,
) -> DataResponse[list[schemas.TicketTypeRead]]:
    return DataResponse(data=await events_service.list_tickets(db, event_id=event_id))


@router.post("/ticket-types", status_code=201, response_model=DataResponse[schemas.TicketTypeRead])
async def create_ticket(
    payload: schemas.TicketTypeCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.TicketTypeRead]:
    return DataResponse(data=await events_service.create_ticket(db, payload))


@router.get("/ticket-types/{ticket_id}", response_model=DataResponse[schemas.TicketTypeRead])
async def get_ticket(
    ticket_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.TicketTypeRead]:
    return DataResponse(data=await events_service.get_ticket(db, ticket_id))


@router.patch("/ticket-types/{ticket_id}", response_model=DataResponse[schemas.TicketTypeRead])
async def update_ticket(
    ticket_id: UUID,
    payload: schemas.TicketTypeUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.TicketTypeRead]:
    return DataResponse(data=await events_service.update_ticket(db, ticket_id, payload))


@router.delete("/ticket-types/{ticket_id}", status_code=204)
async def delete_ticket(
    ticket_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await events_service.delete_ticket(db, ticket_id)
    return Response(status_code=204)


@router.get("/categories", response_model=DataResponse[list[schemas.CategoryRead]])
async def list_categories(
    db: Annotated[AsyncSession, Depends(get_db)],
    kind: Literal["practice", "business", "both"] | None = None,
) -> DataResponse[list[schemas.CategoryRead]]:
    return DataResponse(data=await directory_service.list_categories(db, kind=kind))


@router.post("/categories", status_code=201, response_model=DataResponse[schemas.CategoryRead])
async def create_category(
    payload: schemas.CategoryCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.CategoryRead]:
    return DataResponse(data=await directory_service.create_category(db, payload))


@router.get("/categories/{category_id}", response_model=DataResponse[schemas.CategoryRead])
async def get_category(
    category_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.CategoryRead]:
    return DataResponse(data=await directory_service.get_category(db, category_id))


@router.patch("/categories/{category_id}", response_model=DataResponse[schemas.CategoryRead])
async def update_category(
    category_id: UUID,
    payload: schemas.CategoryUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.CategoryRead]:
    return DataResponse(data=await directory_service.update_category(db, category_id, payload))


@router.delete("/categories/{category_id}", status_code=204)
async def delete_category(
    category_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await directory_service.delete_category(db, category_id)
    return Response(status_code=204)


@router.get("/listings", response_model=PaginatedResponse[schemas.ListingRead])
async def list_listings(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.ListingRead]:
    return await directory_service.list_listings_admin(db, cursor=cursor, limit=limit)


@router.post("/listings", status_code=201, response_model=DataResponse[schemas.ListingRead])
async def create_listing(
    payload: schemas.ListingCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ListingRead]:
    return DataResponse(data=await directory_service.create_listing(db, payload))


@router.get("/listings/{listing_id}", response_model=DataResponse[schemas.ListingRead])
async def get_listing(
    listing_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ListingRead]:
    return DataResponse(data=await directory_service.get_listing(db, listing_id))


@router.patch("/listings/{listing_id}", response_model=DataResponse[schemas.ListingRead])
async def update_listing(
    listing_id: UUID,
    payload: schemas.ListingUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ListingRead]:
    return DataResponse(data=await directory_service.update_listing(db, listing_id, payload))


@router.delete("/listings/{listing_id}", status_code=204)
async def delete_listing(
    listing_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await directory_service.delete_listing(db, listing_id)
    return Response(status_code=204)


@router.post("/listings/{listing_id}/publish", response_model=DataResponse[schemas.ListingRead])
async def publish_listing(
    listing_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ListingRead]:
    return DataResponse(data=await directory_service.publish_listing(db, listing_id))


@router.post("/listings/{listing_id}/unpublish", response_model=DataResponse[schemas.ListingRead])
async def unpublish_listing(
    listing_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ListingRead]:
    return DataResponse(data=await directory_service.unpublish_listing(db, listing_id))


@router.get("/media-assets", response_model=PaginatedResponse[schemas.MediaRead])
async def list_media(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.MediaRead]:
    return await content_service.list_media(db, cursor=cursor, limit=limit)


@router.post("/media-assets", status_code=201, response_model=DataResponse[schemas.MediaRead])
async def create_media(
    payload: schemas.MediaCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.MediaRead]:
    return DataResponse(data=await content_service.create_media(db, payload))


@router.get("/media-assets/{media_id}", response_model=DataResponse[schemas.MediaRead])
async def get_media(
    media_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.MediaRead]:
    return DataResponse(data=await content_service.get_media(db, media_id))


@router.patch("/media-assets/{media_id}", response_model=DataResponse[schemas.MediaRead])
async def update_media(
    media_id: UUID,
    payload: schemas.MediaUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.MediaRead]:
    return DataResponse(data=await content_service.update_media(db, media_id, payload))


@router.delete("/media-assets/{media_id}", status_code=204)
async def delete_media(
    media_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await content_service.delete_media(db, media_id)
    return Response(status_code=204)


@router.get("/articles", response_model=PaginatedResponse[schemas.ArticleRead])
async def list_articles(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.ArticleRead]:
    return await content_service.list_articles_admin(db, cursor=cursor, limit=limit)


@router.post("/articles", status_code=201, response_model=DataResponse[schemas.ArticleRead])
async def create_article(
    payload: schemas.ArticleCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ArticleRead]:
    return DataResponse(data=await content_service.create_article(db, payload))


@router.get("/articles/{article_id}", response_model=DataResponse[schemas.ArticleRead])
async def get_article(
    article_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ArticleRead]:
    return DataResponse(data=await content_service.get_article(db, article_id))


@router.patch("/articles/{article_id}", response_model=DataResponse[schemas.ArticleRead])
async def update_article(
    article_id: UUID,
    payload: schemas.ArticleUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ArticleRead]:
    return DataResponse(data=await content_service.update_article(db, article_id, payload))


@router.delete("/articles/{article_id}", status_code=204)
async def delete_article(
    article_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await content_service.delete_article(db, article_id)
    return Response(status_code=204)


@router.post("/articles/{article_id}/publish", response_model=DataResponse[schemas.ArticleRead])
async def publish_article(
    article_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ArticleRead]:
    return DataResponse(data=await content_service.publish_article(db, article_id))


@router.post("/articles/{article_id}/unpublish", response_model=DataResponse[schemas.ArticleRead])
async def unpublish_article(
    article_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.ArticleRead]:
    return DataResponse(data=await content_service.unpublish_article(db, article_id))


@router.get("/partners", response_model=DataResponse[list[schemas.PartnerRead]])
async def list_partners(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[list[schemas.PartnerRead]]:
    return DataResponse(data=await content_service.list_partners_admin(db))


@router.post("/partners", status_code=201, response_model=DataResponse[schemas.PartnerRead])
async def create_partner(
    payload: schemas.PartnerCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PartnerRead]:
    return DataResponse(data=await content_service.create_partner(db, payload))


@router.get("/partners/{partner_id}", response_model=DataResponse[schemas.PartnerRead])
async def get_partner(
    partner_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PartnerRead]:
    return DataResponse(data=await content_service.get_partner(db, partner_id))


@router.patch("/partners/{partner_id}", response_model=DataResponse[schemas.PartnerRead])
async def update_partner(
    partner_id: UUID,
    payload: schemas.PartnerUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PartnerRead]:
    return DataResponse(data=await content_service.update_partner(db, partner_id, payload))


@router.delete("/partners/{partner_id}", status_code=204)
async def delete_partner(
    partner_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await content_service.delete_partner(db, partner_id)
    return Response(status_code=204)


@router.post("/partners/{partner_id}/publish", response_model=DataResponse[schemas.PartnerRead])
async def publish_partner(
    partner_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PartnerRead]:
    return DataResponse(data=await content_service.publish_partner(db, partner_id))


@router.post("/partners/{partner_id}/unpublish", response_model=DataResponse[schemas.PartnerRead])
async def unpublish_partner(
    partner_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PartnerRead]:
    return DataResponse(data=await content_service.unpublish_partner(db, partner_id))


@router.get("/plans", response_model=DataResponse[list[schemas.PlanRead]])
async def list_plans(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[list[schemas.PlanRead]]:
    return DataResponse(data=await memberships_service.list_plans(db, published_only=False))


@router.post("/plans", status_code=201, response_model=DataResponse[schemas.PlanRead])
async def create_plan(
    payload: schemas.PlanCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PlanRead]:
    return DataResponse(data=await memberships_service.create_plan(db, payload))


@router.get("/plans/{plan_id}", response_model=DataResponse[schemas.PlanRead])
async def get_plan(
    plan_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PlanRead]:
    return DataResponse(data=await memberships_service.get_plan(db, plan_id))


@router.patch("/plans/{plan_id}", response_model=DataResponse[schemas.PlanRead])
async def update_plan(
    plan_id: UUID,
    payload: schemas.PlanUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PlanRead]:
    return DataResponse(data=await memberships_service.update_plan(db, plan_id, payload))


@router.delete("/plans/{plan_id}", status_code=204)
async def delete_plan(
    plan_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    await memberships_service.delete_plan(db, plan_id)
    return Response(status_code=204)


@router.post("/plans/{plan_id}/publish", response_model=DataResponse[schemas.PlanRead])
async def publish_plan(
    plan_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PlanRead]:
    return DataResponse(data=await memberships_service.publish_plan(db, plan_id))


@router.post("/plans/{plan_id}/unpublish", response_model=DataResponse[schemas.PlanRead])
async def unpublish_plan(
    plan_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.PlanRead]:
    return DataResponse(data=await memberships_service.unpublish_plan(db, plan_id))


@router.get("/enquiries", response_model=PaginatedResponse[schemas.EnquiryRead])
async def list_enquiries(
    db: Annotated[AsyncSession, Depends(get_db)],
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[schemas.EnquiryRead]:
    return await communications_service.list_enquiries(db, cursor=cursor, limit=limit)


@router.patch("/enquiries/{enquiry_id}", response_model=DataResponse[schemas.EnquiryRead])
async def update_enquiry(
    enquiry_id: UUID,
    payload: schemas.EnquiryUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[schemas.EnquiryRead]:
    return DataResponse(data=await communications_service.update_enquiry(db, enquiry_id, payload))


@router.get("/exports/contacts")
async def export_contacts(
    db: Annotated[AsyncSession, Depends(get_db)],
    format: Literal["json", "csv"] = "json",
) -> Response:
    contacts = await communications_service.export_contacts(db)
    if format == "csv":
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=["email", "name", "phone", "source", "marketing_opt_in"],
        )
        writer.writeheader()
        for contact in contacts:
            writer.writerow(contact.model_dump())
        return Response(content=buffer.getvalue(), media_type="text/csv")
    payload = DataResponse(data=contacts)
    return Response(
        content=payload.model_dump_json(),
        media_type="application/json",
    )


@router.post(
    "/create-account",
    status_code=201,
    response_model=DataResponse[identity_schemas.UserRead],
)
async def create_account(
    payload: identity_schemas.CreateAccountRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_admin)],
) -> DataResponse[identity_schemas.UserRead]:
    user = await identity_service.create_account(
        db,
        email=payload.email,
        password=payload.password,
        name=payload.name,
        role=payload.role,
    )
    return DataResponse(data=identity_service.to_user_read(user))
