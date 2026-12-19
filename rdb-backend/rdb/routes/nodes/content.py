"""Typed-content node operations backed by RDB-owned tables."""

from __future__ import annotations

from typing import Any, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from asyncpg.connection import Connection

from tc.auth.permissions import (
    ROLE_CREATE,
    ROLE_EDIT_ANY,
    can_see_node,
    check_edit_node,
    check_status_edit_allowed,
    require_role,
)
from tc.auth.provider import get_current_user, get_optional_user
from tc.db.connection import get_db
from tc.services.nodes import load_tags_map, visibility_clause
from rdb.content_types.registry import get_descriptor, is_source_item
from rdb.models.content import ContentPayload, NodeContentCreate, NodeContentRead
from rdb.models.node import RdbNodeMetaList, RdbNodeMetaRead
from rdb.services.files import link_file_refs
from rdb.services.nodes import (
    RDB_NODE_COLUMNS,
    RDB_NODE_FROM,
    is_frozen,
    persist_content,
    reindex_node_fields,
    row_to_rdb_meta,
)

router = APIRouter(prefix="/nodes")


@router.get("/types/{data_type}", response_model=RdbNodeMetaList)
async def list_nodes_by_type(
    data_type: str,
    conn: Connection = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, le=100),
    user=Depends(get_optional_user),
):
    offset = (page - 1) * page_size
    v_clause, v_args = visibility_clause(user, "n", use_and=True)
    base = len(v_args)
    type_idx, limit_idx, offset_idx = base + 1, base + 2, base + 3

    rows = await conn.fetch(
        f"""SELECT {RDB_NODE_COLUMNS}
            FROM nodes n
            LEFT JOIN rdb_contents d ON d.node_id = n.id
            LEFT JOIN rdb_source_links s ON s.node_id = n.id
            WHERE d.data_type = ${type_idx} {v_clause}
            ORDER BY n.updated_at DESC
            LIMIT ${limit_idx} OFFSET ${offset_idx}""",
        *(v_args + [data_type, page_size, offset]),
    )
    total = await conn.fetchval(
        f"""SELECT COUNT(*)
            FROM nodes n
            JOIN rdb_contents d ON d.node_id = n.id
            WHERE d.data_type = ${type_idx} {v_clause}""",
        *(v_args + [data_type]),
    )

    node_ids = [row["id"] for row in rows]
    tags_map = await load_tags_map(conn, node_ids)
    return RdbNodeMetaList(
        items=[row_to_rdb_meta(row, tags_map.get(row["id"], [])) for row in rows],
        total=total,
    )


@router.post("/typed", response_model=RdbNodeMetaRead)
async def add_node_with_content(
    node: NodeContentCreate,
    conn: Connection = Depends(get_db),
    user: dict = Depends(require_role(ROLE_CREATE)),
):
    descriptor = get_descriptor(node.data_type)
    if descriptor is None:
        raise HTTPException(status_code=400, detail="Unknown data type")
    if not descriptor.creatable and ROLE_EDIT_ANY not in user.get("roles", []):
        raise HTTPException(
            status_code=400,
            detail=f"Data type '{node.data_type}' is managed by an external source",
        )

    row = await conn.fetchrow(
        """INSERT INTO nodes (title, description, creator_sub, creator_name,
                              status, visibility)
           VALUES ($1, $2, $3, $4, 'draft', $5)
           RETURNING id""",
        node.title,
        node.description,
        user["sub"],
        user["name"],
        node.visibility,
    )
    await conn.execute(
        """INSERT INTO rdb_contents (node_id, data_type, content)
           VALUES ($1, $2, $3)""",
        row["id"],
        node.data_type,
        node.content,
    )
    for tag_id in node.tag_ids:
        await conn.execute(
            "INSERT INTO node_tags (node_id, tag_id) VALUES ($1, $2)",
            row["id"],
            tag_id,
        )
    await link_file_refs(conn, row["id"], node.content)
    await reindex_node_fields(conn, row["id"], node.content, node.data_type)

    full = await conn.fetchrow(
        f"""SELECT {RDB_NODE_COLUMNS} {RDB_NODE_FROM} WHERE n.id=$1""",
        row["id"],
    )
    return row_to_rdb_meta(full, node.tag_ids)


