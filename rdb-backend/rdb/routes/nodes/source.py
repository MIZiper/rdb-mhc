"""Source-link endpoints backed by RDB content-type descriptors."""

from __future__ import annotations

from uuid import UUID

import asyncpg
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from asyncpg.connection import Connection

from tc.auth.permissions import ROLE_EDIT_ANY, ROLE_REVIEW, check_edit_node
from tc.auth.provider import get_current_user, get_optional_user
from tc.db.connection import get_db
from rdb.content_types.registry import (
    SOURCE_ITEM,
    all_descriptors,
    get_descriptor,
    is_source_item,
    resolve_source_type,
)
from rdb.services.nodes import reindex_node_fields
from tc.models import NodeMetaList
from tc.models.node import NodeSourceUpdate, NodeStateRead
from tc.routes.nodes.state import (
    _STATE_COLUMNS,
    _state,
    get_node_state,
)
from tc.services.nodes import (
    NODE_META_COLUMNS,
    is_frozen,
    load_tags_map,
    row_to_meta,
)
from tc.settings import settings

router = APIRouter(prefix="/nodes")


@router.get("/source-candidates", response_model=NodeMetaList)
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
        "n.source_system IS NULL",
        "n.content_type = ANY($1::text[])",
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
        f"""SELECT {NODE_META_COLUMNS} FROM nodes n
            WHERE {' AND '.join(clauses)}
            ORDER BY n.updated_at DESC
            LIMIT ${len(args)}""",
        *args,
    )
    tags_map = await load_tags_map(conn, [row["id"] for row in rows])
    return NodeMetaList(
        items=[row_to_meta(row, tags_map.get(row["id"], [])) for row in rows],
        total=len(rows),
    )


@router.get("/push-candidates", response_model=NodeMetaList)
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
        "n.content_type IS NOT NULL",
        "n.source_system IS NULL",
    ]
    if settings.frozen_status_set:
        args.append(sorted(settings.frozen_status_set))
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
        clauses.append(f"n.content_type <> ALL(${len(args)}::text[])")

    if data_type:
        args.append([SOURCE_ITEM.type, data_type])
        clauses.append(f"n.content_type = ANY(${len(args)}::text[])")

    if q.strip():
        args.append(f"%{q.strip()}%")
        idx = len(args)
        clauses.append(f"(n.title ILIKE ${idx} OR n.description ILIKE ${idx})")

    args.append(page_size)
    rows = await conn.fetch(
        f"""SELECT {NODE_META_COLUMNS} FROM nodes n
            WHERE {' AND '.join(clauses)}
            ORDER BY n.updated_at DESC
            LIMIT ${len(args)}""",
        *args,
    )
    tags_map = await load_tags_map(conn, [row["id"] for row in rows])
    return NodeMetaList(
        items=[row_to_meta(row, tags_map.get(row["id"], [])) for row in rows],
        total=len(rows),
    )


@router.get("/{node_id}/source", response_model=NodeStateRead)
async def get_node_source(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user=Depends(get_optional_user),
):
    return await get_node_state(node_id, conn, user)


@router.put("/{node_id}/source", response_model=NodeStateRead)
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
            """SELECT creator_sub, source_system, source_id, source_part,
                      content_type, content, status
               FROM nodes WHERE id=$1 FOR UPDATE""",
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
            existing["source_system"] == body.source_system
            and existing["source_id"] == body.source_id
            and existing["source_part"] == body.source_part
        )
        if existing.get("source_system") is not None:
            if not same_source:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Node is already linked to another source",
                )
            if (
                existing.get("content_type") != target_type
                and not is_source_item(existing.get("content_type"))
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Node is already linked to another content type",
                )
        elif (
            existing.get("content_type") != target_type
            and not is_source_item(existing.get("content_type"))
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Node must be a Source Item or already have type "
                    f"'{target_type}' before linking"
                ),
            )

        try:
            row = await conn.fetchrow(
                f"""UPDATE nodes
                    SET source_system=$1, source_id=$2, source_part=$3,
                        source_url=$4, content_type=$5,
                        source_linked_at=NOW(), source_linked_by=$6
                    WHERE id=$7
                    RETURNING {_STATE_COLUMNS}""",
                body.source_system,
                body.source_id,
                body.source_part,
                body.source_url,
                target_type,
                user.get("sub") or "",
                node_id,
            )
        except asyncpg.exceptions.UniqueViolationError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Source is already linked to another node",
            )

        if existing.get("content_type") != target_type:
            await reindex_node_fields(
                conn, node_id, existing.get("content"), target_type
            )

    return await _state(conn, row)


@router.delete("/{node_id}/source", response_model=NodeStateRead)
async def detach_node_source(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    async with conn.transaction():
        existing = await conn.fetchrow(
            """SELECT creator_sub, status, source_system, content_type, content
               FROM nodes WHERE id=$1 FOR UPDATE""",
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

        descriptor = get_descriptor(existing.get("content_type"))
        revert_type = (
            SOURCE_ITEM.type
            if descriptor and descriptor.source_system == existing["source_system"]
            else None
        )

        row = await conn.fetchrow(
            f"""UPDATE nodes
                SET source_system=NULL, source_id=NULL, source_part=NULL,
                    source_url=NULL, source_linked_at=NULL, source_linked_by=NULL,
                    content_type=COALESCE($2::varchar, content_type)
                WHERE id=$1
                RETURNING {_STATE_COLUMNS}""",
            node_id,
            revert_type,
        )

        if revert_type is not None:
            await reindex_node_fields(
                conn, node_id, existing.get("content"), revert_type
            )

    return await _state(conn, row)
