from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from wellness_api.shared.db import Base, TimestampMixin, UUIDMixin

_ROLES = "ARRAY['member', 'practitioner', 'business', 'operator']::varchar[]"


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"roles <@ {_ROLES}", name="roles_allowed"),)

    wix_id: Mapped[str | None] = mapped_column(String(128), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(40))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)),
        nullable=False,
        server_default=text("'{}'::varchar[]"),
    )
    locale: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        server_default=text("'en-IE'"),
    )
    marketing_opt_in: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
