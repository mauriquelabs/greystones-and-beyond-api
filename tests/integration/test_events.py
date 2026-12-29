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
) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": title,
        "summary": "A dawn session on the shore.",
        "description": "Bring a mat.",
        "starts_at": (datetime.now(UTC) + timedelta(days=3)).isoformat(),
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


async def _confirmation_job_count() -> int:
    engine = get_engine()
    async with engine.connect() as connection:
        count = await connection.scalar(
            text(
                "SELECT count(*) FROM procrastinate_jobs "
                "WHERE task_name = 'send_registration_confirmation'"
            )
        )
    return int(count or 0)


async def test_members_offer_ticket_is_confirmed_and_limited_separately(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(
        client,
        headers,
        title="Member Ticket Shore",
        kind="members_offer",
        capacity=5,
    )
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    ticket = await client.post(
        "/v1/admin/ticket-types",
        headers=headers,
        json={
            "event_id": event["id"],
            "name": "Member General",
            "price_cents": 1500,
            "quantity_total": 1,
        },
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["data"]["id"]

    async def public_spots() -> tuple[int, int]:
        listed = await client.get(f"/v1/events/{event['slug']}")
        assert listed.status_code == 200, listed.text
        body = listed.json()["data"]
        tickets = body["ticket_types"]
        assert len(tickets) == 1
        return body["spots_remaining"], tickets[0]["spots_remaining"]

    before_jobs = await _confirmation_job_count()

    without_ticket = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "open-member@example.com", "name": "Open"},
    )
    assert without_ticket.status_code == 201, without_ticket.text
    assert without_ticket.json()["data"]["status"] == "confirmed"
    assert without_ticket.json()["data"]["ticket_type_id"] is None
    assert await public_spots() == (4, 1)

    key = str(uuid4())
    ticket_body = {
        "email": "ticket-member@example.com",
        "name": "Ticket",
        "ticket_type_id": ticket_id,
    }
    with_ticket = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=ticket_body,
    )
    assert with_ticket.status_code == 201, with_ticket.text
    assert with_ticket.json()["data"]["status"] == "confirmed"
    assert with_ticket.json()["data"]["ticket_type_id"] == ticket_id
    assert await public_spots() == (3, 0)
    assert await _confirmation_job_count() == before_jobs + 2

    replay = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=ticket_body,
    )
    assert replay.status_code == 201
    assert replay.json() == with_ticket.json()
    assert await _confirmation_job_count() == before_jobs + 2

    sold_out = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "email": "second-ticket@example.com",
            "name": "Second",
            "ticket_type_id": ticket_id,
        },
    )
    assert sold_out.status_code == 409
    assert sold_out.json()["error"]["code"] == "CAPACITY_EXCEEDED"
    assert await public_spots() == (3, 0)
    assert await _confirmation_job_count() == before_jobs + 2

    still_open = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "another-open@example.com", "name": "Another"},
    )
    assert still_open.status_code == 201, still_open.text
    assert still_open.json()["data"]["status"] == "confirmed"
    assert still_open.json()["data"]["ticket_type_id"] is None
    assert await public_spots() == (2, 0)
    assert await _confirmation_job_count() == before_jobs + 3


async def test_members_offer_badge_stays_until_the_kind_changes(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(
        client,
        headers,
        title="Badge Shore",
        kind="members_offer",
        membership_offer=False,
    )
    assert event["membership_offer"] is True

    cleared = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={"membership_offer": False},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["data"]["kind"] == "members_offer"
    assert cleared.json()["data"]["membership_offer"] is True

    changed = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={"kind": "free_rsvp", "membership_offer": False},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"]["kind"] == "free_rsvp"
    assert changed.json()["data"]["membership_offer"] is False


async def test_event_update_rejects_an_end_before_the_start(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Window Shore")
    starts_at = datetime.fromisoformat(str(event["starts_at"]))

    too_early = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={
            "ends_at": (starts_at - timedelta(hours=1)).isoformat(),
            "summary": "Should not stick",
        },
    )
    assert too_early.status_code == 422
    assert too_early.json()["error"]["code"] == "VALIDATION_ERROR"
    assert too_early.json()["error"]["message"] == "ends_at must be on or after starts_at"
    assert too_early.json()["error"]["details"] == [
        {"field": "ends_at", "issue": "before starts_at"}
    ]

    kept = await client.get(f"/v1/admin/events/{event['id']}", headers=headers)
    assert kept.status_code == 200
    assert kept.json()["data"]["summary"] == "A dawn session on the shore."
    assert kept.json()["data"]["ends_at"] is None

    same_end = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={"ends_at": starts_at.isoformat()},
    )
    assert same_end.status_code == 200, same_end.text
    assert datetime.fromisoformat(same_end.json()["data"]["ends_at"]) == starts_at


