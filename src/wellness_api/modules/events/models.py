from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql.sqltypes import Uuid

from wellness_api.modules.content.models import MediaAsset
from wellness_api.modules.identity.models import User
from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin

# Registers the users table so registrations.user_id can resolve users.id.
_ = User


class Venue(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "venues"

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str | None] = mapped_column(String(500))
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    geo_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    geo_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))


class Event(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('free_rsvp', 'paid_ticket', 'members_offer')",
            name="kind",
        ),
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="status"),
        CheckConstraint("capacity IS NULL OR capacity >= 0", name="capacity_nonneg"),
        CheckConstraint(
            "kind <> 'members_offer' OR membership_offer",
            name="members_offer_consistent",
        ),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="published_at_present",
        ),
        Index(
            "idx_events_published_starts",
            "starts_at",
            "id",
            postgresql_where=text("status = 'published'"),
        ),
    )

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    venue_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("venues.id", ondelete="SET NULL"),
    )
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("media_assets.id", ondelete="SET NULL"),
    )
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer)
    membership_offer: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    venue: Mapped[Venue | None] = relationship(Venue, lazy="selectin")
    cover_media: Mapped[MediaAsset | None] = relationship(MediaAsset, lazy="selectin")
    ticket_types: Mapped[list[TicketType]] = relationship(
        "TicketType",
        back_populates="event",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="TicketType.created_at",
    )


class TicketType(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "ticket_types"
    __table_args__ = (
        CheckConstraint("price_cents >= 0", name="price_nonneg"),
        CheckConstraint(
            "quantity_total IS NULL OR quantity_total >= 0",
            name="quantity_nonneg",
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'EUR'"))
    quantity_total: Mapped[int | None] = mapped_column(Integer)
    event: Mapped[Event] = relationship(back_populates="ticket_types")


class Registration(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "registrations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('confirmed', 'pending_payment', 'cancelled', 'waitlisted')",
            name="status",
        ),
        CheckConstraint("source IN ('site', 'app', 'admin')", name="source"),
        Index(
            "uq_registrations_active_email",
            "event_id",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    ticket_type_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ticket_types.id", ondelete="SET NULL"),
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'site'"))
