from __future__ import annotations

from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import operator_headers


async def test_category_and_listing_admin_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session)

    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/cover.jpg", "alt": "Cover", "width": 800, "height": 600},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]
    gallery = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/gallery.jpg", "alt": "Gallery"},
    )
    assert gallery.status_code == 201
    gallery_id = gallery.json()["data"]["id"]

    category = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Pilates", "kind": "practice"},
    )
    assert category.status_code == 201, category.text
    category_id = category.json()["data"]["id"]

    categories = await client.get(
        "/v1/admin/categories", headers=headers, params={"kind": "practice"}
    )
    assert categories.status_code == 200
    assert any(item["id"] == category_id for item in categories.json()["data"])

    fetched_category = await client.get(f"/v1/admin/categories/{category_id}", headers=headers)
    assert fetched_category.status_code == 200

    patched_category = await client.patch(
        f"/v1/admin/categories/{category_id}",
        headers=headers,
        json={"name": "Mat Pilates", "slug": "mat-pilates"},
    )
    assert patched_category.status_code == 200
    assert patched_category.json()["data"]["slug"] == "mat-pilates"

    listing = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json={
            "kind": "practitioner",
            "name": "Coast Studio",
            "summary": "Mat work by the sea.",
            "description": "Small groups.",
            "locality": "Greystones",
            "email": "  Studio@Example.com ",
            "featured": True,
            "cover_media_id": media_id,
            "category_ids": [category_id],
            "media_ids": [gallery_id],
        },
    )
    assert listing.status_code == 201, listing.text
    listing_id = listing.json()["data"]["id"]
    assert listing.json()["data"]["email"] == "studio@example.com"
    assert listing.json()["data"]["cover_image"]["id"] == media_id
    assert [item["id"] for item in listing.json()["data"]["media"]] == [gallery_id]

    admin_list = await client.get("/v1/admin/listings", headers=headers, params={"limit": 1})
    assert admin_list.status_code == 200
    assert len(admin_list.json()["data"]) == 1

    fetched = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["name"] == "Coast Studio"

    updated = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={
            "summary": "Updated summary.",
            "featured": False,
            "email": "hello@example.com",
            "category_ids": [category_id],
            "media_ids": [media_id, gallery_id],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["summary"] == "Updated summary."
    assert updated.json()["data"]["featured"] is False
    assert updated.json()["data"]["email"] == "hello@example.com"
    assert [item["id"] for item in updated.json()["data"]["media"]] == [media_id, gallery_id]

    published = await client.post(f"/v1/admin/listings/{listing_id}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["data"]["status"] == "published"
    assert published.json()["data"]["published_at"] is not None

    public = await client.get("/v1/listings/coast-studio")
    assert public.status_code == 200
    assert public.json()["data"]["categories"][0]["slug"] == "mat-pilates"

    unpublished = await client.post(f"/v1/admin/listings/{listing_id}/unpublish", headers=headers)
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert (await client.get("/v1/listings/coast-studio")).status_code == 404

    deleted_listing = await client.delete(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert deleted_listing.status_code == 204
    assert (
        await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    ).status_code == 404

    deleted_category = await client.delete(f"/v1/admin/categories/{category_id}", headers=headers)
    assert deleted_category.status_code == 204
    assert (
        await client.get(f"/v1/admin/categories/{category_id}", headers=headers)
    ).status_code == 404


def _listing_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": "practitioner",
        "name": "Shore Guide",
        "summary": "Walks.",
        "description": "Boots.",
        "locality": "Greystones",
    }
    body.update(overrides)
    return body


async def test_listing_rejects_unknown_category_and_media_without_saving(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="listing-refs@example.com")
    category = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Yoga", "kind": "practice"},
    )
    assert category.status_code == 201, category.text
    category_id = category.json()["data"]["id"]
    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/gallery.jpg", "alt": "Gallery"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]

    missing_category = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(name="Missing Category", category_ids=[str(uuid4())]),
    )
    assert missing_category.status_code == 404
    assert missing_category.json()["error"]["code"] == "NOT_FOUND"
    assert missing_category.json()["error"]["message"] == "Category not found"

    missing_media = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(
            name="Missing Gallery",
            category_ids=[category_id],
            media_ids=[str(uuid4())],
        ),
    )
    assert missing_media.status_code == 404
    assert missing_media.json()["error"]["message"] == "Media asset not found"

    listed = await client.get("/v1/admin/listings", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"] == []

    created = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(
            name="Kept Guide",
            category_ids=[category_id],
            media_ids=[media_id],
        ),
    )
    assert created.status_code == 201, created.text
    listing_id = created.json()["data"]["id"]

    bad_category = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"name": "Should Not Stick", "category_ids": [str(uuid4())]},
    )
    assert bad_category.status_code == 404
    assert bad_category.json()["error"]["message"] == "Category not found"

    bad_media = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"name": "Should Not Stick", "media_ids": [str(uuid4())]},
    )
    assert bad_media.status_code == 404
    assert bad_media.json()["error"]["message"] == "Media asset not found"

    fetched = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["name"] == "Kept Guide"
    assert [item["id"] for item in fetched.json()["data"]["categories"]] == [category_id]
    assert [item["id"] for item in fetched.json()["data"]["media"]] == [media_id]
