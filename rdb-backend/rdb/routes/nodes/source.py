"""Source-link endpoints backed by RDB tables and content-type descriptors."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Query, status
from asyncpg.connection import Connection

from tc.auth.permissions import ROLE_EDIT_ANY, ROLE_REVIEW, check_edit_node
from tc.auth.provider import get_current_user, get_optional_user
from tc.db.connection import get_db
from tc.services.nodes import load_tags_map
from rdb.content_types.registry import (
    SOURCE_ITEM,
    all_descriptors,
    get_descriptor,
    is_source_item,
    resolve_source_type,
)
from rdb.models.node import (
    NodeSourceUpdate,
    RdbNodeMetaList,
    RdbNodeStateRead,
)
from rdb.routes.nodes.state import _state, get_node_state
from rdb.services.nodes import (
    RDB_NODE_COLUMNS,
    RDB_NODE_FROM,
    is_frozen,
    reindex_node_fields,
    row_to_rdb_meta,
)
from rdb.settings import rdb_settings

router = APIRouter(prefix="/nodes")


@router.get("/source-candidates", response_model=RdbNodeMetaList)
async def list_source_candidates(
    source_system: Optional[str] = Query(None),
    q: str = Query(""),
    page_size: int = Query(20, ge=1, le=100),
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Unlinked Source Items the caller may attach to a source resource."""
    types = [SOURCE_ITEM.type]
    types += [
        descriptor.type
        for descriptor in all_descriptors()
        if descriptor.source_system
        and (source_system is None or descriptor.source_system == source_system)
    ]
    types = list(dict.fromkeys(types))

    args: list = [types]
    clauses = [
        "s.node_id IS NULL",
        "d.data_type = ANY($1::text[])",
    ]
    if ROLE_EDIT_ANY not in user.get("roles", []):
        args.append(user["sub"])
        clauses.append(f"n.creator_sub = ${len(args)}")
    if q.strip():
        args.append(f"%{q.strip()}%")
        idx = len(args)
        clauses.append(f"(n.title ILIKE ${idx} OR n.description ILIKE ${idx})")

    args.append(page_size)
    rows = await conn.fetch(
        f"""SELECT {RDB_NODE_COLUMNS} {RDB_NODE_FROM}
            WHERE {' AND '.join(clauses)}
            ORDER BY n.updated_at DESC
            LIMIT ${len(args)}""",
        *args,
    )
    tags_map = await load_tags_map(conn, [row["id"] for row in rows])
    return RdbNodeMetaList(
        items=[row_to_rdb_meta(row, tags_map.get(row["id"], [])) for row in rows],
        total=len(rows),
    )


