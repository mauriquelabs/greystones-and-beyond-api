from __future__ import annotations

from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, operator_headers
from wellness_api.modules.identity.models import User
from wellness_api.modules.memberships.models import Plan


async def test_plan_admin_lifecycle_and_duplicate_code(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session)

    created = await client.post(
        "/v1/admin/plans",
        headers=headers,
        json={
            "code": "coast_pass",
            "name": "Coast Pass",
            "price_cents": 9900,
            "benefit_copy": ["Member rates", "Event offers"],
            "entitlements": [
                {"code": "member_rates", "description": "Member pricing"},
                {"code": "event_offers", "description": "Event discounts"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    plan_id = created.json()["data"]["id"]
    assert created.json()["data"]["status"] == "draft"
    assert len(created.json()["data"]["entitlements"]) == 2

    duplicate = await client.post(
        "/v1/admin/plans",
        headers=headers,
        json={"code": "coast_pass", "name": "Other", "price_cents": 100},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CONFLICT"

    listed = await client.get("/v1/admin/plans", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == plan_id for item in listed.json()["data"])
    assert (await client.get("/v1/plans")).json()["data"] == []

    fetched = await client.get(f"/v1/admin/plans/{plan_id}", headers=headers)
    assert fetched.status_code == 200

    updated = await client.patch(
        f"/v1/admin/plans/{plan_id}",
        headers=headers,
        json={
            "name": "Coast Pass Plus",
            "price_cents": 10900,
            "benefit_copy": ["Member rates"],
            "entitlements": [{"code": "directory_listing", "description": "Listing boost"}],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Coast Pass Plus"
    assert updated.json()["data"]["price_cents"] == 10900
    assert [item["code"] for item in updated.json()["data"]["entitlements"]] == [
        "directory_listing"
    ]

    published = await client.post(f"/v1/admin/plans/{plan_id}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["data"]["status"] == "published"
    public = await client.get("/v1/plans")
    assert public.json()["data"][0]["code"] == "coast_pass"

    unpublished = await client.post(f"/v1/admin/plans/{plan_id}/unpublish", headers=headers)
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert (await client.get("/v1/plans")).json()["data"] == []

    deleted = await client.delete(f"/v1/admin/plans/{plan_id}", headers=headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/v1/admin/plans/{plan_id}", headers=headers)).status_code == 404


async def test_republishing_a_plan_keeps_published_at(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="plan-republish@example.com")
    created = await client.post(
        "/v1/admin/plans",
        headers=headers,
        json={"code": "harbour_pass", "name": "Harbour Pass", "price_cents": 4500},
    )
    assert created.status_code == 201, created.text
    plan_id = created.json()["data"]["id"]

    published = await client.post(f"/v1/admin/plans/{plan_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    published_at = published.json()["data"]["published_at"]
    assert published_at is not None

    unpublished = await client.post(f"/v1/admin/plans/{plan_id}/unpublish", headers=headers)
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert unpublished.json()["data"]["published_at"] == published_at
    assert (await client.get("/v1/plans")).json()["data"] == []

    again = await client.post(f"/v1/admin/plans/{plan_id}/publish", headers=headers)
    assert again.status_code == 200, again.text
    assert again.json()["data"]["status"] == "published"
    assert again.json()["data"]["published_at"] == published_at
    public = await client.get("/v1/plans")
    assert public.json()["data"][0]["code"] == "harbour_pass"
    assert public.json()["data"][0]["published_at"] == published_at


async def test_unknown_and_archived_plans_stay_off_the_public_catalogue(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="plan-archive@example.com")
    missing = await client.get(f"/v1/admin/plans/{uuid4()}", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "Plan not found"

    created = await client.post(
        "/v1/admin/plans",
        headers=headers,
        json={"code": "retired_pass", "name": "Retired Pass", "price_cents": 2500},
    )
    assert created.status_code == 201, created.text
    plan_id = created.json()["data"]["id"]
    published = await client.post(f"/v1/admin/plans/{plan_id}/publish", headers=headers)
    assert published.status_code == 200, published.text
    published_at = published.json()["data"]["published_at"]
    assert (await client.get("/v1/plans")).json()["data"][0]["code"] == "retired_pass"

    row = await db_session.get(Plan, UUID(plan_id))
    assert row is not None
    row.status = "archived"
    await db_session.commit()

    assert (await client.get("/v1/plans")).json()["data"] == []
    admin = await client.get(f"/v1/admin/plans/{plan_id}", headers=headers)
    assert admin.status_code == 200
    assert admin.json()["data"]["status"] == "archived"
    assert admin.json()["data"]["published_at"] == published_at
    assert admin.json()["data"]["code"] == "retired_pass"


async def test_enquiry_admin_and_contact_export(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="comms@example.com")
    await add_user(
        db_session,
        email="member@example.com",
        password="member-password",
        roles=["member"],
    )
    user = await db_session.scalar(select(User).where(User.email == "member@example.com"))
    assert user is not None
    user.marketing_opt_in = True
    user.name = "Member One"
    user.phone = "01-555-0100"
    await db_session.commit()

    await client.post("/v1/newsletter", json={"email": "news@example.com", "source": "footer"})
    await client.post(
        "/v1/newsletter",
        json={"email": "member@example.com", "source": "popup"},
    )

    first = await client.post(
        "/v1/enquiries",
        json={
            "name": "Aoife",
            "email": "aoife@example.com",
            "topic": "experience",
            "body": "Friday swim?",
        },
    )
    second = await client.post(
        "/v1/enquiries",
        json={
            "name": "Brian",
            "email": "brian@example.com",
            "topic": "business",
            "body": "Partnership?",
            "phone": "01-555-0199",
        },
    )
    assert first.status_code == 201 and second.status_code == 201
    first_id = first.json()["data"]["id"]

    page = await client.get("/v1/admin/enquiries", headers=headers, params={"limit": 1})
    assert page.status_code == 200
    assert len(page.json()["data"]) == 1
    assert page.json()["meta"]["has_more"] is True
    cursor = page.json()["meta"]["next_cursor"]
    page_two = await client.get(
        "/v1/admin/enquiries",
        headers=headers,
        params={"cursor": cursor, "limit": 10},
    )
    assert page_two.status_code == 200
    assert len(page_two.json()["data"]) == 1

    closed = await client.patch(
        f"/v1/admin/enquiries/{first_id}",
        headers=headers,
        json={"status": "closed"},
    )
    assert closed.status_code == 200
    assert closed.json()["data"]["status"] == "closed"

    json_export = await client.get("/v1/admin/exports/contacts", headers=headers)
    assert json_export.status_code == 200
    assert json_export.headers["content-type"].startswith("application/json")
    contacts = json_export.json()["data"]
    by_email = {item["email"]: item for item in contacts}
    assert by_email["member@example.com"]["source"] == "user+newsletter"
    assert by_email["member@example.com"]["name"] == "Member One"
    assert by_email["member@example.com"]["phone"] == "01-555-0100"
    assert by_email["news@example.com"]["source"] == "newsletter"
    assert by_email["news@example.com"]["marketing_opt_in"] is True

    csv_export = await client.get(
        "/v1/admin/exports/contacts",
        headers=headers,
        params={"format": "csv"},
    )
    assert csv_export.status_code == 200
    assert csv_export.headers["content-type"].startswith("text/csv")
    body = csv_export.text
    assert "email,name,phone,source,marketing_opt_in" in body
    assert "member@example.com" in body
    assert "news@example.com" in body