async def test_zero_quantity_ticket_rejects_registration(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Closed Tier", kind="paid_ticket")
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    ticket = await client.post(
        "/v1/admin/ticket-types",
        headers=headers,
        json={
            "event_id": event["id"],
            "name": "Closed",
            "price_cents": 1800,
            "quantity_total": 0,
        },
    )
    assert ticket.status_code == 201, ticket.text
    assert ticket.json()["data"]["spots_remaining"] == 0
    ticket_id = ticket.json()["data"]["id"]

    public = await client.get("/v1/events/closed-tier")
    assert public.status_code == 200
    assert public.json()["data"]["ticket_types"][0]["spots_remaining"] == 0

    blocked = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "closed@example.com", "name": "Closed", "ticket_type_id": ticket_id},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CAPACITY_EXCEEDED"
    listed = await client.get(f"/v1/admin/events/{event['id']}/registrations", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"] == []


async def test_raising_capacity_reopens_registration_and_clearing_it_is_unlimited(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Raise Shore", capacity=1)
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    first = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "one@example.com", "name": "One", "source": "app"},
    )
    assert first.status_code == 201, first.text
    assert first.json()["data"]["source"] == "app"
    assert first.json()["data"]["status"] == "confirmed"

    blocked = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "two@example.com", "name": "Two"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "CAPACITY_EXCEEDED"

    raised = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={"capacity": 2},
    )
    assert raised.status_code == 200, raised.text
    assert raised.json()["data"]["spots_remaining"] == 1

    second = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "two@example.com", "name": "Two"},
    )
    assert second.status_code == 201, second.text

    unlimited = await client.patch(
        f"/v1/admin/events/{event['id']}",
        headers=headers,
        json={"capacity": None},
    )
    assert unlimited.status_code == 200, unlimited.text
    public = await client.get("/v1/events/raise-shore")
    assert public.status_code == 200
    assert public.json()["data"]["capacity"] is None
    assert public.json()["data"]["spots_remaining"] is None

    third = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "three@example.com", "name": "Three"},
    )
    assert third.status_code == 201, third.text


async def test_idempotent_replay_survives_event_delete(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await _operator(client, db_session)
    event = await _event(client, headers, title="Replay Delete")
    published = await client.post(f"/v1/admin/events/{event['id']}/publish", headers=headers)
    assert published.status_code == 200

    key = str(uuid4())
    body = {"email": "replay@example.com", "name": "Replay"}
    created = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert created.status_code == 201, created.text

    deleted = await client.delete(f"/v1/admin/events/{event['id']}", headers=headers)
    assert deleted.status_code == 204

    replay = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": key},
        json=body,
    )
    assert replay.status_code == 201
    assert replay.json() == created.json()

    missing = await client.post(
        f"/v1/events/{event['id']}/registrations",
        headers={"Idempotency-Key": str(uuid4())},
        json={"email": "later@example.com", "name": "Later"},
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


async def test_concurrent_duplicate_email_keeps_one_registration(
    committed_client: AsyncClient,
) -> None:
    from wellness_api.modules.identity.service import upsert_operator
    from wellness_api.shared.db import get_sessionmaker

    async with get_sessionmaker()() as session:
        await upsert_operator(
            session,
            email="dup-email@example.com",
            password="operator-password",
            name="Dup",
        )
        await session.commit()

    headers = await login(committed_client, "dup-email@example.com", "operator-password")
    event = await _event(committed_client, headers, title="Same Guest Cove")
    published = await committed_client.post(
        f"/v1/admin/events/{event['id']}/publish",
        headers=headers,
    )
    assert published.status_code == 200

    async def register() -> int:
        response = await committed_client.post(
            f"/v1/events/{event['id']}/registrations",
            headers={"Idempotency-Key": str(uuid4())},
            json={"email": "same@example.com", "name": "Same"},
        )
        return response.status_code

    statuses = await asyncio.gather(register(), register())
    assert sorted(statuses) == [201, 409]

    listed = await committed_client.get(
        f"/v1/admin/events/{event['id']}/registrations",
        headers=headers,
    )
    assert listed.status_code == 200
    assert [item["email"] for item in listed.json()["data"]] == ["same@example.com"]
