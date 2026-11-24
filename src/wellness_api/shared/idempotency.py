from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import Header
from sqlalchemy import DateTime, Integer, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from wellness_api.shared.db import Base
from wellness_api.shared.errors import ConflictError, ErrorDetail, ValidationDomainError


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    route: Mapped[str] = mapped_column(String(255), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


def hash_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def require_idempotency_key(
    idempotency_key: str = Header(alias="Idempotency-Key"),
) -> UUID:
    try:
        return UUID(idempotency_key)
    except ValueError as exc:
        detail: ErrorDetail = {"field": "Idempotency-Key", "issue": "must be a UUID"}
        raise ValidationDomainError("Idempotency-Key must be a UUID", details=[detail]) from exc


async def lock_idempotency_key(db: AsyncSession, key: UUID) -> None:
    """Serialize all uses of the same Idempotency-Key for the current transaction.

    Event-row locks alone do not protect keys reused across different events.
    """
    # Two-int form takes signed int4 values; use the first eight bytes of the UUID.
    high = int.from_bytes(key.bytes[0:4], byteorder="big", signed=True)
    low = int.from_bytes(key.bytes[4:8], byteorder="big", signed=True)
    await db.execute(
        text("SELECT pg_advisory_xact_lock(:high, :low)"),
        {"high": high, "low": low},
    )


async def get_idempotency(db: AsyncSession, key: UUID) -> IdempotencyKey | None:
    return await db.get(IdempotencyKey, key)


def replay_or_conflict(
    existing: IdempotencyKey,
    *,
    route: str,
    request_hash: str,
) -> tuple[int, dict[str, Any]]:
    if existing.route != route or existing.request_hash != request_hash:
        raise ConflictError("Idempotency key was reused with a different request")
    body = existing.response_body
    if not isinstance(body, dict):
        raise ConflictError("Stored idempotency response is invalid")
    return existing.response_status, body


async def store_idempotency(
    db: AsyncSession,
    *,
    key: UUID,
    route: str,
    request_hash: str,
    status: int,
    body: dict[str, Any],
) -> None:
    db.add(
        IdempotencyKey(
            key=key,
            route=route,
            request_hash=request_hash,
            response_status=status,
            response_body=body,
        )
    )
    await db.flush()
