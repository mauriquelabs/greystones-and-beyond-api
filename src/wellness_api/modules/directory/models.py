from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql.sqltypes import Uuid

from wellness_api.modules.content.models import MediaAsset
from wellness_api.modules.identity.models import User
from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin

# Registers the users table so listings.user_id can resolve users.id.
_ = User

listing_categories = Table(
    "listing_categories",
    Base.metadata,
    Column(
        "listing_id",
        Uuid(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "category_id",
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Category(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (CheckConstraint("kind IN ('practice', 'business', 'both')", name="kind"),)

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)


class Listing(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        CheckConstraint("kind IN ('practitioner', 'business')", name="kind"),
        CheckConstraint(
            "status IN ('draft', 'pending_review', 'published', 'archived')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="published_at_present",
        ),
        Index(
            "idx_listings_published_order",
            text("featured DESC"),
            text("name ASC"),
            text("id ASC"),
            postgresql_where=text("status = 'published'"),
        ),
    )

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(255))
    website: Mapped[str | None] = mapped_column(String(1024))
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    featured: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
        index=True,
    )
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="SET NULL"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cover_media: Mapped[MediaAsset | None] = relationship(MediaAsset, lazy="selectin")
    categories: Mapped[list[Category]] = relationship(
        secondary=listing_categories,
        lazy="selectin",
        order_by="Category.name",
    )
    media_links: Mapped[list[ListingMedia]] = relationship(
        "ListingMedia",
        back_populates="listing",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="ListingMedia.sort_order",
    )


class ListingMedia(Base):
    __tablename__ = "listing_media"
    __table_args__ = (Index("idx_listing_media_order", "listing_id", "sort_order"),)

    listing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        primary_key=True,
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    listing: Mapped[Listing] = relationship(back_populates="media_links")
    media: Mapped[MediaAsset] = relationship(MediaAsset, lazy="selectin")