@router.get("/{node_id}/data", response_model=NodeContentRead)
async def get_node_data(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user=Depends(get_optional_user),
):
    row = await conn.fetchrow(
        f"""SELECT {RDB_NODE_COLUMNS}, d.content
            {RDB_NODE_FROM}
            WHERE n.id=$1""",
        node_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Node not found")
    if user is None:
        if row["visibility"] != "public":
            raise HTTPException(status_code=404, detail="Node not found")
    elif not can_see_node(
        user.get("roles", []), row["visibility"], row["creator_sub"], user["sub"]
    ):
        raise HTTPException(status_code=404, detail="Node not found")

    tags_map = await load_tags_map(conn, [node_id])
    return NodeContentRead(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        content=row.get("content") or {},
        data_type=row.get("data_type"),
        created_at=row.get("created_at"),
        updated_at=row["updated_at"],
        tag_ids=tags_map.get(node_id, []),
        creator_name=row["creator_name"],
        creator_sub=row["creator_sub"],
        status=row["status"],
        visibility=row["visibility"],
        source_system=row.get("source_system"),
        source_id=row.get("source_id"),
        source_part=row.get("source_part"),
        source_url=row.get("source_url"),
        source_linked_at=row.get("source_linked_at"),
        source_linked_by=row.get("source_linked_by"),
        frozen=is_frozen(row["status"]),
        source_item=is_source_item(row.get("data_type")),
    )


@router.patch("/{node_id}/data")
async def patch_node_data(
    node_id: UUID,
    updates: dict = Body(..., description="Partial content updates"),
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    row = await conn.fetchrow(
        """SELECT n.creator_sub, n.status, n.created_at,
                  d.content, d.data_type, s.source_system
           FROM nodes n
           LEFT JOIN rdb_contents d ON d.node_id=n.id
           LEFT JOIN rdb_source_links s ON s.node_id=n.id
           WHERE n.id=$1""",
        node_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Node not found")
    check_edit_node(user, row.get("creator_sub"))
    check_status_edit_allowed(user, row.get("status"))
    _check_source_content_edit(row, user)

    merged = _deep_merge(row.get("content") or {}, updates)
    await persist_content(conn, node_id, merged, row.get("data_type"))

    full = await conn.fetchrow(
        f"""SELECT {RDB_NODE_COLUMNS}, d.content {RDB_NODE_FROM}
            WHERE n.id=$1""",
        node_id,
    )
    tags_map = await load_tags_map(conn, [node_id])
    return {
        "id": node_id,
        "title": full["title"],
        "description": full["description"],
        "content": full.get("content") or merged,
        "data_type": full.get("data_type"),
        "created_at": full.get("created_at"),
        "updated_at": full["updated_at"],
        "tag_ids": tags_map.get(node_id, []),
        "creator_name": full["creator_name"],
        "creator_sub": full["creator_sub"],
        "status": full["status"],
        "visibility": full["visibility"],
        "source_system": full.get("source_system"),
        "source_id": full.get("source_id"),
        "source_part": full.get("source_part"),
        "source_url": full.get("source_url"),
        "source_linked_at": full.get("source_linked_at"),
        "source_linked_by": full.get("source_linked_by"),
        "frozen": is_frozen(full["status"]),
        "source_item": is_source_item(full.get("data_type")),
    }


@router.post("/{node_id}/data")
async def ingest_node_data(
    node_id: UUID,
    payload: ContentPayload,
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    existing = await conn.fetchrow(
        """SELECT n.id, n.creator_sub, n.status, n.created_at,
                  s.source_system
           FROM nodes n
           LEFT JOIN rdb_source_links s ON s.node_id=n.id
           WHERE n.id=$1""",
        node_id,
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Node not found")
    check_edit_node(user, existing.get("creator_sub"))
    check_status_edit_allowed(user, existing.get("status"))
    _check_source_content_edit(existing, user)

    content_type = payload.data_type or _embedded_type(payload.content)
    await persist_content(conn, node_id, payload.content, content_type)

    full = await conn.fetchrow(
        f"""SELECT {RDB_NODE_COLUMNS}, d.content {RDB_NODE_FROM}
            WHERE n.id=$1""",
        node_id,
    )
    tags_map = await load_tags_map(conn, [node_id])
    return NodeContentRead(
        id=node_id,
        title=full["title"],
        description=full["description"],
        content=full.get("content") or payload.content,
        data_type=full.get("data_type"),
        created_at=full.get("created_at"),
        updated_at=full["updated_at"],
        tag_ids=tags_map.get(node_id, []),
        creator_name=full["creator_name"],
        creator_sub=full["creator_sub"],
        status=full["status"],
        visibility=full["visibility"],
        source_system=full.get("source_system"),
        source_id=full.get("source_id"),
        source_part=full.get("source_part"),
        source_url=full.get("source_url"),
        source_linked_at=full.get("source_linked_at"),
        source_linked_by=full.get("source_linked_by"),
        frozen=is_frozen(full["status"]),
        source_item=is_source_item(full.get("data_type")),
    )


def _check_source_content_edit(row, user: dict) -> None:
    """Content of a source-linked node is owned by that source."""
    if row.get("source_system") and ROLE_EDIT_ANY not in user.get("roles", []):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Content is managed by the linked source application",
        )


def _embedded_type(content: Any) -> Optional[str]:
    if isinstance(content, dict):
        value = content.get("type")
        if isinstance(value, str):
            return value
    return None


def _deep_merge(base: Any, updates: dict) -> Any:
    if not isinstance(base, dict):
        return updates
    result = base.copy()
    for key, value in updates.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result
