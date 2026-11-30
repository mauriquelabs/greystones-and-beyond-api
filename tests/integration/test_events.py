from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, login
from wellness_api.modules.events.models import Registration
from wellness_api.shared.db import get_engine


async def _operator(client: AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    await add_user(
        db_session,
        email="ops@example.com",
        password="operator-password",
        roles=["operator"],
    )
    return await login(client, "ops@example.com", "operator-password")


async def _event(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    title: str = "Morning Breathwork",
    kind: str = "free_rsvp",
    capacity: int | None = None,
    membership_offer: bool = False,
    slug: str | None = None,
    starts_at: datetime | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": title,
        "summary": "A dawn session on the shore.",
        "description": "Bring a mat.",
        "starts_at": (starts_at or datetime.now(UTC) + timedelta(days=3)).isoformat(),
        "kind": kind,
        "capacity": capacity,
        "membership_offer": membership_offer,
    }
    if slug is not None:
        payload["slug"] = slug
    created = await client.post("/v1/admin/events", headers=headers, json=payload)
    assert created.status_code == 201, created.text
    return created.json()["data"]


async def test_drafts_are_hidden_and_slugs_are_stable(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    first = await _event(client, headers)
    second = await _event(client, headers)
    assert first["slug"] == "morning-breathwork"
    assert second["slug"] == "morning-breathwork-2"
    conflict = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Other",
            "slug": "morning-breathwork",
            "summary": "s",
            "description": "d",
            "starts_at": (datetime.now(UTC) + timedelta(days=4)).isoformat(),
            "kind": "free_rsvp",
            "membership_offer": False,
        },
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONFLICT"

    public = await client.get("/v1/events")
    assert public.status_code == 200
    assert public.json()["data"] == []
    hidden = await client.get("/v1/events/morning-breathwork")
    assert hidden.status_code == 404


async def test_members_offer_forces_the_badge(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(
        client, headers, title="Member Dawn", kind="members_offer", membership_offer=False
    )
    assert event["membership_offer"] is True


async def test_registration_idempotency_and_ticket_rules(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    free = await _event(client, headers, title="Shore Walk", capacity=5)
    published = await client.post(f"/v1/admin/events/{free['id']}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["data"]["published_at"] is not None

    paid = await _event(client, headers, title="Paid Studio", kind="paid_ticket", capacity=5)
    await client.post(f"/v1/admin/events/{paid['id']}/publish", headers=headers)
    ticket = await client.post(
        "/v1/admin/ticket-types",
        headers=headers,
        json={"event_id": paid["id"], "name": "General", "price_cents": 1500, "quantity_total": 1},
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["data"]["id"]

    missing_tier = await client.post(
        f"/v1/events/{paid['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "a@example.com", "name": "A"},
    )
    assert missing_tier.status_code == 422
    assert missing_tier.json()["error"]["code"] == "VALIDATION_ERROR"

    free_with_ticket = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "a@example.com", "name": "A", "ticket_type_id": ticket_id},
    )
    assert free_with_ticket.status_code == 422

    other_event = await _event(client, headers, title="Second Paid", kind="paid_ticket")
    await client.post(f"/v1/admin/events/{other_event['id']}/publish", headers=headers)
    mismatch = await client.post(
        f"/v1/events/{other_event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "b@example.com", "name": "B", "ticket_type_id": ticket_id},
    )
    assert mismatch.status_code == 422

    unknown = await client.post(
        f"/v1/events/{paid['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "c@example.com", "name": "C", "ticket_type_id": str(uuid4())},
    )
    assert unknown.status_code == 404

    key = str(uuid4())
    body = {"email": "guest@example.com", "name": "Guest"}
    first = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert first.status_code == 201, first.text
    replay = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert replay.status_code == 201
    assert replay.json() == first.json()

    changed = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": key},
        json={"email": "other@example.com", "name": "Other"},
    )
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "CONFLICT"

    duplicate = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "Guest@Example.com", "name": "Guest"},
    )
    assert duplicate.status_code == 409

    registration = await db_session.scalar(
        select(Registration).where(Registration.email == "guest@example.com")
    )
    assert registration is not None
    registration.status = "cancelled"
    await db_session.commit()
    again = await client.post(
        f"/v1/events/{free['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "guest@example.com", "name": "Guest"},
    )
    assert again.status_code == 201, again.text

    sold_out = await client.post(
        f"/v1/events/{paid['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "one@example.com", "name": "One", "ticket_type_id": ticket_id},
    )
    assert sold_out.status_code == 201, sold_out.text
    overflow = await client.post(
        f"/v1/events/{paid['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "two@example.com", "name": "Two", "ticket_type_id": ticket_id},
    )
    assert overflow.status_code == 409
    assert overflow.json()["error"]["code"] == "CAPACITY_EXCEEDED"


