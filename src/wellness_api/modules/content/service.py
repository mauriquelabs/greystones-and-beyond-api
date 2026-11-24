from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.content.models import Article, MediaAsset, Partner
from wellness_api.modules.content.schemas import (
    ArticleCreate,
    ArticleRead,
    ArticleUpdate,
    MediaCreate,
    MediaRead,
    MediaUpdate,
    PartnerCreate,
    PartnerRead,
    PartnerUpdate,
)
from wellness_api.shared.errors import ConflictError, NotFoundError
from wellness_api.shared.pagination import (
    PageMeta,
    PaginatedResponse,
    decode_cursor,
    parse_cursor_datetime,
    parse_cursor_uuid,
    take_page,
)
from wellness_api.shared.slugs import resolve_slug


def _media_read(media: MediaAsset | None) -> MediaRead | None:
    if media is None:
        return None
    return MediaRead.model_validate(media)


def _article_read(article: Article) -> ArticleRead:
    data = ArticleRead.model_validate(article)
    return data.model_copy(update={"cover_image": _media_read(article.cover_media)})


def _partner_read(partner: Partner) -> PartnerRead:
    data = PartnerRead.model_validate(partner)
    return data.model_copy(update={"logo": _media_read(partner.logo)})


async def require_media(db: AsyncSession, media_id: UUID) -> MediaAsset:
    media = await db.get(MediaAsset, media_id)
    if media is None:
        raise NotFoundError("Media asset not found")
    return media


async def create_media(db: AsyncSession, payload: MediaCreate) -> MediaRead:
    media = MediaAsset(**payload.model_dump())
    db.add(media)
    await db.flush()
    await db.refresh(media)
    return MediaRead.model_validate(media)


