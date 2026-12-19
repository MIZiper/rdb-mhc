"""RDB content persistence, projection indexing and cross-type filters."""

from __future__ import annotations

from typing import Any, Callable, Optional
from uuid import UUID

from asyncpg.connection import Connection

from rdb.content_types.descriptor import extract_field_rows
from rdb.content_types.registry import get_descriptor
from rdb.models.query import QueryFilter
from rdb.services.files import link_file_refs
from tc.services.nodes import add_visibility
from tc.services.tags import expand_tag_ids


def field_condition(f: QueryFilter, add: Callable[[Any], int]) -> str:
    key_idx = add(f.key)
    is_num = isinstance(f.value, (int, float)) and not isinstance(f.value, bool)
    if f.op == "contains":
        val_idx = add(f"%{f.value}%")
        return (
            "EXISTS (SELECT 1 FROM node_fields nf WHERE nf.node_id=n.id "
            f"AND nf.key=${key_idx} AND nf.text_value ILIKE ${val_idx})"
        )
    if f.op in ("gt", "gte", "lt", "lte"):
        sym = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[f.op]
        val_idx = add(f.value)
        return (
            "EXISTS (SELECT 1 FROM node_fields nf WHERE nf.node_id=n.id "
            f"AND nf.key=${key_idx} AND nf.num_value {sym} ${val_idx})"
        )
    col = "num_value" if is_num else "text_value"
    val_idx = add(f.value if is_num else str(f.value))
    if f.op == "ne":
        return (
            "NOT EXISTS (SELECT 1 FROM node_fields nf WHERE nf.node_id=n.id "
            f"AND nf.key=${key_idx} AND nf.{col}=${val_idx})"
        )
    return (
        "EXISTS (SELECT 1 FROM node_fields nf WHERE nf.node_id=n.id "
        f"AND nf.key=${key_idx} AND nf.{col}=${val_idx})"
    )


async def build_conditions(
    conn: Connection,
    user: Optional[dict],
    *,
    types: Optional[list[str]],
    tag_ids: list[int],
    tag_mode: str,
    filters: list[QueryFilter],
    status: Optional[str],
    text: Optional[str],
    add: Callable[[Any], int],
) -> list[str]:
    conditions: list[str] = []

    # No "WHERE"/"AND" prefix here: callers join these conditions themselves.
    visibility = add_visibility(user, add, prefix="")
    if visibility:
        conditions.append(visibility)
    if types:
        conditions.append(f"n.content_type = ANY(${add(list(types))}::text[])")
    if status:
        conditions.append(f"n.status = ${add(status)}")
    if tag_ids:
        resolved = tag_ids
        if tag_mode == "ancestors":
            resolved = await expand_tag_ids(conn, tag_ids)
        conditions.append(
            "EXISTS (SELECT 1 FROM node_tags nt WHERE nt.node_id=n.id "
            f"AND nt.tag_id = ANY(${add(list(resolved))}::int[]))"
        )
    for f in filters:
        conditions.append(field_condition(f, add))
    if text and text.strip():
        text_idx = add(text.strip())
        conditions.append(
            f"(n.search_vector @@ plainto_tsquery('english', ${text_idx}) "
            "OR EXISTS (SELECT 1 FROM node_fields nf WHERE nf.node_id=n.id "
            f"AND nf.search_tsv @@ plainto_tsquery('english', ${text_idx}))"
        )
    return conditions


async def reindex_node_fields(
    conn: Connection,
    node_id: UUID,
    content: Any,
    content_type: Optional[str],
) -> None:
    """Rebuild the projection rows for a node from its content."""
    await conn.execute("DELETE FROM node_fields WHERE node_id=$1", node_id)
    if not content:
        return

    descriptor = get_descriptor(content_type)
    field_rows = extract_field_rows(content, descriptor)
    if not field_rows:
        return

    await conn.executemany(
        """INSERT INTO node_fields
               (node_id, key, kind, unit, num_value, text_value, ts_value,
                idx_path, search_tsv)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8::integer[],
                   CASE WHEN $9::text IS NULL OR $9::text = ''
                        THEN NULL
                        ELSE to_tsvector('english', $9::text) END)""",
        [
            (
                node_id,
                row["key"],
                row["kind"],
                row["unit"],
                row["num_value"],
                row["text_value"],
                row["ts_value"],
                row.get("idx_path"),
                row["text_value"] if row["kind"] == "text" else None,
            )
            for row in field_rows
        ],
    )


async def persist_content(
    conn: Connection,
    node_id: UUID,
    content: Any,
    content_type: Optional[str],
) -> Any:
    """Write content, relink files and rebuild the projection index."""
    row = await conn.fetchrow(
        """UPDATE nodes SET content=$1, content_type=$2, updated_at=NOW()
           WHERE id=$3
           RETURNING updated_at, title, description, creator_name, creator_sub,
                     status, visibility, source_system, source_id, source_part,
                     source_url, source_linked_at, source_linked_by""",
        content,
        content_type,
        node_id,
    )
    await link_file_refs(conn, node_id, content)
    await reindex_node_fields(conn, node_id, content, content_type)
    return row
