from __future__ import annotations

import pytest

from tc.auth.permissions import ROLE_CREATE, ROLE_EDIT_ANY, ROLE_REVIEW

from conftest import use_anonymous, use_user


def _tabular_content() -> dict:
    return {
        "channels": [
            {
                "name": "A",
                "id_name": "a",
                "data": [{"time": 1, "value": 10}, {"time": 2, "value": 20}],
            },
            {
                "name": "B",
                "id_name": "b",
                "data": [{"time": 1, "value": 5}],
            },
        ]
    }


def _create_typed(
    client,
    title: str = "Tabular item",
    data_type: str = "Tabular.v00",
    content: dict | None = None,
    visibility: str = "public",
) -> dict:
    response = client.post(
        "/api/nodes/typed",
        json={
            "title": title,
            "description": f"{title} description",
            "content": content if content is not None else _tabular_content(),
            "data_type": data_type,
            "tag_ids": [],
            "visibility": visibility,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_rdb_config_types_and_enriched_meta(isolated_rdb) -> None:
    client = isolated_rdb
    use_anonymous(client)

    config = client.get("/api/config").json()
    assert config["profile"] == "rdb"
    assert config["extensions"] == ["rdb"]

    types = client.get("/api/types")
    assert types.status_code == 200
    by_type = {entry["type"]: entry for entry in types.json()}
    assert {"Base.v00", "SourceItem.v00", "Tabular.v00"} <= set(by_type)
    assert {field["key"] for field in by_type["Tabular.v00"]["fields"]} >= {
        "channel",
        "value",
    }

    use_user(client, "alice", [ROLE_CREATE])
    created = client.post(
        "/api/nodes/",
        json={"title": "Base item", "description": "", "visibility": "public"},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["data_type"] is None
    assert body["frozen"] is False
    assert body["source_item"] is False
    for key in (
        "source_system",
        "source_id",
        "source_part",
        "source_url",
        "source_linked_at",
        "source_linked_by",
    ):
        assert key in body


def test_rdb_typed_content_query_and_aggregate(isolated_rdb) -> None:
    client = isolated_rdb
    use_user(client, "alice", [ROLE_CREATE])

    item = _create_typed(client, "Tabular item")
    node_id = item["id"]
    assert item["data_type"] == "Tabular.v00"
    assert item["frozen"] is False
    assert item["source_item"] is False

    data = client.get(f"/api/nodes/{node_id}/data")
    assert data.status_code == 200, data.text
    assert data.json()["content"] == _tabular_content()

    patched = client.patch(
        f"/api/nodes/{node_id}/data", json={"note": "patched"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["content"]["note"] == "patched"
    assert patched.json()["content"]["channels"] == _tabular_content()["channels"]

    # Query by type + keyword filter over projected fields.
    query = client.post(
        "/api/nodes/query",
        json={
            "types": ["Tabular.v00"],
            "filters": [{"key": "channel", "op": "eq", "value": "A"}],
        },
    )
    assert query.status_code == 200, query.text
    qbody = query.json()
    assert qbody["total"] == 1
    assert qbody["items"][0]["id"] == node_id
    assert qbody["items"][0]["data_type"] == "Tabular.v00"
    assert "channel" in qbody["items"][0]["fields"]
    assert "value" in qbody["items"][0]["fields"]

    # Numeric filter and text search also use the projection.
    numeric = client.post(
        "/api/nodes/query",
        json={
            "types": ["Tabular.v00"],
            "filters": [{"key": "value", "op": "gt", "value": 15}],
        },
    )
    assert numeric.status_code == 200
    assert numeric.json()["total"] == 1
    text = client.post("/api/nodes/query", json={"text": "Tabular"})
    assert text.status_code == 200
    assert text.json()["total"] == 1

    # Aggregation groups channels and sums values per channel.
    aggregate = client.post(
        "/api/nodes/aggregate",
        json={
            "types": ["Tabular.v00"],
            "group_by": ["channel"],
            "metric": "value",
            "func": "sum",
        },
    )
    assert aggregate.status_code == 200, aggregate.text
    agbody = aggregate.json()
    assert agbody["total_nodes"] == 1
    groups = {group["group"]["channel"]: group for group in agbody["groups"]}
    assert groups["A"]["value"] == 30
    assert groups["B"]["value"] == 5

    # Typed content is visible through the RDB-enriched list/meta endpoints.
    use_anonymous(client)
    public_list = client.get("/api/nodes/?page_size=100").json()
    assert [entry["id"] for entry in public_list["items"]] == [node_id]
    meta = client.get(f"/api/nodes/{node_id}/meta").json()
    assert meta["data_type"] == "Tabular.v00"
    assert meta["frozen"] is False

    # A private typed item is filtered from anonymous query/list results.
    use_user(client, "alice", [ROLE_CREATE])
    secret = _create_typed(client, "Secret tabular", visibility="confidential")
    use_anonymous(client)
    assert [entry["id"] for entry in client.get("/api/nodes/?page_size=100").json()["items"]] == [
        node_id
    ]
    hidden = client.post("/api/nodes/query", json={"types": ["Tabular.v00"]})
    assert [entry["id"] for entry in hidden.json()["items"]] == [node_id]
    assert client.get(f"/api/nodes/{secret['id']}/meta").status_code == 404


def test_rdb_push_contributions_and_freeze(isolated_rdb) -> None:
    client = isolated_rdb
    use_user(client, "alice", [ROLE_CREATE])

    created = client.post(
        "/api/nodes/",
        json={"title": "Push target", "description": "", "visibility": "public"},
    )
    assert created.status_code == 200
    node_id = created.json()["id"]

    first = client.put(
        f"/api/nodes/{node_id}/push/data",
        json={
            "content": {
                "channels": [
                    {
                        "name": "A",
                        "id_name": "a",
                        "data": [{"time": 1, "value": 10}],
                    }
                ]
            },
            "data_type": "Tabular.v00",
            "mode": "w",
            "source_system": "dac_web",
            "source_id": "proj-1",
            "source_part": "project",
            "source_url": "http://example.test/projects/1",
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["data_type"] == "Tabular.v00"

    # Append merge uses the Tabular descriptor's channel merge.
    second = client.put(
        f"/api/nodes/{node_id}/push/data",
        json={
            "content": {
                "channels": [
                    {
                        "name": "B",
                        "id_name": "b",
                        "data": [{"time": 1, "value": 5}],
                    }
                ]
            },
            "mode": "a",
            "source_system": "dac_web",
            "source_id": "proj-2",
            "source_part": "project",
            "source_url": "http://example.test/projects/2",
        },
    )
    assert second.status_code == 200, second.text

    data = client.get(f"/api/nodes/{node_id}/data").json()
    assert [channel["name"] for channel in data["content"]["channels"]] == ["A", "B"]
    assert data["data_type"] == "Tabular.v00"

    contributions = client.get(f"/api/nodes/{node_id}/contributions")
    assert contributions.status_code == 200, contributions.text
    rows = contributions.json()
    assert {row["source_id"] for row in rows} == {"proj-1", "proj-2"}
    assert {row["contributed_type"] for row in rows} == {"Tabular.v00"}

    by_source = client.get(
        "/api/nodes/contributions",
        params={"source_system": "dac_web", "source_id": "proj-1"},
    )
    assert by_source.status_code == 200
    assert len(by_source.json()) == 1
    assert by_source.json()[0]["node_id"] == node_id

    valkey1 = client.post(f"/api/nodes/{node_id}/push/valkey")
    valkey2 = client.post(f"/api/nodes/{node_id}/push/valkey")
    assert valkey1.status_code == 200 and valkey2.status_code == 200
    assert len(valkey1.json()["validate_key"]) == 20
    assert valkey1.json()["validate_key"] != valkey2.json()["validate_key"]

    submitted = client.patch(
        f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
    )
    assert submitted.status_code == 200
    assert submitted.json()["frozen"] is True

    frozen_push = client.put(
        f"/api/nodes/{node_id}/push/data",
        json={"content": {"channels": []}, "mode": "w"},
    )
    assert frozen_push.status_code == 423

    use_user(client, "reviewer", [ROLE_REVIEW])
    published = client.patch(
        f"/api/nodes/{node_id}/state", json={"status": "published"}
    )
    assert published.status_code == 200
    assert published.json()["frozen"] is True
    # A caller with edit rights still gets the frozen response.
    use_user(client, "alice", [ROLE_CREATE])
    assert (
        client.put(
            f"/api/nodes/{node_id}/push/data",
            json={"content": {"channels": []}, "mode": "w"},
        ).status_code
        == 423
    )


def test_rdb_source_link_lifecycle_and_freeze(isolated_rdb) -> None:
    client = isolated_rdb
    use_user(client, "alice", [ROLE_CREATE])

    source_item = _create_typed(
        client, "Source item", data_type="SourceItem.v00", content={}
    )
    node_id = source_item["id"]
    assert source_item["source_item"] is True
    assert source_item["data_type"] == "SourceItem.v00"

    candidates = client.get(
        "/api/nodes/source-candidates", params={"source_system": "dac_web"}
    )
    assert candidates.status_code == 200, candidates.text
    assert node_id in [item["id"] for item in candidates.json()["items"]]

    linked = client.put(
        f"/api/nodes/{node_id}/source",
        json={
            "source_system": "dac_web",
            "source_id": "proj-1",
            "source_part": "project",
            "source_url": "http://example.test/projects/1",
            "data_type": "dac_web.project",
        },
    )
    assert linked.status_code == 200, linked.text
    linked_body = linked.json()
    assert linked_body["data_type"] == "dac_web.project"
    assert linked_body["source_system"] == "dac_web"
    assert linked_body["source_id"] == "proj-1"
    assert linked_body["source_url"] == "http://example.test/projects/1"
    assert linked_body["source_item"] is False
    assert linked_body["source_linked_by"] == "alice"

    meta = client.get(f"/api/nodes/{node_id}/meta").json()
    assert meta["data_type"] == "dac_web.project"
    assert meta["source_system"] == "dac_web"
    assert meta["source_url"] == "http://example.test/projects/1"
    assert meta["source_item"] is False

    state = client.get(f"/api/nodes/{node_id}/source")
    assert state.status_code == 200
    assert state.json()["source_system"] == "dac_web"

    candidates = client.get(
        "/api/nodes/source-candidates", params={"source_system": "dac_web"}
    )
    assert node_id not in [item["id"] for item in candidates.json()["items"]]

    # Linked content is managed by its source application.
    blocked_push = client.put(
        f"/api/nodes/{node_id}/push/data",
        json={"content": {}, "mode": "w"},
    )
    assert blocked_push.status_code == 409

    # The same source coordinates cannot be linked to a second node.
    other = _create_typed(
        client, "Other source item", data_type="SourceItem.v00", content={}
    )
    duplicate = client.put(
        f"/api/nodes/{other['id']}/source",
        json={
            "source_system": "dac_web",
            "source_id": "proj-1",
            "source_part": "project",
            "source_url": "http://example.test/projects/1",
            "data_type": "dac_web.project",
        },
    )
    assert duplicate.status_code == 409

    detached = client.delete(f"/api/nodes/{node_id}/source")
    assert detached.status_code == 200, detached.text
    assert detached.json()["source_system"] is None
    assert detached.json()["data_type"] == "SourceItem.v00"
    assert detached.json()["source_item"] is True

    # Frozen nodes can only be unlinked by reviewers.
    relinked = client.put(
        f"/api/nodes/{node_id}/source",
        json={
            "source_system": "dac_web",
            "source_id": "proj-1",
            "source_part": "project",
            "source_url": "http://example.test/projects/1",
            "data_type": "dac_web.project",
        },
    )
    assert relinked.status_code == 200, relinked.text
    assert (
        client.patch(
            f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
        ).status_code
        == 200
    )
    assert client.delete(f"/api/nodes/{node_id}/source").status_code == 409
    # Creator with review role can unlink a pending/frozen node.
    use_user(client, "alice", [ROLE_CREATE, ROLE_REVIEW])
    reviewer_detach = client.delete(f"/api/nodes/{node_id}/source")
    assert reviewer_detach.status_code == 200, reviewer_detach.text
    assert reviewer_detach.json()["source_system"] is None


def test_rdb_edit_any_and_frozen_metadata(isolated_rdb) -> None:
    client = isolated_rdb
    use_user(client, "alice", [ROLE_CREATE])
    item = _create_typed(client, "Mine")
    node_id = item["id"]

    use_user(client, "bob", [ROLE_EDIT_ANY])
    edited = client.patch(
        f"/api/nodes/{node_id}/data",
        json={"note": "edited by edit_any"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["creator_sub"] == "alice"

    use_user(client, "alice", [ROLE_CREATE])
    assert (
        client.patch(
            f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/nodes/{node_id}/state", json={"status": "pending_review"}
        ).status_code
        == 403
    )


def test_rdb_deep_search_returns_enriched_metadata(isolated_rdb) -> None:
    client = isolated_rdb
    use_user(client, "alice", [ROLE_CREATE, ROLE_EDIT_ANY])
    category = client.post("/api/tags/categories", json={"name": "Deep"}).json()
    tag = client.post(
        "/api/tags",
        json={
            "name": "Deep tag",
            "category_id": category["id"],
            "parent_id": None,
            "exposed": True,
        },
    ).json()
    node = client.post(
        "/api/nodes/",
        json={
            "title": "RDB deep item",
            "description": "displayed by RDB",
            "tag_ids": [tag["id"]],
            "visibility": "public",
        },
    ).json()
    res = client.post(
        "/api/nodes/deep-search", json={"tag_ids": [tag["id"]]}
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["matched_tag_ids"] == [tag["id"]]
    item = next(entry for entry in body["items"] if entry["id"] == node["id"])
    assert item["via"] == "direct"
    assert item["matched_tag_ids"] == [tag["id"]]
    assert "data_type" in item
    assert "source_system" in item
    assert "frozen" in item
