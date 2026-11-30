from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import operator_headers


async def test_media_article_and_partner_admin_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session)

    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/one.png", "alt": "One", "kind": "image"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]

    second_media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/two.png", "alt": "Two"},
    )
    assert second_media.status_code == 201
    second_id = second_media.json()["data"]["id"]

    media_page = await client.get("/v1/admin/media-assets", headers=headers, params={"limit": 1})
    assert media_page.status_code == 200
    assert media_page.json()["meta"]["has_more"] is True
    media_cursor = media_page.json()["meta"]["next_cursor"]
    media_page_two = await client.get(
        "/v1/admin/media-assets",
        headers=headers,
        params={"cursor": media_cursor, "limit": 10},
    )
    assert media_page_two.status_code == 200
    assert all(
        item["id"] != media_page.json()["data"][0]["id"] for item in media_page_two.json()["data"]
    )

    fetched_media = await client.get(f"/v1/admin/media-assets/{media_id}", headers=headers)
    assert fetched_media.status_code == 200
    patched_media = await client.patch(
        f"/v1/admin/media-assets/{media_id}",
        headers=headers,
        json={"alt": "Updated one", "width": 640},
    )
    assert patched_media.status_code == 200
    assert patched_media.json()["data"]["alt"] == "Updated one"
    assert patched_media.json()["data"]["width"] == 640

    article = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Harbour Light",
            "excerpt": "Evening notes.",
            "body": "Walk the pier.",
            "author_name": "Editor",
            "tags": ["harbour"],
            "cover_media_id": media_id,
            "seo_title": "Harbour",
            "seo_description": "Pier walk.",
        },
    )
    assert article.status_code == 201, article.text
    article_id = article.json()["data"]["id"]
    assert article.json()["data"]["cover_image"]["id"] == media_id

    second_article = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Morning Tide",
            "excerpt": "Early swim.",
            "body": "Go slow.",
            "author_name": "Editor",
            "tags": ["swim"],
        },
    )
    assert second_article.status_code == 201

    admin_articles = await client.get("/v1/admin/articles", headers=headers, params={"limit": 1})
    assert admin_articles.status_code == 200
    assert admin_articles.json()["meta"]["has_more"] is True
    article_cursor = admin_articles.json()["meta"]["next_cursor"]
    article_page_two = await client.get(
        "/v1/admin/articles",
        headers=headers,
        params={"cursor": article_cursor, "limit": 10},
    )
    assert article_page_two.status_code == 200

    fetched_article = await client.get(f"/v1/admin/articles/{article_id}", headers=headers)
    assert fetched_article.status_code == 200

    updated_article = await client.patch(
        f"/v1/admin/articles/{article_id}",
        headers=headers,
        json={
            "excerpt": "Updated excerpt.",
            "tags": ["harbour", "evening"],
            "slug": "harbour-light-walk",
        },
    )
    assert updated_article.status_code == 200
    assert updated_article.json()["data"]["excerpt"] == "Updated excerpt."
    assert updated_article.json()["data"]["slug"] == "harbour-light-walk"
    assert updated_article.json()["data"]["tags"] == ["harbour", "evening"]

    published = await client.post(f"/v1/admin/articles/{article_id}/publish", headers=headers)
    assert published.status_code == 200
    public = await client.get("/v1/articles/harbour-light-walk")
    assert public.status_code == 200
    assert public.json()["data"]["cover_image"]["alt"] == "Updated one"

    unpublished = await client.post(f"/v1/admin/articles/{article_id}/unpublish", headers=headers)
    assert unpublished.status_code == 200
    assert (await client.get("/v1/articles/harbour-light-walk")).status_code == 404

    partner = await client.post(
        "/v1/admin/partners",
        headers=headers,
        json={
            "name": "Sea Supply",
            "logo_media_id": second_id,
            "sort_order": 2,
            "url": "https://sea.example",
        },
    )
    assert partner.status_code == 201, partner.text
    partner_id = partner.json()["data"]["id"]

    partners = await client.get("/v1/admin/partners", headers=headers)
    assert partners.status_code == 200
    assert any(item["id"] == partner_id for item in partners.json()["data"])

    fetched_partner = await client.get(f"/v1/admin/partners/{partner_id}", headers=headers)
    assert fetched_partner.status_code == 200

    updated_partner = await client.patch(
        f"/v1/admin/partners/{partner_id}",
        headers=headers,
        json={"name": "Sea Supply Co", "sort_order": 1},
    )
    assert updated_partner.status_code == 200
    assert updated_partner.json()["data"]["name"] == "Sea Supply Co"

    published_partner = await client.post(
        f"/v1/admin/partners/{partner_id}/publish",
        headers=headers,
    )
    assert published_partner.status_code == 200
    assert any(
        item["name"] == "Sea Supply Co"
        for item in (await client.get("/v1/partners")).json()["data"]
    )

    unpublished_partner = await client.post(
        f"/v1/admin/partners/{partner_id}/unpublish",
        headers=headers,
    )
    assert unpublished_partner.status_code == 200
    assert (await client.get("/v1/partners")).json()["data"] == []

    second_article_id = second_article.json()["data"]["id"]
    for path_suffix in (
        f"/v1/admin/partners/{partner_id}",
        f"/v1/admin/articles/{article_id}",
        f"/v1/admin/articles/{second_article_id}",
        f"/v1/admin/media-assets/{media_id}",
        f"/v1/admin/media-assets/{second_id}",
    ):
        deleted = await client.delete(path_suffix, headers=headers)
        assert deleted.status_code == 204


async def test_deleting_article_cover_media_clears_the_cover(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="covers@example.com")
    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/cover.png", "alt": "Cover"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]

    article = await client.post(
        "/v1/admin/articles",
        headers=headers,
        json={
            "title": "Pier Notes",
            "excerpt": "Evening.",
            "body": "Walk south.",
            "author_name": "Editor",
            "cover_media_id": media_id,
        },
    )
    assert article.status_code == 201, article.text
    article_id = article.json()["data"]["id"]
    assert article.json()["data"]["cover_media_id"] == media_id

    deleted = await client.delete(f"/v1/admin/media-assets/{media_id}", headers=headers)
    assert deleted.status_code == 204

    # ON DELETE SET NULL runs in the database. Drop the cached cover id so this
    # read matches the next request.
    db_session.expire_all()
    fetched = await client.get(f"/v1/admin/articles/{article_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["title"] == "Pier Notes"
    assert fetched.json()["data"]["cover_media_id"] is None
    assert fetched.json()["data"]["cover_image"] is None
