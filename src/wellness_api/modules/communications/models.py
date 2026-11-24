from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin


class NewsletterSubscription(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "newsletter_subscriptions"

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("'site_footer'"),
    )
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Enquiry(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        CheckConstraint(
            "topic IN ('experience', 'business', 'practitioner', 'other')",
            name="topic",
        ),
        CheckConstraint("status IN ('new', 'closed')", name="status"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    topic: Mapped[str] = mapped_column(String(30), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'new'"),
        index=True,
    )
