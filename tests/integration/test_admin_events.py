from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import operator_headers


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
