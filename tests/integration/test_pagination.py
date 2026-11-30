from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from uuid import uuid4

from httpx import AsyncClient

from wellness_api.shared.pagination import encode_cursor


def _cursor(payload: object) -> str:
    raw = json.dumps(payload).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


async def test_event_cursor_rejects_bad_fields(client: AsyncClient) -> None:
    naive = encode_cursor({"starts_at": "2026-12-01T10:00:00", "id": str(uuid4())})
    missing_zone = await client.get("/v1/events", params={"cursor": naive})
    assert missing_zone.status_code == 422
    assert missing_zone.json()["error"]["code"] == "VALIDATION_ERROR"
    assert missing_zone.json()["error"]["details"][0]["field"] == "starts_at"

    bad_id = encode_cursor(
        {"starts_at": datetime.now(UTC).isoformat(), "id": "not-a-uuid"},
    )
    bad_identifier = await client.get("/v1/events", params={"cursor": bad_id})
    assert bad_identifier.status_code == 422
    assert bad_identifier.json()["error"]["details"][0]["field"] == "id"

    not_an_object = await client.get("/v1/events", params={"cursor": _cursor([1, 2])})
    assert not_an_object.status_code == 422
    assert not_an_object.json()["error"]["details"][0]["field"] == "cursor"

    not_a_timestamp = encode_cursor({"starts_at": 123, "id": str(uuid4())})
    numeric_time = await client.get("/v1/events", params={"cursor": not_a_timestamp})
    assert numeric_time.status_code == 422
    assert numeric_time.json()["error"]["details"][0]["field"] == "starts_at"

    bad_timestamp = encode_cursor({"starts_at": "not-a-date", "id": str(uuid4())})
    unparseable = await client.get("/v1/events", params={"cursor": bad_timestamp})
    assert unparseable.status_code == 422
    assert unparseable.json()["error"]["details"][0]["field"] == "starts_at"

    numeric_id = encode_cursor(
        {"starts_at": datetime.now(UTC).isoformat(), "id": 5},
    )
    bad_identifier_type = await client.get("/v1/events", params={"cursor": numeric_id})
    assert bad_identifier_type.status_code == 422
    assert bad_identifier_type.json()["error"]["details"][0]["field"] == "id"


async def test_listing_cursor_rejects_a_non_boolean_featured_flag(client: AsyncClient) -> None:
    cursor = encode_cursor({"featured": "yes", "name": "Harbour", "id": str(uuid4())})
    response = await client.get("/v1/listings", params={"cursor": cursor})
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"][0]["field"] == "cursor"