async def test_concurrent_event_capacity(committed_client: AsyncClient) -> None:
    created = await committed_client.post(
        "/v1/auth/login",
        json={"email": "nobody@example.com", "password": "missing"},
    )
    assert created.status_code == 401

    from wellness_api.modules.identity.service import upsert_operator
    from wellness_api.shared.db import get_sessionmaker

    async with get_sessionmaker()() as session:
        await upsert_operator(
            session,
            email="capacity@example.com",
            password="operator-password",
            name="Capacity",
        )
        await session.commit()

    headers = await login(committed_client, "capacity@example.com", "operator-password")
    event = await _event(committed_client, headers, title="Limited Cove", capacity=1)
    published = await committed_client.post(
        f"/v1/admin/events/{event['id']}/publish",
        headers=headers,
    )
    assert published.status_code == 200

    async def register(email: str) -> int:
        response = await committed_client.post(
            f"/v1/events/{event['id']}/registrations",
            headers={"Idempotency-Key": str(uuid4())},
            json={"email": email, "name": email},
        )
        return response.status_code

    statuses = await asyncio.gather(
        register("first@example.com"),
        register("second@example.com"),
    )
    assert sorted(statuses) == [201, 409]


async def test_idempotency_key_is_global_across_events(committed_client: AsyncClient) -> None:
    from wellness_api.modules.identity.service import upsert_operator
    from wellness_api.shared.db import get_sessionmaker

    async with get_sessionmaker()() as session:
        await upsert_operator(
            session,
            email="idem@example.com",
            password="operator-password",
            name="Idem",
        )
        await session.commit()

    headers = await login(committed_client, "idem@example.com", "operator-password")
    first = await _event(committed_client, headers, title="First Cove")
    second = await _event(committed_client, headers, title="Second Cove")
    await committed_client.post(f"/v1/admin/events/{first['id']}/publish", headers=headers)
    await committed_client.post(f"/v1/admin/events/{second['id']}/publish", headers=headers)

    shared_key = str(uuid4())

    async def register(event_id: object, email: str) -> int:
        response = await committed_client.post(
            f"/v1/events/{event_id}/registrations",
            headers={"Idempotency-Key": shared_key},
            json={"email": email, "name": email},
        )
        return response.status_code

    statuses = await asyncio.gather(
        register(first["id"], "alpha@example.com"),
        register(second["id"], "beta@example.com"),
    )
    assert sorted(statuses) == [201, 409]


async def test_members_offer_registration_is_confirmed(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(
        client,
        headers,
        title="Member Shore",
        kind="members_offer",
        capacity=1,
    )
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    created = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "member@example.com", "name": "Member"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["status"] == "confirmed"
    assert created.json()["data"]["ticket_type_id"] is None

    listed = await client.get("/v1/events/member-shore")
    assert listed.status_code == 200
    assert listed.json()["data"]["spots_remaining"] == 0

    overflow = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "other@example.com", "name": "Other"},
    )
    assert overflow.status_code == 409
    assert overflow.json()["error"]["code"] == "CAPACITY_EXCEEDED"


async def test_registration_email_is_normalized(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Normalize Shore")
    await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)

    created = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "  Guest@Example.com ", "name": "Guest"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["email"] == "guest@example.com"

    duplicate = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "guest@example.com", "name": "Guest"},
    )
    assert duplicate.status_code == 409


