from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from wellness_api.modules.content.schemas import MediaRead

CategoryKind = Literal["practice", "business", "both"]
ListingKind = Literal["practitioner", "business"]
ListingStatus = Literal["draft", "pending_review", "published", "archived"]


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    kind: str
    created_at: datetime
    updated_at: datetime


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=120)
    kind: CategoryKind
    wix_id: str | None = Field(default=None, max_length=128)


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=120)
    kind: CategoryKind | None = None


class ListingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: str
    user_id: UUID | None
    name: str
    slug: str
    summary: str
    description: str
    phone: str | None
    email: str | None
    website: str | None
    locality: str
    featured: bool
    cover_media_id: UUID | None
    cover_image: MediaRead | None = None
    categories: list[CategoryRead] = Field(default_factory=list)
    media: list[MediaRead] = Field(default_factory=list)
    status: str
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ListingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ListingKind
    user_id: UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str
    description: str
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=1024)
    locality: str = Field(min_length=1, max_length=120)
    featured: bool = False
    cover_media_id: UUID | None = None
    category_ids: list[UUID] = Field(default_factory=list)
    media_ids: list[UUID] = Field(default_factory=list)
    wix_id: str | None = Field(default=None, max_length=128)


class ListingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: ListingKind | None = None
    user_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = None
    description: str | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=1024)
    locality: str | None = Field(default=None, min_length=1, max_length=120)
    featured: bool | None = None
    cover_media_id: UUID | None = None
    category_ids: list[UUID] | None = None
    media_ids: list[UUID] | None = None
    status: ListingStatus | None = None
