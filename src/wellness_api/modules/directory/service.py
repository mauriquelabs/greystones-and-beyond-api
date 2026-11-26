from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, delete, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from wellness_api.modules.content import service as content_service
from wellness_api.modules.content.schemas import MediaRead
from wellness_api.modules.directory.models import Category, Listing, ListingMedia
from wellness_api.modules.directory.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ListingCreate,
    ListingRead,
    ListingUpdate,
)
from wellness_api.modules.identity import service as identity_service
from wellness_api.shared.emails import normalize_email
from wellness_api.shared.errors import NotFoundError, ValidationDomainError
from wellness_api.shared.pagination import (
    PageMeta,
    PaginatedResponse,
    decode_cursor,
    parse_cursor_uuid,
    take_page,
)
from wellness_api.shared.slugs import resolve_slug


def _listing_read(listing: Listing) -> ListingRead:
    cover = listing.cover_media
    return ListingRead(
        id=listing.id,
        kind=listing.kind,
        user_id=listing.user_id,
        name=listing.name,
        slug=listing.slug,
        summary=listing.summary,
        description=listing.description,
        phone=listing.phone,
        email=listing.email,
        website=listing.website,
        locality=listing.locality,
        featured=listing.featured,
        cover_media_id=listing.cover_media_id,
        cover_image=MediaRead.model_validate(cover) if cover is not None else None,
        categories=[CategoryRead.model_validate(category) for category in listing.categories],
        media=[MediaRead.model_validate(link.media) for link in listing.media_links],
        status=listing.status,
        published_at=listing.published_at,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
    )


async def _require_category(db: AsyncSession, category_id: UUID) -> Category:
    category = await db.get(Category, category_id)
    if category is None:
        raise NotFoundError("Category not found")
    return category


async def _require_listing(db: AsyncSession, listing_id: UUID) -> Listing:
    listing = await db.scalar(select(Listing).where(Listing.id == listing_id))
    if listing is None:
        raise NotFoundError("Listing not found")
    return listing


async def _categories_for(db: AsyncSession, category_ids: list[UUID]) -> list[Category]:
    if not category_ids:
        return []
    rows = list(await db.scalars(select(Category).where(Category.id.in_(category_ids))))
    found = {row.id for row in rows}
    missing = [str(category_id) for category_id in category_ids if category_id not in found]
    if missing:
        raise NotFoundError("Category not found")
    by_id = {row.id: row for row in rows}
    return [by_id[category_id] for category_id in category_ids]


async def _replace_media(db: AsyncSession, listing: Listing, media_ids: list[UUID]) -> None:
    for media_id in media_ids:
        await content_service.require_media(db, media_id)
    await db.execute(delete(ListingMedia).where(ListingMedia.listing_id == listing.id))
    links = [
        ListingMedia(listing_id=listing.id, media_id=media_id, sort_order=index)
        for index, media_id in enumerate(media_ids)
    ]
    db.add_all(links)
    await db.flush()
    loaded = list(
        await db.scalars(
            select(ListingMedia)
            .where(ListingMedia.listing_id == listing.id)
            .options(selectinload(ListingMedia.media))
            .order_by(ListingMedia.sort_order.asc())
        )
    )
    set_committed_value(listing, "media_links", loaded)


async def create_category(db: AsyncSession, payload: CategoryCreate) -> CategoryRead:
    data = payload.model_dump()
    data["slug"] = await resolve_slug(
        db,
        Category.slug,
        Category.id,
        requested=payload.slug,
        source=payload.name,
    )
    category = Category(**data)
    db.add(category)
    await db.flush()
    await db.refresh(category)
    return CategoryRead.model_validate(category)


async def list_categories(
    db: AsyncSession,
    *,
    kind: str | None,
) -> list[CategoryRead]:
    stmt = select(Category).order_by(Category.name.asc(), Category.id.asc())
    if kind is not None:
        stmt = stmt.where(Category.kind == kind)
    rows = await db.scalars(stmt)
    return [CategoryRead.model_validate(row) for row in rows]


async def get_category(db: AsyncSession, category_id: UUID) -> CategoryRead:
    return CategoryRead.model_validate(await _require_category(db, category_id))


async def update_category(
    db: AsyncSession,
    category_id: UUID,
    payload: CategoryUpdate,
) -> CategoryRead:
    category = await _require_category(db, category_id)
    changes = payload.model_dump(exclude_unset=True)
    if "slug" in changes:
        changes["slug"] = await resolve_slug(
            db,
            Category.slug,
            Category.id,
            requested=changes["slug"],
            source=str(changes.get("name", category.name)),
            ignore_id=category.id,
        )
    for key, value in changes.items():
        setattr(category, key, value)
    await db.flush()
    await db.refresh(category)
    return CategoryRead.model_validate(category)


async def delete_category(db: AsyncSession, category_id: UUID) -> None:
    category = await _require_category(db, category_id)
    await db.delete(category)
    await db.flush()