async def _registration_jobs() -> list[dict[str, object]]:
    engine = get_engine()
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT args FROM procrastinate_jobs "
                "WHERE task_name = 'send_registration_confirmation' ORDER BY id"
            )
        )
        payloads: list[dict[str, object]] = []
        for row in rows:
            args = row[0]
            assert isinstance(args, dict)
            payloads.append(args)
        return payloads


async def test_punctuation_only_titles_share_the_item_slug(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    first = await _event(client, headers, title="!!!")
    second = await _event(client, headers, title="???")
    assert first["slug"] == "item"
    assert second["slug"] == "item-2"


async def test_event_update_can_keep_its_slug_and_rejects_a_taken_one(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    first = await _event(client, headers, title="First Shore")
    second = await _event(client, headers, title="Second Shore")

    kept = await client.patch(
        f"/v1/admin/events/{second['id']}",
        headers=headers,
        json={"slug": second["slug"]},
    )
    assert kept.status_code == 200
    assert kept.json()["data"]["slug"] == second["slug"]

    taken = await client.patch(
        f"/v1/admin/events/{second['id']}",
        headers=headers,
        json={"slug": first["slug"]},
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "CONFLICT"


async def test_event_start_requires_a_timezone(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    response = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Naive Time",
            "summary": "A session.",
            "description": "Bring a mat.",
            "starts_at": "2026-12-01T10:00:00",
            "kind": "free_rsvp",
            "membership_offer": False,
        },
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert any(detail.get("field") == "starts_at" for detail in body["details"])


async def test_public_events_filter_by_window_and_membership(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    now = datetime.now(UTC)
    early = await _event(
        client,
        headers,
        title="Early Shore",
        starts_at=now + timedelta(days=2),
    )
    late = await _event(
        client,
        headers,
        title="Late Shore",
        starts_at=now + timedelta(days=12),
        membership_offer=True,
    )
    hidden = await _event(
        client,
        headers,
        title="Hidden Shore",
        starts_at=now + timedelta(days=6),
    )
    for event in (early, late):
        published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
        assert published.status_code == 200

    midpoint = (now + timedelta(days=7)).isoformat()
    after = await client.get("/v1/events", params={"from": midpoint})
    assert [item["slug"] for item in after.json()["data"]] == ["late-shore"]

    before = await client.get("/v1/events", params={"to": midpoint})
    assert [item["slug"] for item in before.json()["data"]] == ["early-shore"]

    members = await client.get("/v1/events", params={"membership_offer": True})
    assert [item["slug"] for item in members.json()["data"]] == ["late-shore"]

    public = await client.get("/v1/events")
    assert [item["slug"] for item in public.json()["data"]] == ["early-shore", "late-shore"]
    assert hidden["slug"] not in {item["slug"] for item in public.json()["data"]}

    first_page = await client.get("/v1/events", params={"limit": 1})
    assert [item["slug"] for item in first_page.json()["data"]] == ["early-shore"]
    assert first_page.json()["meta"]["has_more"] is True
    second_page = await client.get(
        "/v1/events",
        params={"limit": 1, "cursor": first_page.json()["meta"]["next_cursor"]},
    )
    assert [item["slug"] for item in second_page.json()["data"]] == ["late-shore"]
    assert second_page.json()["meta"]["has_more"] is False


async def test_registration_confirmation_is_queued_once(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Queue Shore", capacity=1)
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    before = await _registration_jobs()
    key = str(uuid4())
    created = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json={"email": "guest@example.com", "name": "Guest"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["status"] == "confirmed"

    queued = await _registration_jobs()
    assert len(queued) == len(before) + 1
    assert queued[-1]["email"] == "guest@example.com"
    assert queued[-1]["event_title"] == "Queue Shore"
    assert queued[-1]["registration_id"] == created.json()["data"]["id"]

    replay = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json={"email": "guest@example.com", "name": "Guest"},
    )
    assert replay.status_code == 201
    assert await _registration_jobs() == queued

    rejected = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "other@example.com", "name": "Other"},
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "CAPACITY_EXCEEDED"
    assert await _registration_jobs() == queued
