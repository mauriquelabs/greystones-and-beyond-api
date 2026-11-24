from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PublishStatus = Literal["draft", "published", "archived"]
MediaKind = Literal["image", "video", "file"]


class MediaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    url: str
    alt: str
    width: int | None
    height: int | None
    kind: str
    created_at: datetime
    updated_at: datetime


class MediaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=1024)
    alt: str = Field(default="", max_length=255)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    kind: MediaKind = "image"


class MediaUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str | None = Field(default=None, min_length=1, max_length=1024)
    alt: str | None = Field(default=None, max_length=255)
    width: int | None = Field(default=None, ge=0)
    height: int | None = Field(default=None, ge=0)
    kind: MediaKind | None = None


class ArticleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    slug: str
    excerpt: str
    body: str
    cover_media_id: UUID | None
    cover_image: MediaRead | None = None
    author_name: str
    tags: list[str]
    seo_title: str | None
    seo_description: str | None
    status: str
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ArticleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    excerpt: str
    body: str
    cover_media_id: UUID | None = None
    author_name: str = Field(min_length=1, max_length=120)
    tags: list[str] = Field(default_factory=list)
    seo_title: str | None = Field(default=None, max_length=255)
    seo_description: str | None = Field(default=None, max_length=500)
    wix_id: str | None = Field(default=None, max_length=128)


class ArticleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=255)
    excerpt: str | None = None
    body: str | None = None
    cover_media_id: UUID | None = None
    author_name: str | None = Field(default=None, min_length=1, max_length=120)
    tags: list[str] | None = None
    seo_title: str | None = Field(default=None, max_length=255)
    seo_description: str | None = Field(default=None, max_length=500)


class PartnerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    logo_media_id: UUID
    logo: MediaRead | None = None
    url: str | None
    sort_order: int
    status: str
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PartnerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    logo_media_id: UUID
    url: str | None = Field(default=None, max_length=1024)
    sort_order: int = 0
    wix_id: str | None = Field(default=None, max_length=128)


class PartnerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    logo_media_id: UUID | None = None
    url: str | None = Field(default=None, max_length=1024)
    sort_order: int | None = None
