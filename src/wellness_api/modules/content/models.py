from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql.sqltypes import Uuid

from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin


class MediaAsset(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "media_assets"
    __table_args__ = (CheckConstraint("kind IN ('image', 'video', 'file')", name="kind"),)

    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    alt: Mapped[str] = mapped_column(String(255), nullable=False, server_default=text("''"))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'image'"))


class Article(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "articles"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="status"),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="published_at_present",
        ),
        Index(
            "idx_articles_published",
            text("published_at DESC"),
            text("id DESC"),
            postgresql_where=text("status = 'published'"),
        ),
    )

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="SET NULL"),
    )
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)),
        nullable=False,
        server_default=text("'{}'::varchar[]"),
    )
    seo_title: Mapped[str | None] = mapped_column(String(255))
    seo_description: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    cover_media: Mapped[MediaAsset | None] = relationship(MediaAsset, lazy="selectin")


class Partner(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "partners"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="status"),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="published_at_present",
        ),
        Index(
            "idx_partners_published_order",
            "sort_order",
            "id",
            postgresql_where=text("status = 'published'"),
        ),
    )

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    logo_media_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="RESTRICT"),
        nullable=False,
    )
    url: Mapped[str | None] = mapped_column(String(1024))
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    logo: Mapped[MediaAsset] = relationship(MediaAsset, lazy="selectin")
