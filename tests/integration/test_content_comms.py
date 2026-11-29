from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, login
from wellness_api.modules.communications.models import NewsletterSubscription
from wellness_api.shared.db import get_engine
from wellness_api.shared.pagination import encode_cursor


async def test_published_content_only_and_article_cursor(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session, email="ops@example.com", password="operator-password", roles=["operator"]
    )
    headers = await login(client, "ops@example.com", "operator-password")
    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/logo.png", "alt": "Logo"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]

    first = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Winter Swimming",
            "excerpt": "Cold water notes.",
            "body": "Start slow.",
            "author_name": "Editor",
            "tags": ["sea"],
        },
    )
    second = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Cliff Walk",
            "excerpt": "A path south.",
            "body": "Wear boots.",
            "author_name": "Editor",
            "tags": ["walk"],
        },
    )
    assert first.status_code == 201 and second.status_code == 201
    for article in (first, second):
        published = await client.post(
            f"/v1/admin/articles/{article.json()['data']['id']}/publish",
            headers=headers,
        )
        assert published.status_code == 200
        assert published.json()["data"]["published_at"] is not None

    draft = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Unpublished Note",
            "excerpt": "Hidden.",
            "body": "Hidden.",
            "author_name": "Editor",
        },
    )
    assert draft.status_code == 201

    page = await client.get("/v1/articles", params={"limit": 1, "tag": "sea"})
    assert page.status_code == 200
    body = page.json()
    assert len(body["data"]) == 1
    assert body["data"][0]["slug"] == "winter-swimming"
    assert body["meta"]["has_more"] is False

    partner = await client.post(
        "/v1/admin/partners",
        headers=headers,
        json={"name": "Local Roasters", "logo_media_id": media_id, "sort_order": 1},
    )
    assert partner.status_code == 201, partner.text
    assert (await client.get("/v1/partners")).json()["data"] == []
    await client.post(f"/v1/admin/partners/{partner.json()['data']['id']}/publish", headers=headers)
    partners = await client.get("/v1/partners")
    assert [item["name"] for item in partners.json()["data"]] == ["Local Roasters"]

    plan = await client.post(
        "/v1/admin/plans",
        headers=headers,
        json={
            "code": "wellness_pass",
            "name": "Wellness Pass",
            "price_cents": 12000,
            "benefit_copy": ["Member rates"],
            "entitlements": [{"code": "member_rates", "description": "Member pricing"}],
        },
    )
    assert plan.status_code == 201, plan.text
    assert (await client.get("/v1/plans")).json()["data"] == []
    await client.post(f"/v1/admin/plans/{plan.json()['data']['id']}/publish", headers=headers)
    plans = await client.get("/v1/plans")
    assert plans.json()["data"][0]["code"] == "wellness_pass"
    assert plans.json()["data"][0]["entitlements"][0]["code"] == "member_rates"


async def test_newsletter_upsert_and_enquiry(client: AsyncClient, db_session: AsyncSession) -> None:
    first = await client.post("/v1/newsletter", json={"email": "Reader@Example.com"})
    second = await client.post("/v1/newsletter", json={"email": "reader@example.com"})
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["data"]["subscribed"] is True
    rows = list(await db_session.scalars(select(NewsletterSubscription)))
    assert len(rows) == 1
    rows[0].unsubscribed_at = rows[0].created_at
    await db_session.commit()
    third = await client.post("/v1/newsletter", json={"email": "reader@example.com"})
    assert third.status_code == 201
    await db_session.refresh(rows[0])
    assert rows[0].unsubscribed_at is None

    engine = get_engine()
    async with engine.connect() as connection:
        before = await connection.scalar(
            text(
                "SELECT count(*) FROM procrastinate_jobs "
                "WHERE task_name = 'send_enquiry_notification'"
            )
        )
    enquiry = await client.post(
        "/v1/enquiries",
        json={
            "name": "Aoife",
            "email": "aoife@example.com",
            "topic": "experience",
            "body": "Can I join the Friday swim?",
        },
    )
    assert enquiry.status_code == 201, enquiry.text
    assert enquiry.json()["data"]["id"]
    async with engine.connect() as connection:
        after = await connection.scalar(
            text(
                "SELECT count(*) FROM procrastinate_jobs "
                "WHERE task_name = 'send_enquiry_notification'"
            )
        )
    assert int(after or 0) == int(before or 0) + 1


async def test_article_and_enquiry_cursors_reject_bad_fields(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session,
        email="cursor-ops@example.com",
        password="operator-password",
        roles=["operator"],
    )
    headers = await login(client, "cursor-ops@example.com", "operator-password")

    articles = await client.get(
        "/v1/articles",
        params={"cursor": encode_cursor({"published_at": 1, "id": str(uuid4())})},
    )
    assert articles.status_code == 422
    assert articles.json()["error"]["code"] == "VALIDATION_ERROR"
    assert articles.json()["error"]["details"] == [{"field": "published_at", "issue": "malformed"}]

    naive = await client.get(
        "/v1/articles",
        params={
            "cursor": encode_cursor({"published_at": "2026-01-01T00:00:00", "id": str(uuid4())})
        },
    )
    assert naive.status_code == 422
    assert naive.json()["error"]["details"] == [{"field": "published_at", "issue": "malformed"}]

    admin_articles = await client.get(
        "/v1/admin/articles",
        headers=headers,
        params={"cursor": encode_cursor({"created_at": "not-a-date", "id": str(uuid4())})},
    )
    assert admin_articles.status_code == 422
    assert admin_articles.json()["error"]["details"] == [
        {"field": "created_at", "issue": "malformed"}
    ]

    enquiries = await client.get(
        "/v1/admin/enquiries",
        headers=headers,
        params={"cursor": encode_cursor({"created_at": None, "id": str(uuid4())})},
    )
    assert enquiries.status_code == 422
    assert enquiries.json()["error"]["details"] == [{"field": "created_at", "issue": "malformed"}]
