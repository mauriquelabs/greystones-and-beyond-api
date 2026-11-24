from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.content import service
from wellness_api.modules.content.schemas import ArticleRead, PartnerRead
from wellness_api.shared.db import get_db
from wellness_api.shared.pagination import DataResponse, PaginatedResponse

router = APIRouter(tags=["content"])


@router.get("/articles", response_model=PaginatedResponse[ArticleRead])
async def list_articles(
    db: Annotated[AsyncSession, Depends(get_db)],
    tag: str | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[ArticleRead]:
    return await service.list_articles_public(db, tag=tag, cursor=cursor, limit=limit)


@router.get("/articles/{slug}", response_model=DataResponse[ArticleRead])
async def get_article(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[ArticleRead]:
    return DataResponse(data=await service.get_published_article_by_slug(db, slug))


@router.get("/partners", response_model=DataResponse[list[PartnerRead]])
async def list_partners(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[list[PartnerRead]]:
    return DataResponse(data=await service.list_partners_public(db))
