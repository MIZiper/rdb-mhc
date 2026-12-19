"""Publication state endpoints.

Status changes remain owned by TC reviewers. Source linking is part of the
RDB extension because it validates against content-type descriptors.
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from asyncpg.connection import Connection

from tc.auth.permissions import can_see_node, check_status_transition
from tc.auth.provider import get_current_user, get_optional_user
from tc.db.connection import get_db
from tc.models.node import NodeStateRead, NodeStatusUpdate
from tc.services.nodes import is_frozen, is_source_item, load_tags_map

router = APIRouter(prefix="/nodes")

_STATE_COLUMNS = """id, title, description, content_type, status, updated_at,
                    source_system, source_id, source_part, source_url,
                    source_linked_at, source_linked_by"""


def _can_see_row(row, user: Optional[dict]) -> bool:
    if user is None:
        return row["visibility"] == "public"
    return can_see_node(
        user.get("roles", []),
        row["visibility"],
        row["creator_sub"],
        user["sub"],
    )


async def _state(conn: Connection, row) -> NodeStateRead:
    tags_map = await load_tags_map(conn, [row["id"]])
    return NodeStateRead(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        data_type=row.get("content_type"),
        status=row["status"],
        updated_at=row["updated_at"],
        tag_ids=tags_map.get(row["id"], []),
        source_system=row.get("source_system"),
        source_id=row.get("source_id"),
        source_part=row.get("source_part"),
        source_url=row.get("source_url"),
        source_linked_at=row.get("source_linked_at"),
        source_linked_by=row.get("source_linked_by"),
        frozen=is_frozen(row.get("status")),
        source_item=is_source_item(row.get("content_type")),
    )


@router.get("/{node_id}/state", response_model=NodeStateRead)
async def get_node_state(
    node_id: UUID,
    conn: Connection = Depends(get_db),
    user=Depends(get_optional_user),
):
    row = await conn.fetchrow(
        f"SELECT {_STATE_COLUMNS}, creator_sub, visibility FROM nodes WHERE id=$1",
        node_id,
    )
    if row is None or not _can_see_row(row, user):
        raise HTTPException(status_code=404, detail="Node not found")
    return await _state(conn, row)


@router.patch("/{node_id}/state", response_model=NodeStateRead)
async def update_node_state(
    node_id: UUID,
    body: NodeStatusUpdate,
    conn: Connection = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    async with conn.transaction():
        existing = await conn.fetchrow(
            "SELECT creator_sub, status FROM nodes WHERE id=$1 FOR UPDATE",
            node_id,
        )
        if existing is None:
            raise HTTPException(status_code=404, detail="Node not found")
        check_status_transition(
            user, existing.get("creator_sub"), existing["status"], body.status
        )
        row = await conn.fetchrow(
            f"""UPDATE nodes SET status=$1, updated_at=NOW()
                WHERE id=$2 RETURNING {_STATE_COLUMNS}""",
            body.status,
            node_id,
        )
    return await _state(conn, row)
