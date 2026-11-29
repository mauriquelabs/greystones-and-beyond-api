from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import operator_headers
from wellness_api.modules.events.models import Registration


async def test_venue_and_event_admin_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session)

    venue = await client.post(
        "/v1/admin/venues",
        headers=headers,
        json={
            "name": "South Beach",
            "address": "Cliff Road",
            "locality": "Greystones",
            "geo_lat": 53.1401,
            "geo_lng": -6.0635,
        },
    )
    assert venue.status_code == 201, venue.text
    venue_id = venue.json()["data"]["id"]

    listed = await client.get("/v1/admin/venues", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == venue_id for item in listed.json()["data"])

    fetched = await client.get(f"/v1/admin/venues/{venue_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["name"] == "South Beach"

    patched = await client.patch(
        f"/v1/admin/venues/{venue_id}",
        headers=headers,
        json={"name": "South Beach Pavilion", "geo_lat": 53.1402},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["name"] == "South Beach Pavilion"
    assert patched.json()["data"]["geo_lat"] == 53.1402

    starts = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    ends = (datetime.now(UTC) + timedelta(days=5, hours=2)).isoformat()
    created = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Dawn Swim",
            "summary": "Cold water.",
            "description": "Bring a towel.",
            "starts_at": starts,
            "ends_at": ends,
            "venue_id": venue_id,
            "kind": "free_rsvp",
            "capacity": 3,
            "membership_offer": False,
        },
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["data"]["id"]
    assert created.json()["data"]["venue"]["id"] == venue_id
    assert created.json()["data"]["spots_remaining"] == 3

    second = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Evening Stretch",
            "summary": "Gentle.",
            "description": "Mats welcome.",
            "starts_at": (datetime.now(UTC) + timedelta(days=6)).isoformat(),
            "kind": "free_rsvp",
            "membership_offer": False,
        },
    )
    assert second.status_code == 201

    admin_list = await client.get("/v1/admin/events", headers=headers, params={"limit": 1})
    assert admin_list.status_code == 200
    assert admin_list.json()["meta"]["has_more"] is True
    cursor = admin_list.json()["meta"]["next_cursor"]
    page_two = await client.get(
        "/v1/admin/events",
        headers=headers,
        params={"limit": 20, "cursor": cursor},
    )
    assert page_two.status_code == 200
    assert all(item["id"] != admin_list.json()["data"][0]["id"] for item in page_two.json()["data"])

    updated = await client.patch(
        f"/v1/admin/events/{event_id}",
        headers=headers,
        json={"summary": "Cold water on the shore.", "capacity": 2},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["summary"] == "Cold water on the shore."
    assert updated.json()["data"]["capacity"] == 2

    bad_window = await client.patch(
        f"/v1/admin/events/{event_id}",
        headers=headers,
        json={"ends_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
    )
    assert bad_window.status_code == 422

    published = await client.post(f"/v1/admin/events/{event_id}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["data"]["status"] == "published"

    public = await client.get("/v1/events/dawn-swim")
    assert public.status_code == 200
    assert public.json()["data"]["venue"]["name"] == "South Beach Pavilion"

    unpublished = await client.post(f"/v1/admin/events/{event_id}/unpublish", headers=headers)
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert (await client.get("/v1/events/dawn-swim")).status_code == 404

    await client.post(f"/v1/admin/events/{event_id}/publish", headers=headers)
    deleted_event = await client.delete(f"/v1/admin/events/{event_id}", headers=headers)
    assert deleted_event.status_code == 204

    deleted_venue = await client.delete(f"/v1/admin/venues/{venue_id}", headers=headers)
    assert deleted_venue.status_code == 204
    assert (await client.get(f"/v1/admin/venues/{venue_id}", headers=headers)).status_code == 404


async def test_ticket_types_and_registrations_admin(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="tickets@example.com")
    event = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Studio Class",
            "summary": "Paid session.",
            "description": "Bring water.",
            "starts_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "kind": "paid_ticket",
            "capacity": 10,
            "membership_offer": False,
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["data"]["id"]
    await client.post(f"/v1/admin/events/{event_id}/publish", headers=headers)

    ticket = await client.post(
        "/v1/admin/ticket-types",
        headers=headers,
        json={
            "event_id": event_id,
            "name": "General",
            "price_cents": 2500,
            "quantity_total": 2,
        },
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["data"]["id"]
    assert ticket.json()["data"]["spots_remaining"] == 2

    listed = await client.get(
        "/v1/admin/ticket-types",
        headers=headers,
        params={"event_id": event_id},
    )
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]] == [ticket_id]

    fetched = await client.get(f"/v1/admin/ticket-types/{ticket_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["name"] == "General"

    patched = await client.patch(
        f"/v1/admin/ticket-types/{ticket_id}",
        headers=headers,
        json={"name": "General Admission", "price_cents": 3000},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["name"] == "General Admission"
    assert patched.json()["data"]["price_cents"] == 3000

    first = await client.post(
        f"/v1/events/{event_id}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "email": "guest@example.com",
            "name": "Guest",
            "ticket_type_id": ticket_id,
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["data"]["status"] == "pending_payment"

    regs = await client.get(f"/v1/admin/events/{event_id}/registrations", headers=headers)
    assert regs.status_code == 200
    assert len(regs.json()["data"]) == 1
    assert regs.json()["data"][0]["email"] == "guest@example.com"

    event_detail = await client.get(f"/v1/admin/events/{event_id}", headers=headers)
    assert event_detail.status_code == 200
    assert event_detail.json()["data"]["spots_remaining"] == 9
    assert event_detail.json()["data"]["ticket_types"][0]["spots_remaining"] == 1

    deleted = await client.delete(f"/v1/admin/ticket-types/{ticket_id}", headers=headers)
    assert deleted.status_code == 204
    assert (
        await client.get(f"/v1/admin/ticket-types/{ticket_id}", headers=headers)
    ).status_code == 404


async def test_event_update_rejects_unknown_refs_and_can_clear_them(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="refs-update@example.com")
    venue = await client.post(
        "/v1/admin/venues",
        headers=headers,
        json={"name": "Harbour", "locality": "Greystones"},
    )
    assert venue.status_code == 201, venue.text
    venue_id = venue.json()["data"]["id"]
    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/harbour.png", "alt": "Harbour"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]

    created = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Harbour Session",
            "summary": "On the pier.",
            "description": "Bring a coat.",
            "starts_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
            "venue_id": venue_id,
            "cover_media_id": media_id,
            "kind": "free_rsvp",
            "membership_offer": False,
        },
    )
    assert created.status_code == 201, created.text
    event_id = created.json()["data"]["id"]

    missing_venue = await client.patch(
        f"/v1/admin/events/{event_id}",
        headers=headers,
        json={"venue_id": str(uuid4()), "summary": "Should not stick"},
    )
    assert missing_venue.status_code == 404
    assert missing_venue.json()["error"]["code"] == "NOT_FOUND"
    assert missing_venue.json()["error"]["message"] == "Venue not found"

    missing_cover = await client.patch(
        f"/v1/admin/events/{event_id}",
        headers=headers,
        json={"cover_media_id": str(uuid4()), "summary": "Should not stick"},
    )
    assert missing_cover.status_code == 404
    assert missing_cover.json()["error"]["message"] == "Media asset not found"

    kept = await client.get(f"/v1/admin/events/{event_id}", headers=headers)
    assert kept.status_code == 200
    assert kept.json()["data"]["summary"] == "On the pier."
    assert kept.json()["data"]["venue_id"] == venue_id
    assert kept.json()["data"]["cover_media_id"] == media_id

    cleared = await client.patch(
        f"/v1/admin/events/{event_id}",
        headers=headers,
        json={"venue_id": None, "cover_media_id": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["data"]["title"] == "Harbour Session"
    assert cleared.json()["data"]["venue_id"] is None
    assert cleared.json()["data"]["cover_media_id"] is None

    db_session.expire_all()
    stored = await client.get(f"/v1/admin/events/{event_id}", headers=headers)
    assert stored.status_code == 200
    assert stored.json()["data"]["venue_id"] is None
    assert stored.json()["data"]["venue"] is None
    assert stored.json()["data"]["cover_media_id"] is None
    assert stored.json()["data"]["cover_image"] is None


async def test_deleting_a_ticket_keeps_the_registration(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="ticket-delete@example.com")
    event = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Paid Pier",
            "summary": "Ticketed.",
            "description": "Bring water.",
            "starts_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "kind": "paid_ticket",
            "membership_offer": False,
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["data"]["id"]
    published = await client.post(f"/v1/admin/events/{event_id}/publish", headers=headers)
    assert published.status_code == 200

    ticket = await client.post(
        "/v1/admin/ticket-types",
        headers=headers,
        json={"event_id": event_id, "name": "General", "price_cents": 2000, "quantity_total": 4},
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["data"]["id"]

    registered = await client.post(
        f"/v1/events/{event_id}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "buyer@example.com", "name": "Buyer", "ticket_type_id": ticket_id},
    )
    assert registered.status_code == 201, registered.text
    registration_id = registered.json()["data"]["id"]

    deleted = await client.delete(f"/v1/admin/ticket-types/{ticket_id}", headers=headers)
    assert deleted.status_code == 204

    # ON DELETE SET NULL runs in the database. Drop the cached ticket id so this
    # read matches the next request.
    db_session.expire_all()
    listed = await client.get(f"/v1/admin/events/{event_id}/registrations", headers=headers)
    assert listed.status_code == 200
    body = listed.json()["data"]
    assert len(body) == 1
    assert body[0]["id"] == registration_id
    assert body[0]["email"] == "buyer@example.com"
    assert body[0]["status"] == "pending_payment"
    assert body[0]["ticket_type_id"] is None

    missing_id = str(uuid4())
    updated = await client.patch(
        f"/v1/admin/ticket-types/{missing_id}",
        headers=headers,
        json={"name": "Gone"},
    )
    assert updated.status_code == 404
    assert updated.json()["error"]["code"] == "NOT_FOUND"
    assert updated.json()["error"]["message"] == "Ticket type not found"
    removed = await client.delete(f"/v1/admin/ticket-types/{missing_id}", headers=headers)
    assert removed.status_code == 404
    assert removed.json()["error"]["message"] == "Ticket type not found"


async def test_deleting_an_event_removes_its_registrations(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="event-delete@example.com")
    event = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Cove Gathering",
            "summary": "Short swim.",
            "description": "Towels.",
            "starts_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
            "kind": "free_rsvp",
            "membership_offer": False,
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["data"]["id"]
    published = await client.post(f"/v1/admin/events/{event_id}/publish", headers=headers)
    assert published.status_code == 200

    registered = await client.post(
        f"/v1/events/{event_id}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "swimmer@example.com", "name": "Swimmer"},
    )
    assert registered.status_code == 201, registered.text
    registration_id = registered.json()["data"]["id"]

    deleted = await client.delete(f"/v1/admin/events/{event_id}", headers=headers)
    assert deleted.status_code == 204

    db_session.expire_all()
    assert await db_session.get(Registration, UUID(registration_id)) is None
    missing = await client.get(f"/v1/admin/events/{event_id}/registrations", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "Event not found"
