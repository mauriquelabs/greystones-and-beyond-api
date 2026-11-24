from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from wellness_api.modules.directory import service
from wellness_api.modules.directory.schemas import CategoryRead, ListingRead
from wellness_api.shared.db import get_db
from wellness_api.shared.pagination import DataResponse, PaginatedResponse

router = APIRouter(tags=["directory"])


@router.get("/categories", response_model=DataResponse[list[CategoryRead]])
async def list_categories(
    db: Annotated[AsyncSession, Depends(get_db)],
    kind: Literal["practice", "business", "both"] | None = None,
) -> DataResponse[list[CategoryRead]]:
    return DataResponse(data=await service.list_categories(db, kind=kind))


@router.get("/listings", response_model=PaginatedResponse[ListingRead])
async def list_listings(
    db: Annotated[AsyncSession, Depends(get_db)],
    kind: Literal["practitioner", "business"] | None = None,
    category: str | None = None,
    featured: bool | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PaginatedResponse[ListingRead]:
    return await service.list_listings_public(
        db,
        kind=kind,
        category=category,
        featured=featured,
        cursor=cursor,
        limit=limit,
    )


@router.get("/listings/{slug}", response_model=DataResponse[ListingRead])
async def get_listing(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DataResponse[ListingRead]:
    return DataResponse(data=await service.get_published_listing_by_slug(db, slug))