@router.get("/push-candidates", response_model=RdbNodeMetaList)
async def list_push_candidates(
    q: str = Query(""),
    data_type: Optional[str] = Query(None),
    page_size: int = Query(20, ge=1, le=100),
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Editable, non-frozen nodes a source application may push content into."""
    args: list = []
    clauses = [
        "d.data_type IS NOT NULL",
        "s.node_id IS NULL",
    ]
    if rdb_settings.frozen_status_set:
        args.append(sorted(rdb_settings.frozen_status_set))
        clauses.append(f"n.status <> ALL(${len(args)}::text[])")

    if ROLE_EDIT_ANY not in user.get("roles", []):
        args.append(user["sub"])
        clauses.append(f"n.creator_sub = ${len(args)}")

    source_types = [
        descriptor.type
        for descriptor in all_descriptors()
        if descriptor.source_system
    ]
    if source_types:
        args.append(source_types)
        clauses.append(f"d.data_type <> ALL(${len(args)}::text[])")

    if data_type:
        args.append([SOURCE_ITEM.type, data_type])
        clauses.append(f"d.data_type = ANY(${len(args)}::text[])")

    if q.strip():
        args.append(f"%{q.strip()}%")
        idx = len(args)
        clauses.append(f"(n.title ILIKE ${idx} OR n.description ILIKE ${idx})")

    args.append(page_size)
    rows = await conn.fetch(
        f"""SELECT {RDB_NODE_COLUMNS} {RDB_NODE_FROM}
            WHERE {' AND '.join(clauses)}
            ORDER BY n.updated_at DESC
            LIMIT ${len(args)}""",
        *args,
    )
    tags_map = await load_tags_map(conn, [row["id"] for row in rows])
    return RdbNodeMetaList(
        items=[row_to_rdb_meta(row, tags_map.get(row["id"], [])) for row in rows],
        total=len(rows),
    )


@router.get("/{node_id}/source", response_model=RdbNodeStateRead)
async def get_node_source(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user=Depends(get_optional_user),
):
    return await get_node_state(node_id, conn, user)


@router.put("/{node_id}/source", response_model=RdbNodeStateRead)
async def attach_node_source(
    node_id: UUID,
    body: NodeSourceUpdate,
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    target_type = body.data_type or resolve_source_type(
        body.source_system, body.source_part
    )
    if not target_type:
        raise HTTPException(
            status_code=400,
            detail="data_type is required for this source",
        )
    descriptor = get_descriptor(target_type)
    if descriptor is None:
        raise HTTPException(status_code=400, detail="Unknown data type")
    if descriptor.source_system != body.source_system:
        raise HTTPException(
            status_code=400,
            detail=f"Data type '{target_type}' is not managed by '{body.source_system}'",
        )

    async with conn.transaction():
        existing = await conn.fetchrow(
            """SELECT n.creator_sub, n.status,
                      d.data_type, d.content,
                      s.source_system, s.source_id, s.source_part
               FROM nodes n
               LEFT JOIN rdb_contents d ON d.node_id=n.id
               LEFT JOIN rdb_source_links s ON s.node_id=n.id
               WHERE n.id=$1 FOR UPDATE OF n""",
            node_id,
        )
        if existing is None:
            raise HTTPException(status_code=404, detail="Node not found")
        check_edit_node(user, existing.get("creator_sub"))

        if is_frozen(existing.get("status")):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Node is frozen and cannot be linked",
            )

        same_source = (
            existing.get("source_system") == body.source_system
            and existing.get("source_id") == body.source_id
            and existing.get("source_part") == body.source_part
        )
        if existing.get("source_system") is not None:
            if not same_source:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Node is already linked to another source",
                )
            if (
                existing.get("data_type") != target_type
                and not is_source_item(existing.get("data_type"))
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Node is already linked to another content type",
                )
        elif (
            existing.get("data_type") != target_type
            and not is_source_item(existing.get("data_type"))
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Node must be a Source Item or already have type "
                    f"'{target_type}' before linking"
                ),
            )

        try:
            await conn.execute(
                """INSERT INTO rdb_source_links
                       (node_id, source_system, source_id, source_part,
                        source_url, source_linked_at, source_linked_by)
                   VALUES ($1, $2, $3, $4, $5, NOW(), $6)
                   ON CONFLICT (node_id) DO UPDATE
                   SET source_system = EXCLUDED.source_system,
                       source_id = EXCLUDED.source_id,
                       source_part = EXCLUDED.source_part,
                       source_url = EXCLUDED.source_url,
                       source_linked_at = NOW(),
                       source_linked_by = EXCLUDED.source_linked_by""",
                node_id,
                body.source_system,
                body.source_id,
                body.source_part,
                body.source_url,
                user.get("sub") or "",
            )
        except asyncpg.exceptions.UniqueViolationError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Source is already linked to another node",
            )

        if existing.get("data_type") != target_type:
            await conn.execute(
                """INSERT INTO rdb_contents (node_id, data_type, content)
                   VALUES ($1, $2, '{}'::jsonb)
                   ON CONFLICT (node_id) DO UPDATE
                   SET data_type = EXCLUDED.data_type""",
                node_id,
                target_type,
            )
            await reindex_node_fields(
                conn, node_id, existing.get("content") or {}, target_type
            )

        row = await conn.fetchrow(
            f"""SELECT {RDB_NODE_COLUMNS} {RDB_NODE_FROM} WHERE n.id=$1""",
            node_id,
        )

    return await _state(conn, row)


@router.delete("/{node_id}/source", response_model=RdbNodeStateRead)
async def detach_node_source(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    async with conn.transaction():
        existing = await conn.fetchrow(
            """SELECT n.creator_sub, n.status,
                      d.data_type, d.content,
                      s.source_system
               FROM nodes n
               LEFT JOIN rdb_contents d ON d.node_id=n.id
               LEFT JOIN rdb_source_links s ON s.node_id=n.id
               WHERE n.id=$1 FOR UPDATE OF n""",
            node_id,
        )
        if existing is None:
            raise HTTPException(status_code=404, detail="Node not found")
        check_edit_node(user, existing.get("creator_sub"))

        if existing.get("source_system") is None:
            raise HTTPException(status_code=404, detail="Node has no source link")
        if (
            is_frozen(existing.get("status"))
            or existing["status"] != "draft"
        ) and ROLE_REVIEW not in user.get("roles", []):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only reviewers can unlink a node that is not editable",
            )

        descriptor = get_descriptor(existing.get("data_type"))
        revert_type = (
            SOURCE_ITEM.type
            if descriptor and descriptor.source_system == existing["source_system"]
            else None
        )

        await conn.execute(
            "DELETE FROM rdb_source_links WHERE node_id=$1", node_id
        )
        if revert_type is not None:
            await conn.execute(
                """INSERT INTO rdb_contents (node_id, data_type, content)
                   VALUES ($1, $2, '{}'::jsonb)
                   ON CONFLICT (node_id) DO UPDATE
                   SET data_type = EXCLUDED.data_type""",
                node_id,
                revert_type,
            )
            await reindex_node_fields(
                conn, node_id, existing.get("content") or {}, revert_type
            )

        row = await conn.fetchrow(
            f"""SELECT {RDB_NODE_COLUMNS} {RDB_NODE_FROM} WHERE n.id=$1""",
            node_id,
        )

    return await _state(conn, row)
