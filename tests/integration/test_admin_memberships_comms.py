from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, operator_headers
from wellness_api.modules.communications.models import NewsletterSubscription
from wellness_api.modules.identity.models import User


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


async def test_contact_export_omits_opt_outs(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="export@example.com")
    private = await add_user(
        db_session,
        email="private@example.com",
        password="member-password",
        roles=["member"],
    )
    private.marketing_opt_in = False
    private.name = "Private Person"
    member = await add_user(
        db_session,
        email="member@example.com",
        password="member-password",
        roles=["member"],
    )
    member.marketing_opt_in = True
    member.name = "Member One"
    await db_session.commit()

    for email in ("left@example.com", "member@example.com", "news@example.com"):
        subscribed = await client.post("/v1/newsletter", json={"email": email})
        assert subscribed.status_code == 201, subscribed.text

    left = await db_session.scalar(
        select(NewsletterSubscription).where(NewsletterSubscription.email == "left@example.com")
    )
    member_list = await db_session.scalar(
        select(NewsletterSubscription).where(NewsletterSubscription.email == "member@example.com")
    )
    assert left is not None and member_list is not None
    left.unsubscribed_at = left.created_at
    member_list.unsubscribed_at = member_list.created_at
    await db_session.commit()

    exported = await client.get("/v1/admin/exports/contacts", headers=headers)
    assert exported.status_code == 200
    by_email = {item["email"]: item for item in exported.json()["data"]}
    assert "private@example.com" not in by_email
    assert "left@example.com" not in by_email
    assert by_email["member@example.com"]["source"] == "user"
    assert by_email["member@example.com"]["name"] == "Member One"
    assert by_email["member@example.com"]["marketing_opt_in"] is True
    assert by_email["news@example.com"]["source"] == "newsletter"
    assert by_email["news@example.com"]["marketing_opt_in"] is True

    csv_export = await client.get(
        "/v1/admin/exports/contacts",
        headers=headers,
        params={"format": "csv"},
    )
    assert csv_export.status_code == 200
    csv_body = csv_export.text
    assert "private@example.com" not in csv_body
    assert "left@example.com" not in csv_body
    assert "member@example.com" in csv_body
    assert "news@example.com" in csv_body
