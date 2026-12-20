from __future__ import annotations

import uuid

from metahub.auth.permissions import ROLE_ADMIN, ROLE_EDIT

from conftest import use_mh_user


def _admin(client):
    return use_mh_user(client, "admin", [ROLE_ADMIN])


def _editor(client):
    return use_mh_user(client, "editor", [ROLE_EDIT])


def _create_client(
    client,
    key="pv",
    name="PV",
    host="http://localhost:8030",
    ui_url=None,
):
    res = client.post(
        "/api/clients",
        json={"key": key, "name": name, "host": host, "ui_url": ui_url},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _mock_display(monkeypatch, displays: dict):
    import metahub.api.bindings as bindings_api

    async def fake_fetch(host, node_id, *, authorization=None):
        key = str(node_id)
        if key not in displays:
            raise RuntimeError("node not available")
        value = displays[key]
        if callable(value):
            return value(host, authorization)
        return value

    monkeypatch.setattr(bindings_api, "fetch_node_display", fake_fetch)
    return displays


def _create_category(client, client_id, name="Projects"):
    res = client.post(f"/api/clients/{client_id}/categories", json={"name": name})
    assert res.status_code == 201, res.text
    return res.json()


def _create_tag(client, category_id, name="7kpf", **overrides):
    payload = {"name": name, "exposed": False, "parent_id": None, **overrides}
    res = client.post(f"/api/tags/categories/{category_id}/tags", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_metahub_config_auth_and_permission_matrix(isolated_metahub) -> None:
    client = isolated_metahub

    use_mh_user(client, "reader", [])
    config = client.get("/api/config")
    assert config.status_code == 200
    body = config.json()
    assert body["user_sub"] == "reader"
    assert body["permissions"] == {"can_edit": False, "can_admin": False}
    assert client.get("/api/clients").status_code == 200
    denied = client.post("/api/clients", json={"key": "x", "name": "X"})
    assert denied.status_code == 403

    _editor(client)
    config = client.get("/api/config").json()
    assert config["permissions"] == {"can_edit": True, "can_admin": False}
    assert client.post("/api/clients", json={"key": "x", "name": "X"}).status_code == 403

    _admin(client)
    client_row = _create_client(client)
    category = _create_category(client, client_row["id"])

    _editor(client)
    tag = _create_tag(client, category["id"], "draft-tag")
    updated = client.patch(f"/api/tags/{tag['id']}", json={"exposed": True})
    assert updated.status_code == 200
    assert updated.json()["exposed"] is True
    assert client.delete(f"/api/tags/{tag['id']}").status_code == 403

    _admin(client)
    assert client.delete(f"/api/tags/{tag['id']}").status_code == 200


def test_metahub_catalog_crud_and_validation(isolated_metahub) -> None:
    client = isolated_metahub
    _admin(client)
    c1 = _create_client(client)
    c2 = _create_client(client, key="other", name="Other")

    # Unique client key and normalized host.
    assert c1["host"] == "http://localhost:8030"
    dup = client.post("/api/clients", json={"key": "pv", "name": "Dup"})
    assert dup.status_code == 409

    updated = client.patch(
        f"/api/clients/{c1['id']}",
        json={
            "name": "PV Updated",
            "host": "127.0.0.1:19999",
            "ui_url": "http://localhost:5130/",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "PV Updated"
    assert updated.json()["host"] == "http://127.0.0.1:19999"
    assert updated.json()["ui_url"] == "http://localhost:5130"

    cat = _create_category(client, c1["id"], "Projects")
    other_cat = _create_category(client, c2["id"], "Other Projects")
    assert client.post(
        f"/api/clients/{c1['id']}/categories", json={"name": "projects"}
    ).status_code == 409

    root = _create_tag(client, cat["id"], "Root")
    child = _create_tag(client, cat["id"], "Child", parent_id=root["id"])
    assert client.post(
        f"/api/tags/categories/{cat['id']}/tags",
        json={"name": "child", "exposed": False, "parent_id": root["id"]},
    ).status_code == 409
    assert client.post(
        f"/api/tags/categories/{cat['id']}/tags",
        json={"name": "Cross", "exposed": False, "parent_id": _create_tag(
            client, other_cat["id"], "Other Root"
        )["id"]},
    ).status_code == 400

    # Self-parent, cross-category parent and cycles are rejected.
    assert client.patch(
        f"/api/tags/{root['id']}", json={"parent_id": root["id"]}
    ).status_code == 400
    assert client.patch(
        f"/api/tags/{root['id']}", json={"parent_id": child["id"]}
    ).status_code == 400
    other_root = _create_tag(client, other_cat["id"], "Other Root 2")
    assert client.patch(
        f"/api/tags/{root['id']}", json={"parent_id": other_root["id"]}
    ).status_code == 400

    # Moving a valid parent is allowed.
    moved = _create_tag(client, cat["id"], "Moved")
    res = client.patch(f"/api/tags/{moved['id']}", json={"parent_id": root["id"]})
    assert res.status_code == 200
    assert res.json()["parent_id"] == root["id"]

    # Safe deletes report dependencies instead of cascading.
    assert client.delete(f"/api/tags/{root['id']}").status_code == 409
    assert client.delete(f"/api/categories/{cat['id']}").status_code == 409
    assert client.delete(f"/api/clients/{c1['id']}").status_code == 409

    # Leaf tags can be deleted (after children are removed).
    assert client.delete(f"/api/tags/{moved['id']}").status_code == 200
    assert client.delete(f"/api/tags/{child['id']}").status_code == 200
    assert client.delete(f"/api/tags/{root['id']}").status_code == 200
    other_root_2 = client.get(f"/api/tags?category_id={other_cat['id']}").json()
    for tag in other_root_2:
        assert client.delete(f"/api/tags/{tag['id']}").status_code == 200
    assert client.delete(f"/api/categories/{cat['id']}").status_code == 200
    assert client.delete(f"/api/categories/{other_cat['id']}").status_code == 200
    assert client.delete(f"/api/clients/{c1['id']}").status_code == 200


def test_metahub_bindings_crud_validation_and_refresh(
    isolated_metahub, monkeypatch
) -> None:
    client = isolated_metahub
    _admin(client)
    c1 = _create_client(client, ui_url="http://localhost:5130")
    cat = _create_category(client, c1["id"])
    tag = _create_tag(client, cat["id"])
    other_tag = _create_tag(client, cat["id"], "Other")
    node_id = str(uuid.uuid4())
    new_node_id = str(uuid.uuid4())

    displays = _mock_display(
        monkeypatch,
        {
            node_id: {
                "id": node_id,
                "title": "Bound project",
                "description": "Bound project description",
                "tags": [{"ref": other_tag["ref"], "name": "Other"}],
            },
            new_node_id: {
                "id": new_node_id,
                "title": "New bound project",
                "description": "Updated description",
                "tags": [
                    {"ref": tag["ref"], "name": "Tag"},
                    {"ref": other_tag["ref"], "name": "Other"},
                ],
            },
        },
    )

    _editor(client)
    bad = client.post(
        "/api/bindings",
        json={
            "tag_id": tag["id"],
            "client_id": 999999,
            "client_node_id": node_id,
        },
    )
    assert bad.status_code == 400

    created = client.post(
        "/api/bindings",
        json={
            "tag_id": tag["id"],
            "client_id": c1["id"],
            "client_node_id": node_id,
        },
        headers={"Authorization": "Bearer user-token"},
    )
    assert created.status_code == 201, created.text
    binding = created.json()
    assert binding["node_title"] == "Bound project"
    assert binding["description"] == "Bound project description"
    assert binding["node_tag_ids"] == [other_tag["id"]]
    assert binding["node_tag_refs"] == [other_tag["ref"]]
    assert binding["node_url"] == f"http://localhost:5130/items/{node_id}"
    assert binding["info_updated_at"] is not None
    assert binding["tag_ref"] == tag["ref"]
    assert binding["client_key"] == "pv"
    assert "link" not in binding

    dup = client.post(
        "/api/bindings",
        json={
            "tag_id": tag["id"],
            "client_id": c1["id"],
            "client_node_id": node_id,
        },
    )
    assert dup.status_code == 409

    listed = client.get(f"/api/bindings?tag_id={tag['id']}").json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == binding["id"]

    by_ref = client.get(
        f"/api/bindings?tag_ref={tag['ref']}"
    ).json()
    assert by_ref["total"] == 1

    # Changing the target node refreshes the cached info.
    patched = client.patch(
        f"/api/bindings/{binding['id']}",
        json={"client_node_id": new_node_id},
    )
    assert patched.status_code == 200
    assert patched.json()["description"] == "Updated description"
    assert patched.json()["node_tag_ids"] == sorted([tag["id"], other_tag["id"]])

    # Manual refresh updates cached description/tags.
    displays[new_node_id] = {
        "id": new_node_id,
        "title": "New bound project",
        "description": "Refreshed description",
        "tags": [{"ref": other_tag["ref"], "name": "Other"}],
    }
    refreshed = client.post(f"/api/bindings/{binding['id']}/refresh")
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["description"] == "Refreshed description"
    assert refreshed.json()["node_tag_ids"] == [other_tag["id"]]

    # Failed refresh keeps the previous cache.
    displays.pop(new_node_id)
    failed = client.post(f"/api/bindings/{binding['id']}/refresh")
    assert failed.status_code == 502
    retained = client.get(f"/api/bindings/{binding['id']}").json()
    assert retained["description"] == "Refreshed description"

    # A bound tag cannot be deleted until bindings are removed.
    _admin(client)
    assert client.delete(f"/api/tags/{tag['id']}").status_code == 409
    assert client.delete(f"/api/tags/{other_tag['id']}").status_code == 409
    assert client.delete(f"/api/bindings/{binding['id']}").status_code == 200
    assert client.delete(f"/api/tags/{other_tag['id']}").status_code == 200

    # Fetch failure does not block creating a binding; it can be refreshed later.
    c_no_host = _create_client(
        client, key="offline", name="Offline", host=None
    )
    cat2 = _create_category(client, c_no_host["id"], "Offline cat")
    tag2 = _create_tag(client, cat2["id"], "Offline tag")
    _editor(client)
    offline = client.post(
        "/api/bindings",
        json={
            "tag_id": tag2["id"],
            "client_id": c_no_host["id"],
            "client_node_id": str(uuid.uuid4()),
        },
    )
    assert offline.status_code == 201, offline.text
    assert offline.json()["info_updated_at"] is None
    assert offline.json()["description"] is None
    assert client.post(
        f"/api/bindings/{offline.json()['id']}/refresh"
    ).status_code == 400


def test_metahub_snapshot_refs_revision_and_client_filter(isolated_metahub) -> None:
    client = isolated_metahub
    _admin(client)
    c1 = _create_client(client)
    c2 = _create_client(client, key="other", name="Other")
    cat1 = _create_category(client, c1["id"], "Projects")
    cat2 = _create_category(client, c2["id"], "Other Projects")
    root = _create_tag(client, cat1["id"], "Root", exposed=True)
    child = _create_tag(client, cat1["id"], "Child", parent_id=root["id"])
    other = _create_tag(client, cat2["id"], "Other Tag", exposed=True)

    snap1 = client.get("/api/tags/snapshot").json()
    assert snap1["schema_version"] == 2
    assert snap1["provider_id"] == "metahub"
    assert len(snap1["categories"]) == 2
    assert len(snap1["tags"]) == 3
    by_ref = {t["ref"]: t for t in snap1["tags"]}
    assert root["ref"].startswith("metahub:tag:")
    # The API ref and snapshot ref use the same stable representation.
    assert root["ref"] in by_ref
    assert by_ref[root["ref"]]["parent_ref"] is None
    assert by_ref[child["ref"]]["parent_ref"] == root["ref"]
    assert by_ref[child["ref"]]["category_ref"] == cat1["ref"]
    assert by_ref[child["ref"]]["exposed"] is False

    revision = snap1["revision"]
    _create_tag(client, cat1["id"], "New Tag")
    snap2 = client.get("/api/tags/snapshot").json()
    assert snap2["revision"] > revision

    filtered = client.get("/api/tags/snapshot?client=other").json()
    assert filtered["client"] == {"key": "other", "name": "Other"}
    assert [t["ref"] for t in filtered["tags"]] == [other["ref"]]
    assert [c["ref"] for c in filtered["categories"]] == [cat2["ref"]]
    assert client.get("/api/tags/snapshot?client=missing").status_code == 404


def test_metahub_deep_search_returns_relations_only(
    isolated_metahub, monkeypatch
) -> None:
    client = isolated_metahub
    _admin(client)
    c1 = _create_client(
        client, ui_url="http://localhost:5130"
    )
    c2 = _create_client(
        client, key="other", name="Other", ui_url="http://localhost:6130"
    )
    cat = _create_category(client, c1["id"], "Projects")
    root = _create_tag(client, cat["id"], "Root", exposed=True)
    child = _create_tag(client, cat["id"], "Child", parent_id=root["id"])
    related = _create_tag(client, cat["id"], "Related")

    direct_node = uuid.uuid4()
    bound_node = uuid.uuid4()

    _mock_display(
        monkeypatch,
        {
            str(direct_node): {
                "title": "Direct",
                "description": "direct node",
                "tags": [{"ref": related["ref"], "name": "Related"}],
            },
            str(bound_node): {
                "title": "Bound",
                "description": "bound node",
                "tags": [
                    {"ref": root["ref"], "name": "Root"},
                    {"ref": related["ref"], "name": "Related"},
                ],
            },
        },
    )

    _editor(client)
    b1 = client.post(
        "/api/bindings",
        json={
            "tag_id": root["id"],
            "client_id": c1["id"],
            "client_node_id": str(direct_node),
        },
    ).json()
    b2 = client.post(
        "/api/bindings",
        json={
            "tag_id": child["id"],
            "client_id": c2["id"],
            "client_node_id": str(bound_node),
        },
    ).json()

    res = client.post("/api/search/deep", json={"tag_ids": [root["id"]]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["expanded_tag_ids"] == sorted([root["id"], child["id"]])
    assert {tag["ref"] for tag in body["matched_tags"]} == {
        root["ref"],
        child["ref"],
    }
    assert [tag["ref"] for tag in body["related_tags"]] == [related["ref"]]
    assert "items" not in body
    assert "errors" not in body

    by_node = {node["node_id"]: node for node in body["bound_nodes"]}
    assert set(by_node) == {str(direct_node), str(bound_node)}
    first = by_node[str(direct_node)]
    assert first["client_key"] == "pv"
    assert first["binding_ids"] == [b1["id"]]
    assert first["matched_tag_refs"] == [root["ref"]]
    assert first["related_tag_refs"] == [related["ref"]]
    assert first["node_url"] == f"http://localhost:5130/items/{direct_node}"

    second = by_node[str(bound_node)]
    assert second["client_key"] == "other"
    assert second["binding_ids"] == [b2["id"]]
    assert set(second["matched_tag_refs"]) == {root["ref"], child["ref"]}
    assert second["related_tag_refs"] == [related["ref"]]
    assert second["node_url"] == f"http://localhost:6130/items/{bound_node}"

    # Relation computation also accepts stable refs from downstream TC apps.
    by_ref = client.post(
        "/api/search/deep", json={"tag_refs": [child["ref"]]}
    ).json()
    assert by_ref["expanded_tag_ids"] == [child["id"]]

    # Disabling related computation keeps bound nodes but omits related tags.
    no_related = client.post(
        "/api/search/deep",
        json={"tag_ids": [root["id"]], "include_related": False},
    ).json()
    assert no_related["related_tags"] == []
    assert len(no_related["bound_nodes"]) == 2

    # Disabling bound relation computation returns only matched tags.
    no_bound = client.post(
        "/api/search/deep",
        json={"tag_ids": [root["id"]], "include_bound": False},
    ).json()
    assert no_bound["bound_nodes"] == []
