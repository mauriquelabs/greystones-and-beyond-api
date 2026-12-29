from __future__ import annotations

from datetime import UTC, datetime, timedelta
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


async def test_listing_rejects_an_unknown_cover_without_saving(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="listing-cover@example.com")
    missing = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(name="Missing Cover", cover_media_id=str(uuid4())),
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
    assert missing.json()["error"]["message"] == "Media asset not found"
    listed = await client.get("/v1/admin/listings", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["data"] == []

    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/kept-cover.jpg", "alt": "Kept"},
    )
    assert media.status_code == 201, media.text
    media_id = media.json()["data"]["id"]
    created = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(name="Kept Guide", cover_media_id=media_id),
    )
    assert created.status_code == 201, created.text
    listing_id = created.json()["data"]["id"]

    bad_update = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"cover_media_id": str(uuid4()), "summary": "Should not stick"},
    )
    assert bad_update.status_code == 404
    assert bad_update.json()["error"]["message"] == "Media asset not found"

    fetched = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["data"]["summary"] == "Walks."
    assert fetched.json()["data"]["cover_media_id"] == media_id


async def test_deleting_listing_media_and_category_keeps_the_listing(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="listing-delete-refs@example.com")
    cover = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/shared-cover.jpg", "alt": "Cover"},
    )
    gallery = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/gallery-only.jpg", "alt": "Gallery"},
    )
    assert cover.status_code == 201 and gallery.status_code == 201
    cover_id = cover.json()["data"]["id"]
    gallery_id = gallery.json()["data"]["id"]

    category = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Sea Swim", "kind": "practice"},
    )
    assert category.status_code == 201, category.text
    category_id = category.json()["data"]["id"]

    listing = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(
            name="Pier Guide",
            cover_media_id=cover_id,
            category_ids=[category_id],
            media_ids=[gallery_id],
        ),
    )
    assert listing.status_code == 201, listing.text
    listing_id = listing.json()["data"]["id"]

    event = await client.post(
        "/v1/admin/events",
        headers=headers,
        json={
            "title": "Covered Swim",
            "summary": "At the cove.",
            "description": "Bring a towel.",
            "starts_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
            "kind": "free_rsvp",
            "membership_offer": False,
            "cover_media_id": cover_id,
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["data"]["id"]
    assert event.json()["data"]["cover_media_id"] == cover_id

    deleted_gallery = await client.delete(f"/v1/admin/media-assets/{gallery_id}", headers=headers)
    assert deleted_gallery.status_code == 204
    db_session.expire_all()
    after_gallery = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert after_gallery.status_code == 200
    assert after_gallery.json()["data"]["name"] == "Pier Guide"
    assert after_gallery.json()["data"]["media"] == []
    assert after_gallery.json()["data"]["cover_media_id"] == cover_id

    deleted_cover = await client.delete(f"/v1/admin/media-assets/{cover_id}", headers=headers)
    assert deleted_cover.status_code == 204
    db_session.expire_all()
    after_cover = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert after_cover.status_code == 200
    assert after_cover.json()["data"]["cover_media_id"] is None
    assert after_cover.json()["data"]["cover_image"] is None
    covered_event = await client.get(f"/v1/admin/events/{event_id}", headers=headers)
    assert covered_event.status_code == 200
    assert covered_event.json()["data"]["title"] == "Covered Swim"
    assert covered_event.json()["data"]["cover_media_id"] is None
    assert covered_event.json()["data"]["cover_image"] is None

    deleted_category = await client.delete(
        f"/v1/admin/categories/{category_id}",
        headers=headers,
    )
    assert deleted_category.status_code == 204
    db_session.expire_all()
    after_category = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert after_category.status_code == 200
    assert after_category.json()["data"]["name"] == "Pier Guide"
    assert after_category.json()["data"]["categories"] == []


async def test_empty_lists_clear_a_listing_and_republish_keeps_published_at(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="listing-clear@example.com")
    category = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Yoga", "kind": "practice"},
    )
    media = await client.post(
        "/v1/admin/media-assets",
        headers=headers,
        json={"url": "https://cdn.example/yoga.jpg", "alt": "Yoga"},
    )
    assert category.status_code == 201 and media.status_code == 201
    category_id = category.json()["data"]["id"]
    media_id = media.json()["data"]["id"]

    created = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(
            name="Clearable Guide",
            category_ids=[category_id],
            media_ids=[media_id],
        ),
    )
    assert created.status_code == 201, created.text
    listing_id = created.json()["data"]["id"]

    cleared = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"category_ids": [], "media_ids": []},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["data"]["categories"] == []
    assert cleared.json()["data"]["media"] == []

    published = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"status": "published"},
    )
    assert published.status_code == 200, published.text
    assert published.json()["data"]["status"] == "published"
    published_at = published.json()["data"]["published_at"]
    assert published_at is not None
    public = await client.get("/v1/listings/clearable-guide")
    assert public.status_code == 200

    unpublished = await client.post(
        f"/v1/admin/listings/{listing_id}/unpublish",
        headers=headers,
    )
    assert unpublished.status_code == 200
    assert unpublished.json()["data"]["status"] == "draft"
    assert unpublished.json()["data"]["published_at"] == published_at
    assert (await client.get("/v1/listings/clearable-guide")).status_code == 404

    again = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"status": "published"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["data"]["published_at"] == published_at
    assert (await client.get("/v1/listings/clearable-guide")).status_code == 200


