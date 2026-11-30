from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import add_user, login


async def test_directory_filters_and_hides_drafts(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session, email="ops@example.com", password="operator-password", roles=["operator"]
    )
    headers = await login(client, "ops@example.com", "operator-password")

    practice = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Yoga", "kind": "practice"},
    )
    assert practice.status_code == 201, practice.text
    business = await client.post(
        "/v1/admin/categories",
        headers=headers,
        json={"name": "Cafe", "kind": "business"},
    )
    assert business.status_code == 201, business.text

    practitioner = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json={
            "kind": "practitioner",
            "name": "Niamh Byrne",
            "summary": "Breathwork on the south beach.",
            "description": "Sessions by appointment.",
            "locality": "Greystones",
            "featured": True,
            "category_ids": [practice.json()["data"]["id"]],
        },
    )
    assert practitioner.status_code == 201, practitioner.text
    cafe = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json={
            "kind": "business",
            "name": "Harbour Cafe",
            "summary": "Coffee after a swim.",
            "description": "Open daily.",
            "locality": "Greystones",
            "category_ids": [business.json()["data"]["id"]],
        },
    )
    assert cafe.status_code == 201, cafe.text
    draft = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json={
            "kind": "practitioner",
            "name": "Hidden Guide",
            "summary": "Not published.",
            "description": "Draft only.",
            "locality": "Greystones",
            "category_ids": [practice.json()["data"]["id"]],
        },
    )
    assert draft.status_code == 201

    published_practitioner = await client.post(
        f"/v1/admin/listings/{practitioner.json()['data']['id']}/publish",
        headers=headers,
    )
    assert published_practitioner.status_code == 200
    await client.post(f"/v1/admin/listings/{cafe.json()['data']['id']}/publish", headers=headers)

    public = await client.get("/v1/listings", params={"kind": "practitioner", "category": "yoga"})
    assert public.status_code == 200
    names = [item["name"] for item in public.json()["data"]]
    assert names == ["Niamh Byrne"]

    detail = await client.get("/v1/listings/niamh-byrne")
    assert detail.status_code == 200
    assert detail.json()["data"]["categories"][0]["slug"] == "yoga"
    hidden = await client.get("/v1/listings/hidden-guide")
    assert hidden.status_code == 404

    categories = await client.get("/v1/categories", params={"kind": "practice"})
    assert [item["slug"] for item in categories.json()["data"]] == ["yoga"]


async def test_listing_email_is_normalized(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await add_user(
        db_session, email="ops@example.com", password="operator-password", roles=["operator"]
    )
    headers = await login(client, "ops@example.com", "operator-password")
    created = await client.post(
        "/v1/admin/listings",
        headers=headers,
        json={
            "kind": "business",
            "name": "Harbour Cafe",
            "summary": "Coffee after a swim.",
            "description": "Open daily.",
            "locality": "Greystones",
            "email": "  Owner@Example.com ",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["data"]["email"] == "owner@example.com"

    patched = await client.patch(
        f"/v1/admin/listings/{created.json()['data']['id']}",
        headers=headers,
        json={"email": "  Desk@Example.com "},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["email"] == "desk@example.com"
