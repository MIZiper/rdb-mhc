from __future__ import annotations

from tc.auth.permissions import (
    ROLE_CREATE,
    ROLE_EDIT_ANY,
    ROLE_READ_ALL,
    ROLE_REVIEW,
)
from tc.settings import settings

from conftest import clear_auth, use_anonymous, use_user

META_KEYS = {
    "id",
    "title",
    "description",
    "updated_at",
    "tag_ids",
    "creator_name",
    "creator_sub",
    "status",
    "visibility",
}
STATE_KEYS = {
    "id",
    "title",
    "description",
    "status",
    "updated_at",
    "tag_ids",
}


def _create_item(client, title: str = "Item", **overrides) -> dict:
    payload = {
        "title": title,
        "description": f"{title} description",
        "tag_ids": [],
        "visibility": "public",
        **overrides,
    }
    response = client.post("/api/nodes/", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_core_config_and_core_only_routes(isolated_core) -> None:
    client = isolated_core
    use_anonymous(client)

    config = client.get("/api/config").json()
    assert config["auth_disabled"] is False
    assert config["tags"] == {"mode": "local", "hierarchy": True}
    assert "profile" not in config
    assert "extensions" not in config
    assert "user_roles" not in config

    for method, path in (
        ("get", "/api/types"),
        ("get", "/api/files"),
        ("post", "/api/nodes/query"),
        ("post", "/api/nodes/aggregate"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code == 404, (method, path, response.status_code)

    use_user(client, "alice", [ROLE_CREATE])
    item = _create_item(client, "Core item")
    meta = client.get(f"/api/nodes/{item['id']}/meta")
    assert meta.status_code == 200
    meta_body = meta.json()
    assert set(meta_body) == META_KEYS
    assert "data_type" not in meta_body
    assert "source_system" not in meta_body
    assert "frozen" not in meta_body
    assert "source_item" not in meta_body
    assert "fields" not in meta_body

    state = client.get(f"/api/nodes/{item['id']}/state")
    assert state.status_code == 200
    assert set(state.json()) == STATE_KEYS


def test_core_visibility_rules(isolated_core) -> None:
    client = isolated_core
    use_user(client, "alice", [ROLE_CREATE])
    public = _create_item(client, "Public")
    secret = _create_item(client, "Secret", visibility="confidential")

    use_anonymous(client)
    listing = client.get("/api/nodes/?page_size=100").json()
    assert listing["total"] == 1
    assert [item["id"] for item in listing["items"]] == [public["id"]]
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 404

    use_user(client, "bob", [])
    listing = client.get("/api/nodes/?page_size=100").json()
    assert listing["total"] == 1
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 404

    use_user(client, "bob", ["nodes:visibility:confidential"])
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 200
    listing = client.get("/api/nodes/?page_size=100").json()
    assert {item["id"] for item in listing["items"]} == {public["id"], secret["id"]}

    use_user(client, "alice", [])
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 200
    assert {item["id"] for item in client.get("/api/nodes/?page_size=100").json()["items"]} == {
        public["id"],
        secret["id"],
    }

    use_user(client, "carol", [ROLE_READ_ALL])
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 200
    assert client.get("/api/nodes/?page_size=100").json()["total"] == 2


def test_core_permissions_and_review_state_machine(isolated_core) -> None:
    client = isolated_core

    use_user(client, "nobody", [])
    assert (
        client.post(
            "/api/nodes/",
            json={"title": "Denied", "description": "", "visibility": "public"},
        ).status_code
        == 403
    )

    use_user(client, "alice", [ROLE_CREATE])
    item = _create_item(client, "Draft")
    node_id = item["id"]
    assert item["status"] == "draft"
    assert item["creator_sub"] == "alice"

    # Creator can edit a draft.
    edited = client.patch(f"/api/nodes/{node_id}/meta", json={"title": "Edited"})
    assert edited.status_code == 200
    assert edited.json()["title"] == "Edited"

    # A different user without edit_any cannot edit.
    use_user(client, "bob", [])
    assert (
        client.patch(f"/api/nodes/{node_id}/meta", json={"title": "Nope"}).status_code
        == 403
    )

    # edit_any can edit another user's draft.
    use_user(client, "bob", [ROLE_EDIT_ANY])
    assert (
        client.patch(f"/api/nodes/{node_id}/meta", json={"description": "by bob"}).status_code
        == 200
    )

    # Creator submits; direct publish is rejected.
    use_user(client, "alice", [ROLE_CREATE])
    assert (
        client.patch(f"/api/nodes/{node_id}/state", json={"status": "published"}).status_code
        == 403
    )
    submitted = client.patch(
        f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "pending_review"

    # Pending nodes are read-only for their creator.
    assert (
        client.patch(f"/api/nodes/{node_id}/meta", json={"title": "Blocked"}).status_code
        == 409
    )
    assert (
        client.patch(f"/api/nodes/{node_id}/state", json={"status": "published"}).status_code
        == 403
    )

    # Reviewer can publish; published cannot return to draft.
    use_user(client, "reviewer", [ROLE_REVIEW])
    published = client.patch(
        f"/api/nodes/{node_id}/state", json={"status": "published"}
    )
    assert published.status_code == 200
    assert published.json()["status"] == "published"
    assert (
        client.patch(f"/api/nodes/{node_id}/state", json={"status": "draft"}).status_code
        == 403
    )

    # Reviewer can return pending_review to draft and archive.
    use_user(client, "alice", [ROLE_CREATE])
    second = _create_item(client, "Second")
    assert (
        client.patch(
            f"/api/nodes/{second['id']}/state", json={"status": "pending_review"}
        ).status_code
        == 200
    )
    use_user(client, "reviewer", [ROLE_REVIEW])
    back = client.patch(f"/api/nodes/{second['id']}/state", json={"status": "draft"})
    assert back.status_code == 200
    assert back.json()["status"] == "draft"
    use_user(client, "alice", [ROLE_CREATE])
    assert (
        client.patch(
            f"/api/nodes/{second['id']}/status", json={"status": "pending_review"}
        ).status_code
        == 200
    )
    use_user(client, "reviewer", [ROLE_REVIEW])
    archived = client.patch(
        f"/api/nodes/{second['id']}/status", json={"status": "archived"}
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"


def test_core_tag_catalog_and_tag_filtering(isolated_core) -> None:
    client = isolated_core
    use_user(client, "alice", [ROLE_EDIT_ANY])

    category = client.post("/api/tags/categories", json={"name": "Materials"})
    assert category.status_code == 200, category.text
    category_id = category.json()["id"]
    assert category.json()["ref"].startswith("local:category:")

    parent = client.post(
        "/api/tags",
        json={"name": "Metal", "category_id": category_id, "exposed": True},
    )
    assert parent.status_code == 200, parent.text
    parent_id = parent.json()["id"]

    child = client.post(
        "/api/tags",
        json={
            "name": "Steel",
            "category_id": category_id,
            "parent_id": parent_id,
            "exposed": True,
        },
    )
    assert child.status_code == 200, child.text
    child_id = child.json()["id"]

    assert client.get("/api/tags/categories").json()[0]["name"] == "Materials"
    with_parent = client.get(
        "/api/tags/with-parent", params={"category_id": category_id}
    ).json()
    assert {tag["id"] for tag in with_parent} == {parent_id, child_id}

    exposed = client.get("/api/tags/exposed").json()
    assert {tag["id"] for tag in exposed} == {parent_id, child_id}

    expanded = client.post("/api/tags/expand", json=[parent_id]).json()
    assert set(expanded) == {parent_id, child_id}

    renamed = client.patch(f"/api/tags/{child_id}", json={"name": "Stainless"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Stainless"

    cycle = client.patch(f"/api/tags/{parent_id}", json={"parent_id": child_id})
    assert cycle.status_code == 400

    use_user(client, "alice", [ROLE_CREATE])
    tagged = _create_item(client, "Tagged item", tag_ids=[child_id])
    assert tagged["tag_ids"] == [child_id]

    by_tags = client.post(
        "/api/nodes/by-tags",
        params={"mode": "ancestors"},
        json=[parent_id],
    )
    assert by_tags.status_code == 200, by_tags.text
    assert [item["id"] for item in by_tags.json()["items"]] == [tagged["id"]]

    use_user(client, "alice", [ROLE_EDIT_ANY])
    assert client.delete(f"/api/tags/categories/{category_id}").status_code == 409
    assert client.delete(f"/api/tags/{child_id}").status_code == 200
    assert client.delete(f"/api/tags/{parent_id}").status_code == 200
    assert client.delete(f"/api/tags/categories/{category_id}").status_code == 200
    assert client.get("/api/tags/categories").json() == []


def test_core_dev_auth_mode(isolated_core) -> None:
    client = isolated_core
    clear_auth(client)
    previous = settings.auth_disabled
    object.__setattr__(settings, "auth_disabled", True)
    try:
        config = client.get("/api/config").json()
        assert config["auth_disabled"] is True
        assert config["user_sub"] == "dev"
        assert config["user_name"] == "Developer"
        assert set(config["user_roles"]) >= {
            ROLE_CREATE,
            ROLE_READ_ALL,
            ROLE_EDIT_ANY,
            ROLE_REVIEW,
        }

        created = client.post(
            "/api/nodes/",
            json={
                "title": "Dev item",
                "description": "created in dev mode",
                "visibility": "public",
            },
        )
        assert created.status_code == 200, created.text
        node_id = created.json()["id"]
        assert created.json()["creator_sub"] == "dev"

        assert (
            client.patch(
                f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
            ).status_code
            == 200
        )
        published = client.patch(
            f"/api/nodes/{node_id}/state", json={"status": "published"}
        )
        assert published.status_code == 200
        assert published.json()["status"] == "published"
    finally:
        object.__setattr__(settings, "auth_disabled", previous)
        clear_auth(client)
