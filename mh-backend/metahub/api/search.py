"""Deep tag search: compute tag and binding relations only.

MetaHub deliberately does not fetch downstream item metadata. It resolves the
matched tag set, related tags discovered through bindings, and the bound node
references; TC applications turn this relation result into visible items.
"""

from __future__ import annotations

from typing import Any

from asyncpg.connection import Connection
from fastapi import APIRouter, Depends

from metahub.auth.provider import get_current_user
from metahub.db.connection import get_db
from metahub.models.search import (
    BoundNodeRelation,
    DeepSearchRequest,
    DeepSearchResponse,
    SearchTag,
)
from metahub.services.catalog import node_url, tag_ref

router = APIRouter(prefix="/search")


@router.post("/deep", response_model=DeepSearchResponse)
async def deep_search(
    body: DeepSearchRequest,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    tag_rows = await conn.fetch("SELECT id, ref, name FROM tags ORDER BY id")
    tags_by_id = {
        int(row["id"]): {
            "id": int(row["id"]),
            "ref": tag_ref(row["ref"]),
            "name": row["name"],
        }
        for row in tag_rows
    }
    id_by_ref = {info["ref"]: tag_id for tag_id, info in tags_by_id.items()}

    selected_ids: set[int] = {
        int(value) for value in body.tag_ids if int(value) in tags_by_id
    }
    for ref in body.tag_refs:
        tag_id = id_by_ref.get(str(ref))
        if tag_id is not None:
            selected_ids.add(tag_id)

    if not selected_ids:
        return DeepSearchResponse(
            expanded_tag_ids=[], matched_tags=[], related_tags=[], bound_nodes=[]
        )

    if body.include_descendants:
        rows = await conn.fetch(
            """
            WITH RECURSIVE descendants AS (
                SELECT id FROM tags WHERE parent_id = ANY($1::int[])
                UNION
                SELECT t.id
                FROM tags t
                JOIN descendants d ON t.parent_id = d.id
            )
            SELECT id FROM descendants
            UNION
            SELECT unnest($1::int[])
            """,
            sorted(selected_ids),
        )
        expanded_ids = sorted({int(row["id"]) for row in rows})
    else:
        expanded_ids = sorted(selected_ids)

    expanded_set = set(expanded_ids)

    bound_map: dict[tuple[int, str], dict[str, Any]] = {}
    related_ids: set[int] = set()

    if body.include_bound:
        binding_rows = await conn.fetch(
            """
            SELECT id, tag_id, client_id, client_node_id, node_tag_ids
            FROM bindings
            WHERE tag_id = ANY($1::int[])
               OR node_tag_ids && $1::int[]
            ORDER BY id
            """,
            expanded_ids,
        )
        for row in binding_rows:
            node_tag_ids = [int(value) for value in (row["node_tag_ids"] or [])]
            binding_tag_id = int(row["tag_id"])
            related_ids.update(
                tag_id
                for tag_id in node_tag_ids
                if tag_id in tags_by_id and tag_id not in expanded_set
            )
            matched_refs: set[str] = set()
            related_refs: set[str] = set()
            if binding_tag_id in expanded_set and binding_tag_id in tags_by_id:
                matched_refs.add(tags_by_id[binding_tag_id]["ref"])
            for tag_id in node_tag_ids:
                if tag_id not in tags_by_id:
                    continue
                ref = tags_by_id[tag_id]["ref"]
                if tag_id in expanded_set:
                    matched_refs.add(ref)
                else:
                    related_refs.add(ref)

            key = (int(row["client_id"]), str(row["client_node_id"]))
            current = bound_map.get(key)
            if current is None:
                current = {
                    "client_id": key[0],
                    "node_id": key[1],
                    "matched_tag_refs": set(),
                    "related_tag_refs": set(),
                    "binding_ids": set(),
                }
                bound_map[key] = current
            current["matched_tag_refs"].update(matched_refs)
            current["related_tag_refs"].update(related_refs)
            current["binding_ids"].add(int(row["id"]))

    if not body.include_bound or not body.include_related:
        related_ids = set()

    client_rows = await conn.fetch(
        "SELECT id, key, name, host, ui_url FROM clients ORDER BY id"
    )
    clients = {
        int(row["id"]): {
            "key": row["key"],
            "name": row["name"],
            "host": row["host"],
            "ui_url": row["ui_url"],
        }
        for row in client_rows
    }

    bound_nodes = []
    for (client_id, node_id), item in sorted(bound_map.items()):
        client = clients.get(client_id)
        if client is None:
            continue
        bound_nodes.append(
            BoundNodeRelation(
                client_id=client_id,
                client_key=client["key"],
                client_name=client["name"],
                node_id=node_id,
                node_url=node_url(client["host"], client["ui_url"], node_id),
                matched_tag_refs=sorted(item["matched_tag_refs"]),
                related_tag_refs=sorted(item["related_tag_refs"]),
                binding_ids=sorted(item["binding_ids"]),
            )
        )

    matched_tags = [SearchTag(**tags_by_id[tag_id]) for tag_id in expanded_ids]
    related_tags = [
        SearchTag(**tags_by_id[tag_id])
        for tag_id in sorted(related_ids)
        if tag_id in tags_by_id
    ]
    return DeepSearchResponse(
        expanded_tag_ids=expanded_ids,
        matched_tags=matched_tags,
        related_tags=related_tags,
        bound_nodes=bound_nodes,
    )