async def create_listing(db: AsyncSession, payload: ListingCreate) -> ListingRead:
    if payload.user_id is not None:
        await identity_service.get_user(db, payload.user_id)
    if payload.cover_media_id is not None:
        await content_service.require_media(db, payload.cover_media_id)
    categories = await _categories_for(db, payload.category_ids)
    data = payload.model_dump(exclude={"category_ids", "media_ids"})
    data["slug"] = await resolve_slug(
        db,
        Listing.slug,
        Listing.id,
        requested=payload.slug,
        source=payload.name,
    )
    if data.get("email"):
        data["email"] = normalize_email(str(data["email"]))
    listing = Listing(**data, status="draft")
    listing.categories = categories
    db.add(listing)
    await db.flush()
    await _replace_media(db, listing, payload.media_ids)
    await db.flush()
    return _listing_read(await _require_listing(db, listing.id))


async def list_listings_admin(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[ListingRead]:
    return await _list_listings(
        db,
        published_only=False,
        kind=None,
        category=None,
        featured=None,
        cursor=cursor,
        limit=limit,
    )


async def list_listings_public(
    db: AsyncSession,
    *,
    kind: str | None,
    category: str | None,
    featured: bool | None,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[ListingRead]:
    return await _list_listings(
        db,
        published_only=True,
        kind=kind,
        category=category,
        featured=featured,
        cursor=cursor,
        limit=limit,
    )


async def _list_listings(
    db: AsyncSession,
    *,
    published_only: bool,
    kind: str | None,
    category: str | None,
    featured: bool | None,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[ListingRead]:
    stmt = select(Listing)
    if published_only:
        stmt = stmt.where(Listing.status == "published")
    if kind is not None:
        stmt = stmt.where(Listing.kind == kind)
    if featured is not None:
        stmt = stmt.where(Listing.featured.is_(featured))
    if category is not None:
        stmt = stmt.where(Listing.categories.any(Category.slug == category))
    if cursor:
        payload = decode_cursor(cursor)
        cursor_featured = payload.get("featured")
        name = payload.get("name")
        listing_id = parse_cursor_uuid(payload.get("id"))
        if not isinstance(cursor_featured, bool) or not isinstance(name, str):
            raise ValidationDomainError(
                "Invalid cursor",
                details=[{"field": "cursor", "issue": "malformed"}],
            )
        # Featured sorts first. SQLAlchemy rejects `<` on a boolean, and only a
        # featured row has later rows with featured = false.
        featured_before = Listing.featured.is_(False) if cursor_featured else false()
        stmt = stmt.where(
            or_(
                featured_before,
                and_(Listing.featured == cursor_featured, Listing.name > name),
                and_(
                    Listing.featured == cursor_featured,
                    Listing.name == name,
                    Listing.id > listing_id,
                ),
            )
        )
    stmt = stmt.order_by(Listing.featured.desc(), Listing.name.asc(), Listing.id.asc())
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"featured": item.featured, "name": item.name, "id": item.id},
    )
    return PaginatedResponse(
        data=[_listing_read(row) for row in visible],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def get_listing(db: AsyncSession, listing_id: UUID) -> ListingRead:
    return _listing_read(await _require_listing(db, listing_id))


async def get_published_listing_by_slug(db: AsyncSession, slug: str) -> ListingRead:
    listing = await db.scalar(
        select(Listing).where(Listing.slug == slug, Listing.status == "published")
    )
    if listing is None:
        raise NotFoundError("Listing not found")
    return _listing_read(listing)


async def update_listing(db: AsyncSession, listing_id: UUID, payload: ListingUpdate) -> ListingRead:
    listing = await _require_listing(db, listing_id)
    changes = payload.model_dump(exclude_unset=True)
    category_ids = changes.pop("category_ids", None)
    media_ids = changes.pop("media_ids", None)
    if "user_id" in changes and changes["user_id"] is not None:
        await identity_service.get_user(db, changes["user_id"])
    if "cover_media_id" in changes and changes["cover_media_id"] is not None:
        await content_service.require_media(db, changes["cover_media_id"])
    if "slug" in changes:
        changes["slug"] = await resolve_slug(
            db,
            Listing.slug,
            Listing.id,
            requested=changes["slug"],
            source=str(changes.get("name", listing.name)),
            ignore_id=listing.id,
        )
    if changes.get("email"):
        changes["email"] = normalize_email(str(changes["email"]))
    if changes.get("status") == "published" and listing.published_at is None:
        listing.published_at = datetime.now(UTC)
    for key, value in changes.items():
        setattr(listing, key, value)
    if category_ids is not None:
        listing.categories = await _categories_for(db, category_ids)
    if media_ids is not None:
        await _replace_media(db, listing, media_ids)
    await db.flush()
    return _listing_read(await _require_listing(db, listing.id))


async def delete_listing(db: AsyncSession, listing_id: UUID) -> None:
    listing = await _require_listing(db, listing_id)
    await db.delete(listing)
    await db.flush()


async def publish_listing(db: AsyncSession, listing_id: UUID) -> ListingRead:
    listing = await _require_listing(db, listing_id)
    listing.status = "published"
    if listing.published_at is None:
        listing.published_at = datetime.now(UTC)
    await db.flush()
    return _listing_read(listing)


async def unpublish_listing(db: AsyncSession, listing_id: UUID) -> ListingRead:
    listing = await _require_listing(db, listing_id)
    listing.status = "draft"
    await db.flush()
    return _listing_read(listing)
