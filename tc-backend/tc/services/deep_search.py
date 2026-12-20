"""Deep-search relation resolution and local node loading.

MetaHub owns tag/binding relations; TC owns item metadata and visibility. This
module combines the MetaHub relation result with TC's local node tables.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

from asyncpg.connection import Connection

from tc.services import metahub
from tc.services.nodes import load_tags_map, visibility_clause
from tc.services.tags import current_provider, expand_tag_ids
from tc.settings import settings

logger = logging.getLogger(__name__)


@dataclass
class BoundNodeResolution:
    node_id: str
    matched_tag_ids: list[int] = field(default_factory=list)
    related_tag_ids: list[int] = field(default_factory=list)
    matched_tag_refs: list[str] = field(default_factory=list)
    related_tag_refs: list[str] = field(default_factory=list)


@dataclass
class DeepSearchResolution:
    matched_tag_ids: list[int] = field(default_factory=list)
    related_tag_ids: list[int] = field(default_factory=list)
    matched_tag_refs: list[str] = field(default_factory=list)
    related_tag_refs: list[str] = field(default_factory=list)
    bound_nodes: list[BoundNodeResolution] = field(default_factory=list)


@dataclass
class DeepSearchNodeRow:
    row: Any
    tag_ids: list[int]
    via: str
    matched_tag_ids: list[int]


async def resolve_deep_search(
    conn: Connection,
    tag_ids: list[int],
    *,
    include_descendants: bool = True,
    include_bound: bool = True,
    include_related: bool = True,
    authorization: Optional[str] = None,
) -> DeepSearchResolution:
    ids = sorted({int(value) for value in tag_ids})
    if not ids:
        return DeepSearchResolution()

    if current_provider() == "metahub":
        local_rows = await conn.fetch(
            """
            SELECT id, external_ref
            FROM tag_catalog
            WHERE provider_id = 'metahub'
              AND state = 'active'
              AND id = ANY($1::int[])
            ORDER BY id
            """,
            ids,
        )
        refs = [row["external_ref"] for row in local_rows]
        if refs:
            try:
                data = await metahub.deep_search(
                    refs,
                    include_descendants=include_descendants,
                    include_bound=include_bound,
                    include_related=include_related,
                    authorization=authorization,
                )
            except Exception as exc:  # noqa: BLE001 - fall back to local direct search
                logger.warning("MetaHub deep search failed; using local tags: %s", exc)
                data = None
            if data is not None:
                resolution = await _resolution_from_metahub(conn, data)
                if (
                    resolution.matched_tag_ids
                    or resolution.related_tag_ids
                    or resolution.bound_nodes
                ):
                    return resolution

    return await _local_resolution(
        conn, ids, include_descendants=include_descendants
    )


async def _resolution_from_metahub(
    conn: Connection, data: dict
) -> DeepSearchResolution:
    matched_tags = data.get("matched_tags") or []
    related_tags = data.get("related_tags") or []
    raw_bound = data.get("bound_nodes") or []

    matched_refs = [str(tag["ref"]) for tag in matched_tags if tag.get("ref")]
    related_refs = [str(tag["ref"]) for tag in related_tags if tag.get("ref")]
    all_refs = set(matched_refs) | set(related_refs)
    for node in raw_bound:
        all_refs.update(str(ref) for ref in node.get("matched_tag_refs") or [])
        all_refs.update(str(ref) for ref in node.get("related_tag_refs") or [])

    local_by_ref: dict[str, int] = {}
    if all_refs:
        rows = await conn.fetch(
            """
            SELECT id, external_ref
            FROM tag_catalog
            WHERE provider_id = 'metahub'
              AND state = 'active'
              AND external_ref = ANY($1::text[])
            """,
            sorted(all_refs),
        )
        local_by_ref = {row["external_ref"]: row["id"] for row in rows}

    matched_ids = [
        local_by_ref[ref] for ref in matched_refs if ref in local_by_ref
    ]
    matched_set = set(matched_ids)
    related_ids = [
        local_by_ref[ref]
        for ref in related_refs
        if ref in local_by_ref and local_by_ref[ref] not in matched_set
    ]

    client_key = settings.metahub_client
    bound_nodes: list[BoundNodeResolution] = []
    for item in raw_bound:
        if client_key and item.get("client_key") != client_key:
            continue
        item_matched_refs = [
            str(ref) for ref in item.get("matched_tag_refs") or []
        ]
        item_related_refs = [
            str(ref) for ref in item.get("related_tag_refs") or []
        ]
        mapped_matched = [
            local_by_ref[ref] for ref in item_matched_refs if ref in local_by_ref
        ]
        mapped_related = [
            local_by_ref[ref] for ref in item_related_refs if ref in local_by_ref
        ]
        node_id = str(item.get("node_id") or "")
        if not node_id:
            continue
        bound_nodes.append(
            BoundNodeResolution(
                node_id=node_id,
                matched_tag_ids=mapped_matched,
                related_tag_ids=mapped_related,
                matched_tag_refs=item_matched_refs,
                related_tag_refs=item_related_refs,
            )
        )

    return DeepSearchResolution(
        matched_tag_ids=matched_ids,
        related_tag_ids=related_ids,
        matched_tag_refs=matched_refs,
        related_tag_refs=related_refs,
        bound_nodes=bound_nodes,
    )


async def _local_resolution(
    conn: Connection,
    ids: list[int],
    *,
    include_descendants: bool,
) -> DeepSearchResolution:
    expanded = (
        await expand_tag_ids(conn, ids) if include_descendants else ids
    )
    if not expanded:
        return DeepSearchResolution()
    rows = await conn.fetch(
        """
        SELECT id, external_ref
        FROM tag_catalog
        WHERE id = ANY($1::int[])
        ORDER BY id
        """,
        expanded,
    )
    ref_by_id = {row["id"]: row["external_ref"] for row in rows}
    ordered_ids = [tag_id for tag_id in expanded if tag_id in ref_by_id]
    return DeepSearchResolution(
        matched_tag_ids=ordered_ids,
        matched_tag_refs=[ref_by_id[tag_id] for tag_id in ordered_ids],
    )


async def fetch_deep_search_rows(
    conn: Connection,
    user: Optional[dict],
    resolution: DeepSearchResolution,
    *,
    limit: int,
    select_columns: str,
    from_clause: str,
    extra_group_by: str = "",
) -> list[DeepSearchNodeRow]:
    matched_set = set(resolution.matched_tag_ids)
    related_set = set(resolution.related_tag_ids)
    results: dict[str, DeepSearchNodeRow] = {}

    target_ids = sorted(matched_set | related_set)
    if target_ids:
        v_clause, v_args = visibility_clause(user, "n", use_and=True)
        args: list = v_args + [target_ids]
        tag_param = len(v_args) + 1
        limit_param = len(args) + 1
        args.append(limit)
        group_by = "n.id" + (f", {extra_group_by}" if extra_group_by else "")
        query = f"""
            SELECT {select_columns},
                   COUNT(nt.tag_id) AS match_count,
                   (
                       SELECT array_agg(t2.tag_id)
                       FROM node_tags t2
                       WHERE t2.node_id = n.id
                   ) AS tag_ids
            {from_clause}
            JOIN node_tags nt ON n.id = nt.node_id
            WHERE nt.tag_id = ANY(${tag_param}::int[]) {v_clause}
            GROUP BY {group_by}
            ORDER BY match_count DESC, n.updated_at DESC
            LIMIT ${limit_param}
        """
        rows = await conn.fetch(query, *args)
        for row in rows:
            tag_ids = list(row["tag_ids"] or [])
            direct_matches = sorted(set(tag_ids) & matched_set)
            related_matches = sorted(set(tag_ids) & related_set)
            if direct_matches:
                via = "direct"
                matched = direct_matches
            elif related_matches:
                via = "related"
                matched = related_matches
            else:
                continue
            key = str(row["id"])
            results[key] = DeepSearchNodeRow(
                row=row,
                tag_ids=tag_ids,
                via=via,
                matched_tag_ids=matched,
            )

    bound_by_id = {
        node.node_id: node
        for node in resolution.bound_nodes
        if node.node_id
    }
    if bound_by_id:
        uuid_ids: list[UUID] = []
        for node_id in bound_by_id:
            try:
                uuid_ids.append(UUID(node_id))
            except ValueError:
                continue
        if uuid_ids:
            v_clause, v_args = visibility_clause(
                user, "n", start_index=2, use_and=True
            )
            rows = await conn.fetch(
                f"""
                SELECT {select_columns}
                {from_clause}
                WHERE n.id = ANY($1::uuid[]) {v_clause}
                """,
                uuid_ids,
                *v_args,
            )
            tags_map = await load_tags_map(conn, [row["id"] for row in rows])
            for row in rows:
                key = str(row["id"])
                if key in results:
                    continue
                tag_ids = tags_map.get(row["id"], [])
                bound = bound_by_id[key]
                matched = sorted(set(bound.matched_tag_ids) & set(tag_ids))
                if not matched:
                    matched = sorted(set(bound.matched_tag_ids))
                results[key] = DeepSearchNodeRow(
                    row=row,
                    tag_ids=tag_ids,
                    via="bound",
                    matched_tag_ids=matched,
                )

    return list(results.values())[:limit]


async def load_tag_refs(
    conn: Connection, tag_ids: list[int]
) -> dict[int, str]:
    ids = sorted({int(value) for value in tag_ids})
    if not ids:
        return {}
    rows = await conn.fetch(
        "SELECT id, external_ref FROM tag_catalog WHERE id = ANY($1::int[])",
        ids,
    )
    return {row["id"]: row["external_ref"] for row in rows}
