from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from wellness_api.shared.errors import ConflictError

_NON_SLUG = re.compile(r"[^a-z0-9]+")
_MAX_SUFFIX = 20


def slugify(value: str) -> str:
    slug = _NON_SLUG.sub("-", value.strip().lower()).strip("-")
    return slug or "item"


async def resolve_slug(
    db: AsyncSession,
    column: InstrumentedAttribute[str],
    id_column: InstrumentedAttribute[UUID],
    *,
    requested: str | None,
    source: str,
    ignore_id: UUID | None = None,
) -> str:
    if requested is not None:
        slug = slugify(requested)
        if await _exists(db, column, id_column, slug, ignore_id):
            raise ConflictError(f"Slug '{slug}' is already in use")
        return slug

    base = slugify(source)
    for suffix in range(1, _MAX_SUFFIX + 1):
        candidate = base if suffix == 1 else f"{base}-{suffix}"
        if not await _exists(db, column, id_column, candidate, ignore_id):
            return candidate
    raise ConflictError(f"Could not allocate a unique slug for '{source}'")


async def _exists(
    db: AsyncSession,
    column: InstrumentedAttribute[str],
    id_column: InstrumentedAttribute[UUID],
    slug: str,
    ignore_id: UUID | None,
) -> bool:
    stmt = select(id_column).where(column == slug)
    if ignore_id is not None:
        stmt = stmt.where(id_column != ignore_id)
    found = await db.scalar(stmt.limit(1))
    return found is not None