async def list_media(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[MediaRead]:
    stmt = select(MediaAsset).order_by(MediaAsset.created_at.desc(), MediaAsset.id.desc())
    if cursor:
        payload = decode_cursor(cursor)
        created_at = parse_cursor_datetime(payload.get("created_at"), "created_at")
        media_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                MediaAsset.created_at < created_at,
                and_(MediaAsset.created_at == created_at, MediaAsset.id < media_id),
            )
        )
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"created_at": item.created_at, "id": item.id},
    )
    return PaginatedResponse(
        data=[MediaRead.model_validate(item) for item in visible],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def get_media(db: AsyncSession, media_id: UUID) -> MediaRead:
    return MediaRead.model_validate(await require_media(db, media_id))


async def update_media(db: AsyncSession, media_id: UUID, payload: MediaUpdate) -> MediaRead:
    media = await require_media(db, media_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(media, key, value)
    await db.flush()
    await db.refresh(media)
    return MediaRead.model_validate(media)


async def delete_media(db: AsyncSession, media_id: UUID) -> None:
    media = await require_media(db, media_id)
    await db.delete(media)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Media asset is still in use") from exc


async def create_article(db: AsyncSession, payload: ArticleCreate) -> ArticleRead:
    if payload.cover_media_id is not None:
        await require_media(db, payload.cover_media_id)
    data = payload.model_dump()
    data["slug"] = await resolve_slug(
        db,
        Article.slug,
        Article.id,
        requested=payload.slug,
        source=payload.title,
    )
    article = Article(**data, status="draft")
    db.add(article)
    await db.flush()
    return _article_read(await _reload_article(db, article.id))


async def list_articles_admin(
    db: AsyncSession,
    *,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[ArticleRead]:
    stmt = select(Article).order_by(Article.created_at.desc(), Article.id.desc())
    if cursor:
        payload = decode_cursor(cursor)
        created_at = parse_cursor_datetime(payload.get("created_at"), "created_at")
        article_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                Article.created_at < created_at,
                and_(Article.created_at == created_at, Article.id < article_id),
            )
        )
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"created_at": item.created_at, "id": item.id},
    )
    return PaginatedResponse(
        data=[_article_read(item) for item in visible],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def list_articles_public(
    db: AsyncSession,
    *,
    tag: str | None,
    cursor: str | None,
    limit: int,
) -> PaginatedResponse[ArticleRead]:
    stmt = select(Article).where(Article.status == "published")
    if tag:
        stmt = stmt.where(Article.tags.contains([tag]))
    if cursor:
        payload = decode_cursor(cursor)
        published_at = parse_cursor_datetime(payload.get("published_at"), "published_at")
        article_id = parse_cursor_uuid(payload.get("id"))
        stmt = stmt.where(
            or_(
                Article.published_at < published_at,
                and_(Article.published_at == published_at, Article.id < article_id),
            )
        )
    stmt = stmt.order_by(Article.published_at.desc(), Article.id.desc())
    rows = list(await db.scalars(stmt.limit(limit + 1)))
    visible, next_cursor, has_more = take_page(
        rows,
        limit,
        lambda item: {"published_at": item.published_at, "id": item.id},
    )
    return PaginatedResponse(
        data=[_article_read(item) for item in visible],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


async def get_article(db: AsyncSession, article_id: UUID) -> ArticleRead:
    return _article_read(await _reload_article(db, article_id))


async def get_published_article_by_slug(db: AsyncSession, slug: str) -> ArticleRead:
    article = await db.scalar(
        select(Article).where(Article.slug == slug, Article.status == "published")
    )
    if article is None:
        raise NotFoundError("Article not found")
    return _article_read(article)


async def update_article(
    db: AsyncSession,
    article_id: UUID,
    payload: ArticleUpdate,
) -> ArticleRead:
    article = await _reload_article(db, article_id)
    changes = payload.model_dump(exclude_unset=True)
    if "cover_media_id" in changes and changes["cover_media_id"] is not None:
        await require_media(db, changes["cover_media_id"])
    if "slug" in changes:
        changes["slug"] = await resolve_slug(
            db,
            Article.slug,
            Article.id,
            requested=changes["slug"],
            source=changes.get("title", article.title),
            ignore_id=article.id,
        )
    for key, value in changes.items():
        setattr(article, key, value)
    await db.flush()
    return _article_read(await _reload_article(db, article.id))


async def delete_article(db: AsyncSession, article_id: UUID) -> None:
    article = await _reload_article(db, article_id)
    await db.delete(article)
    await db.flush()


async def publish_article(db: AsyncSession, article_id: UUID) -> ArticleRead:
    article = await _reload_article(db, article_id)
    article.status = "published"
    if article.published_at is None:
        article.published_at = datetime.now(UTC)
    await db.flush()
    return _article_read(article)


async def unpublish_article(db: AsyncSession, article_id: UUID) -> ArticleRead:
    article = await _reload_article(db, article_id)
    article.status = "draft"
    await db.flush()
    return _article_read(article)


async def create_partner(db: AsyncSession, payload: PartnerCreate) -> PartnerRead:
    await require_media(db, payload.logo_media_id)
    partner = Partner(**payload.model_dump(), status="draft")
    db.add(partner)
    await db.flush()
    return _partner_read(await _reload_partner(db, partner.id))


async def list_partners_admin(db: AsyncSession) -> list[PartnerRead]:
    rows = await db.scalars(select(Partner).order_by(Partner.sort_order.asc(), Partner.id.asc()))
    return [_partner_read(row) for row in rows]


async def list_partners_public(db: AsyncSession) -> list[PartnerRead]:
    rows = await db.scalars(
        select(Partner)
        .where(Partner.status == "published")
        .order_by(Partner.sort_order.asc(), Partner.id.asc())
    )
    return [_partner_read(row) for row in rows]


async def get_partner(db: AsyncSession, partner_id: UUID) -> PartnerRead:
    return _partner_read(await _reload_partner(db, partner_id))


async def update_partner(
    db: AsyncSession,
    partner_id: UUID,
    payload: PartnerUpdate,
) -> PartnerRead:
    partner = await _reload_partner(db, partner_id)
    changes = payload.model_dump(exclude_unset=True)
    if "logo_media_id" in changes and changes["logo_media_id"] is not None:
        await require_media(db, changes["logo_media_id"])
    for key, value in changes.items():
        setattr(partner, key, value)
    await db.flush()
    return _partner_read(await _reload_partner(db, partner.id))


async def delete_partner(db: AsyncSession, partner_id: UUID) -> None:
    partner = await _reload_partner(db, partner_id)
    await db.delete(partner)
    await db.flush()


async def publish_partner(db: AsyncSession, partner_id: UUID) -> PartnerRead:
    partner = await _reload_partner(db, partner_id)
    partner.status = "published"
    if partner.published_at is None:
        partner.published_at = datetime.now(UTC)
    await db.flush()
    return _partner_read(partner)


async def unpublish_partner(db: AsyncSession, partner_id: UUID) -> PartnerRead:
    partner = await _reload_partner(db, partner_id)
    partner.status = "draft"
    await db.flush()
    return _partner_read(partner)


async def _reload_article(db: AsyncSession, article_id: UUID) -> Article:
    article = await db.scalar(select(Article).where(Article.id == article_id))
    if article is None:
        raise NotFoundError("Article not found")
    return article


async def _reload_partner(db: AsyncSession, partner_id: UUID) -> Partner:
    partner = await db.scalar(select(Partner).where(Partner.id == partner_id))
    if partner is None:
        raise NotFoundError("Partner not found")
    return partner
