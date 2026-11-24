from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql.sqltypes import Uuid

from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin


class Plan(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="status"),
        CheckConstraint("price_cents >= 0", name="price_nonneg"),
        CheckConstraint(
            "status <> 'published' OR published_at IS NOT NULL",
            name="published_at_present",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    interval: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'year'"))
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'EUR'"))
    benefit_copy: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entitlements: Mapped[list[Entitlement]] = relationship(
        "Entitlement",
        back_populates="plan",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="Entitlement.code",
    )


class Entitlement(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "entitlements"
    __table_args__ = (
        CheckConstraint(
            "code IN ('member_rates', 'directory_listing', 'event_offers')",
            name="code",
        ),
    )

    plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("plans.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    plan: Mapped[Plan] = relationship(back_populates="entitlements")
