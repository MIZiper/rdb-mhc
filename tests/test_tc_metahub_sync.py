from __future__ import annotations

import asyncio
import uuid

import asyncpg

from tc.auth.permissions import ROLE_CREATE, ROLE_EDIT_ANY
from tc.settings import settings

from conftest import use_user


def _connect():
    return asyncpg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        database=settings.postgres_db,
    )


def _snapshot(revision: int, categories: list[dict], tags: list[dict]) -> dict:
    return {
        "schema_version": 2,
        "provider_id": "metahub",
        "revision": revision,
        "generated_at": "2026-01-01T00:00:00Z",
        "client": None,
        "categories": categories,
        "tags": tags,
    }


async def _setup_sync(monkeypatch):
    from tc.services import tags as tags_service

    snapshots = {
        1: _snapshot(
            1,
            [{"ref": "metahub:category:cat-a", "name": "Projects"}],
            [
                {
                    "ref": "metahub:tag:root-a",
                    "name": "Root",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": None,
                    "exposed": True,
                },
                {
                    "ref": "metahub:tag:child-a",
                    "name": "Child",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": "metahub:tag:root-a",
                    "exposed": False,
                },
                {
                    "ref": "metahub:tag:related-a",
                    "name": "Related",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": None,
                    "exposed": True,
                },
            ],
        ),
        2: _snapshot(
            2,
            [{"ref": "metahub:category:cat-a", "name": "Projects Renamed"}],
            [
                {
                    "ref": "metahub:tag:root-a",
                    "name": "Root Renamed",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": None,
                    "exposed": True,
                },
                {
                    "ref": "metahub:tag:child-a",
                    "name": "Child",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": None,
                    "exposed": True,
                },
                {
                    "ref": "metahub:tag:related-a",
                    "name": "Related",
                    "category_ref": "metahub:category:cat-a",
                    "parent_ref": None,
                    "exposed": True,
                },
            ],
        ),
        3: _snapshot(3, [], []),
    }
    current = {"revision": 1}

    async def fake_fetch():
        return snapshots[current["revision"]]

    monkeypatch.setattr(tags_service.metahub, "fetch_snapshot", fake_fetch)
    return tags_service, current


def test_metahub_sync_maps_by_ref_and_preserves_local_tags(
    clean_db, monkeypatch
) -> None:
    tags_service, current = asyncio.run(_setup_sync(monkeypatch))

    async def scenario():
        conn = await _connect()
        try:
            local_cat = await conn.fetchrow(
                """
                INSERT INTO tag_categories (provider_id, external_ref, name)
                VALUES ('local', 'local:category:one', 'Local')
                RETURNING id
                """
            )
            local_tag = await conn.fetchrow(
                """
                INSERT INTO tag_catalog
                    (provider_id, external_ref, category_id, name, exposed)
                VALUES ('local', 'local:tag:one', $1, 'LocalTag', TRUE)
                RETURNING id
                """,
                local_cat["id"],
            )

            await tags_service.sync_metahub_tags(conn)
            rows = await conn.fetch(
                """
                SELECT id, provider_id, external_ref, category_id, parent_id,
                       name, exposed, state
                FROM tag_catalog ORDER BY id
                """
            )
            local = next(r for r in rows if r["provider_id"] == "local")
            assert local["id"] == local_tag["id"]
            assert local["name"] == "LocalTag"

            root = next(r for r in rows if r["external_ref"] == "metahub:tag:root-a")
            child = next(r for r in rows if r["external_ref"] == "metahub:tag:child-a")
            assert root["id"] != local_tag["id"]
            assert root["category_id"] == local_cat["id"] + 1
            assert child["parent_id"] == root["id"]
            assert child["exposed"] is False

            cursor = await conn.fetchval(
                "SELECT cursor FROM tag_sync_state WHERE provider_id='metahub'"
            )
            assert cursor == "1"

            root_id, child_id = root["id"], child["id"]
            current["revision"] = 2
            await tags_service.sync_metahub_tags(conn)

            rows = await conn.fetch(
                """
                SELECT id, external_ref, category_id, parent_id, name,
                       exposed, state
                FROM tag_catalog WHERE provider_id='metahub' ORDER BY id
                """
            )
            by_ref = {r["external_ref"]: r for r in rows}
            assert by_ref["metahub:tag:root-a"]["id"] == root_id
            assert by_ref["metahub:tag:root-a"]["name"] == "Root Renamed"
            assert by_ref["metahub:tag:child-a"]["id"] == child_id
            assert by_ref["metahub:tag:child-a"]["parent_id"] is None
            assert by_ref["metahub:tag:child-a"]["exposed"] is True
            cat_name = await conn.fetchval(
                "SELECT name FROM tag_categories WHERE external_ref='metahub:category:cat-a'"
            )
            assert cat_name == "Projects Renamed"

            current["revision"] = 3
            await tags_service.sync_metahub_tags(conn)
            states = await conn.fetch(
                "SELECT provider_id, state FROM tag_catalog ORDER BY id"
            )
            assert all(
                row["state"] == "deleted"
                for row in states
                if row["provider_id"] == "metahub"
            )
            assert any(
                row["state"] == "active"
                for row in states
                if row["provider_id"] == "local"
            )
            assert await conn.fetchval(
                "SELECT state FROM tag_categories WHERE provider_id='metahub'"
            ) == "deleted"
        finally:
            await conn.close()

    asyncio.run(scenario())


