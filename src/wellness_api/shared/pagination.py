from __future__ import annotations

import base64
import json
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from wellness_api.shared.errors import ErrorDetail, ValidationDomainError


class PageMeta(BaseModel):
    next_cursor: str | None
    has_more: bool


class PaginatedResponse[T](BaseModel):
    data: list[T]
    meta: PageMeta


class DataResponse[T](BaseModel):
    data: T


def encode_cursor(values: dict[str, object]) -> str:
    raw = json.dumps(values, separators=(",", ":"), default=_json_default).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> dict[str, Any]:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, json.JSONDecodeError) as exc:
        raise _bad_cursor() from exc
    if not isinstance(data, dict):
        raise _bad_cursor()
    return data


def parse_cursor_datetime(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise _bad_cursor(field)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise _bad_cursor(field) from exc
    if parsed.tzinfo is None:
        raise _bad_cursor(field)
    return parsed


def parse_cursor_uuid(value: object, field: str = "id") -> UUID:
    if not isinstance(value, str):
        raise _bad_cursor(field)
    try:
        return UUID(value)
    except ValueError as exc:
        raise _bad_cursor(field) from exc


def take_page[T](
    rows: Sequence[T],
    limit: int,
    cursor_for: Callable[[T], dict[str, object]],
) -> tuple[list[T], str | None, bool]:
    has_more = len(rows) > limit
    visible = list(rows[:limit])
    next_cursor = encode_cursor(cursor_for(visible[-1])) if has_more and visible else None
    return visible, next_cursor, has_more


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"Cursor value is not JSON serialisable: {type(value).__name__}")


def _bad_cursor(field: str = "cursor") -> ValidationDomainError:
    detail: ErrorDetail = {"field": field, "issue": "malformed"}
    return ValidationDomainError("Invalid cursor", details=[detail])