async def test_unknown_listing_and_category_ids_are_missing(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers = await operator_headers(client, db_session, email="missing-directory@example.com")
    missing = str(uuid4())

    category = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Keep Practice", "kind": "practice"},
    )
    listing = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json=_listing_body(name="Keep Guide", email="keep@example.com"),
    )
    assert category.status_code == 201, category.text
    assert listing.status_code == 201, listing.text
    category_id = category.json()["data"]["id"]
    listing_id = listing.json()["data"]["id"]

    for path, message in (
        (f"/v1/admin/categories/{missing}", "Category not found"),
        (f"/v1/admin/listings/{missing}", "Listing not found"),
    ):
        response = await client.get(path, headers=headers)
        assert response.status_code == 404, response.text
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert response.json()["error"]["message"] == message

    writes = (
        ("PATCH", f"/v1/admin/categories/{missing}", {"name": "Nope"}),
        ("PATCH", f"/v1/admin/listings/{missing}", {"summary": "Nope"}),
        ("POST", f"/v1/admin/listings/{missing}/publish", None),
        ("POST", f"/v1/admin/listings/{missing}/unpublish", None),
        ("DELETE", f"/v1/admin/categories/{missing}", None),
        ("DELETE", f"/v1/admin/listings/{missing}", None),
    )
    for method, path, payload in writes:
        kwargs: dict[str, object] = {"headers": headers}
        if payload is not None:
            kwargs["json"] = payload
        response = await client.request(method, path, **kwargs)
        assert response.status_code == 404, response.text
        assert response.json()["error"]["code"] == "NOT_FOUND"

    kept_category = await client.get(f"/v1/admin/categories/{category_id}", headers=headers)
    kept_listing = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert kept_category.json()["data"]["name"] == "Keep Practice"
    assert kept_listing.json()["data"]["name"] == "Keep Guide"
    assert kept_listing.json()["data"]["email"] == "keep@example.com"

    cleared = await client.patch(
        f"/v1/admin/listings/{listing_id}",
        headers=headers,
        json={"email": None},
    )
    assert cleared.status_code == 200, cleared.text
    fetched = await client.get(f"/v1/admin/listings/{listing_id}", headers=headers)
    assert fetched.json()["data"]["email"] is None
    assert fetched.json()["data"]["name"] == "Keep Guide"

    admin_listings = await client.get("/v1/admin/listings", headers=headers)
    assert any(item["id"] == listing_id for item in admin_listings.json()["data"])
    assert (await client.get("/v1/listings/keep-guide")).status_code == 404