def test_tc_by_tag_refs_and_exposed_filter(isolated_core, monkeypatch) -> None:
    client = isolated_core
    tags_service, _ = asyncio.run(_setup_sync(monkeypatch))

    async def seed():
        conn = await _connect()
        try:
            await tags_service.sync_metahub_tags(conn)
            return await conn.fetchrow(
                """
                SELECT t.id, c.id AS category_id
                FROM tag_catalog t
                JOIN tag_categories c ON c.id = t.category_id
                WHERE t.external_ref = 'metahub:tag:child-a'
                """
            )
        finally:
            await conn.close()

    child = asyncio.run(seed())

    import tc.routes.nodes.meta as meta_route
    import tc.services.tags as tag_service_module

    monkeypatch.setattr(tag_service_module, "current_provider", lambda: "metahub")
    monkeypatch.setattr(meta_route, "current_provider", lambda: "metahub")

    use_user(client, "alice", [ROLE_CREATE])
    node = client.post(
        "/api/nodes/",
        json={
            "title": "Tagged node",
            "description": "test",
            "tag_ids": [child["id"]],
            "visibility": "public",
        },
    )
    assert node.status_code == 200, node.text

    # Only exposed tags are selectable for downstream UIs.
    visible = client.get(
        f"/api/tags/with-parent?category_id={child['category_id']}&exposed_only=true"
    )
    assert visible.status_code == 200
    assert [t["name"] for t in visible.json()] == ["Root", "Related"]

    all_tags = client.get(
        f"/api/tags/with-parent?category_id={child['category_id']}"
    )
    assert {t["name"] for t in all_tags.json()} == {"Root", "Child", "Related"}

    use_user(client, "alice", [ROLE_CREATE, ROLE_EDIT_ANY])
    res = client.post(
        "/api/nodes/by-tag-refs",
        json={"tag_refs": ["metahub:tag:child-a"]},
        headers={"Authorization": "Bearer ignored-in-override"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["title"] == "Tagged node"
    assert item["tag_refs"] == ["metahub:tag:child-a"]

    empty = client.post("/api/nodes/by-tag-refs", json={"tag_refs": ["missing"]})
    assert empty.status_code == 200
    assert empty.json()["items"] == []


def test_tc_deep_search_uses_metahub_relations_and_loads_local_items(
    isolated_core, monkeypatch
) -> None:
    client = isolated_core
    tags_service, _ = asyncio.run(_setup_sync(monkeypatch))

    async def seed_tags():
        conn = await _connect()
        try:
            await tags_service.sync_metahub_tags(conn)
            rows = await conn.fetch(
                """
                SELECT external_ref, id FROM tag_catalog
                WHERE provider_id = 'metahub' AND state = 'active'
                """
            )
            return {row["external_ref"]: row["id"] for row in rows}
        finally:
            await conn.close()

    local_ids = asyncio.run(seed_tags())
    root_id = local_ids["metahub:tag:root-a"]
    child_id = local_ids["metahub:tag:child-a"]
    related_id = local_ids["metahub:tag:related-a"]

    use_user(client, "alice", [ROLE_CREATE])
    direct = client.post(
        "/api/nodes/",
        json={
            "title": "Direct item",
            "description": "matches root",
            "tag_ids": [root_id],
            "visibility": "public",
        },
    ).json()
    related = client.post(
        "/api/nodes/",
        json={
            "title": "Related item",
            "description": "matches related tag",
            "tag_ids": [related_id],
            "visibility": "public",
        },
    ).json()
    bound = client.post(
        "/api/nodes/",
        json={
            "title": "Bound item",
            "description": "bound through MetaHub",
            "tag_ids": [],
            "visibility": "public",
        },
    ).json()
    bound_uuid = bound["id"]

    import tc.services.deep_search as deep_service
    import tc.services.metahub as metahub_service

    calls = []

    async def fake_deep_search(
        tag_refs,
        *,
        include_descendants=True,
        include_bound=True,
        include_related=True,
        authorization=None,
    ):
        calls.append(
            {
                "tag_refs": tag_refs,
                "include_descendants": include_descendants,
                "include_bound": include_bound,
                "include_related": include_related,
                "authorization": authorization,
            }
        )
        return {
            "expanded_tag_ids": [1, 2],
            "matched_tags": [
                {
                    "id": 1,
                    "ref": "metahub:tag:root-a",
                    "name": "Root",
                },
                {
                    "id": 2,
                    "ref": "metahub:tag:child-a",
                    "name": "Child",
                },
            ],
            "related_tags": [
                {
                    "id": 3,
                    "ref": "metahub:tag:related-a",
                    "name": "Related",
                }
            ],
            "bound_nodes": [
                {
                    "client_id": 1,
                    "client_key": "pv",
                    "client_name": "PV",
                    "node_id": bound_uuid,
                    "matched_tag_refs": ["metahub:tag:root-a"],
                    "related_tag_refs": ["metahub:tag:related-a"],
                    "binding_ids": [7],
                }
            ],
        }

    monkeypatch.setattr(deep_service, "current_provider", lambda: "metahub")
    monkeypatch.setattr(metahub_service, "deep_search", fake_deep_search)

    res = client.post(
        "/api/nodes/deep-search",
        json={"tag_ids": [root_id]},
        headers={"Authorization": "Bearer user-token"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert calls and calls[0]["tag_refs"] == ["metahub:tag:root-a"]
    assert calls[0]["authorization"] == "Bearer user-token"
    assert body["matched_tag_ids"] == [root_id, child_id]
    assert body["related_tag_ids"] == [related_id]
    assert body["matched_tag_refs"] == [
        "metahub:tag:root-a",
        "metahub:tag:child-a",
    ]
    assert body["related_tag_refs"] == ["metahub:tag:related-a"]

    by_id = {item["id"]: item for item in body["items"]}
    assert set(by_id) == {direct["id"], related["id"], bound_uuid}
    assert by_id[direct["id"]]["via"] == "direct"
    assert by_id[direct["id"]]["matched_tag_ids"] == [root_id]
    assert by_id[related["id"]]["via"] == "related"
    assert by_id[related["id"]]["matched_tag_ids"] == [related_id]
    assert by_id[bound_uuid]["via"] == "bound"
    assert by_id[bound_uuid]["title"] == "Bound item"
    assert by_id[bound_uuid]["tag_refs"] == []


def test_tc_node_display_returns_tags_and_refs(isolated_core, monkeypatch) -> None:
    client = isolated_core
    tags_service, _ = asyncio.run(_setup_sync(monkeypatch))

    async def seed_tags():
        conn = await _connect()
        try:
            await tags_service.sync_metahub_tags(conn)
            rows = await conn.fetch(
                """
                SELECT external_ref, id FROM tag_catalog
                WHERE provider_id = 'metahub' AND state = 'active'
                """
            )
            return {row["external_ref"]: row["id"] for row in rows}
        finally:
            await conn.close()

    local_ids = asyncio.run(seed_tags())
    root_id = local_ids["metahub:tag:root-a"]
    child_id = local_ids["metahub:tag:child-a"]

    import tc.routes.nodes.meta as meta_route
    import tc.services.tags as tags_service_module

    monkeypatch.setattr(tags_service_module, "current_provider", lambda: "metahub")
    monkeypatch.setattr(meta_route, "current_provider", lambda: "metahub")

    use_user(client, "alice", [ROLE_CREATE])
    node = client.post(
        "/api/nodes/",
        json={
            "title": "Display node",
            "description": "Display description",
            "tag_ids": [root_id, child_id],
            "visibility": "public",
        },
    ).json()

    display = client.get(f"/api/nodes/{node['id']}/display")
    assert display.status_code == 200, display.text
    body = display.json()
    assert body["title"] == "Display node"
    assert body["description"] == "Display description"
    assert {tag["ref"] for tag in body["tags"]} == {
        "metahub:tag:root-a",
        "metahub:tag:child-a",
    }

    # Visibility rules still apply to the display endpoint.
    private = client.post(
        "/api/nodes/",
        json={
            "title": "Private display node",
            "description": "hidden",
            "tag_ids": [child_id],
            "visibility": "private",
        },
    ).json()
    use_user(client, "bob", [])
    assert client.get(f"/api/nodes/{private['id']}/display").status_code == 404
