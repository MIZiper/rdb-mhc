"""Tag bindings to downstream nodes."""

from __future__ import annotations

import asyncpg
from asyncpg.connection import Connection
from fastapi import APIRouter, Depends, HTTPException, Query, status

from metahub.auth.permissions import require_admin, require_edit
from metahub.auth.provider import get_current_user
from metahub.db.connection import get_db
from metahub.models.bindings import (
    BindingCreate,
    BindingList,
    BindingRead,
    BindingUpdate,
)
from metahub.services.catalog import validate_tag_ids

router = APIRouter(prefix="/bindings")

_BINDING_SELECT = """
    SELECT id, tag_id, client_id, client_node_id, node_tag_ids,
           description, link, created_at, updated_at
    FROM bindings
"""


def _binding_from_row(row) -> BindingRead:
    return BindingRead(
        id=row["id"],
        tag_id=row["tag_id"],
        client_id=row["client_id"],
        client_node_id=row["client_node_id"],
        node_tag_ids=list(row["node_tag_ids"] or []),
        description=row["description"],
        link=row["link"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def _validate_refs(
    conn: Connection,
    *,
    tag_id: int,
    client_id: int,
    node_tag_ids: list[int],
) -> list[int]:
    tag_exists = await conn.fetchval("SELECT 1 FROM tags WHERE id = $1", tag_id)
    if not tag_exists:
        raise HTTPException(status_code=400, detail="Unknown tag_id")
    client_exists = await conn.fetchval(
        "SELECT 1 FROM clients WHERE id = $1", client_id
    )
    if not client_exists:
        raise HTTPException(status_code=400, detail="Unknown client_id")
    return await validate_tag_ids(conn, node_tag_ids)


@router.get("", response_model=BindingList)
async def list_bindings(
    client_id: int | None = Query(None),
    tag_id: int | None = Query(None),
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    conditions: list[str] = []
    args: list = []
    if client_id is not None:
        args.append(client_id)
        conditions.append(f"client_id = ${len(args)}")
    if tag_id is not None:
        args.append(tag_id)
        conditions.append(f"tag_id = ${len(args)}")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await conn.fetch(
        f"{_BINDING_SELECT} {where} ORDER BY id", *args
    )
    items = [_binding_from_row(row) for row in rows]
    return BindingList(items=items, total=len(items))


@router.get("/{binding_id}", response_model=BindingRead)
async def get_binding(
    binding_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    row = await conn.fetchrow(f"{_BINDING_SELECT} WHERE id = $1", binding_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return _binding_from_row(row)


@router.post("", response_model=BindingRead, status_code=status.HTTP_201_CREATED)
async def create_binding(
    body: BindingCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    node_tag_ids = await _validate_refs(
        conn,
        tag_id=body.tag_id,
        client_id=body.client_id,
        node_tag_ids=body.node_tag_ids,
    )
    try:
        row = await conn.fetchrow(
            """
            INSERT INTO bindings
                (tag_id, client_id, client_node_id, node_tag_ids, description, link)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING id
            """,
            body.tag_id,
            body.client_id,
            body.client_node_id,
            node_tag_ids,
            body.description,
            body.link,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This tag is already bound to that node",
        )
    created = await conn.fetchrow(f"{_BINDING_SELECT} WHERE id = $1", row["id"])
    return _binding_from_row(created)


@router.patch("/{binding_id}", response_model=BindingRead)
async def update_binding(
    binding_id: int,
    body: BindingUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    existing = await conn.fetchrow(
        f"{_BINDING_SELECT} WHERE id = $1", binding_id
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Binding not found")

    tag_id = body.tag_id if body.tag_id is not None else existing["tag_id"]
    client_id = (
        body.client_id if body.client_id is not None else existing["client_id"]
    )
    client_node_id = (
        body.client_node_id
        if body.client_node_id is not None
        else existing["client_node_id"]
    )
    node_tag_ids = (
        body.node_tag_ids
        if body.node_tag_ids is not None
        else list(existing["node_tag_ids"] or [])
    )
    node_tag_ids = await _validate_refs(
        conn,
        tag_id=tag_id,
        client_id=client_id,
        node_tag_ids=node_tag_ids,
    )

    description = (
        body.description
        if "description" in body.model_fields_set
        else existing["description"]
    )
    link = body.link if "link" in body.model_fields_set else existing["link"]

    try:
        await conn.execute(
            """
            UPDATE bindings
            SET tag_id = $1,
                client_id = $2,
                client_node_id = $3,
                node_tag_ids = $4,
                description = $5,
                link = $6,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $7
            """,
            tag_id,
            client_id,
            client_node_id,
            node_tag_ids,
            description,
            link,
            binding_id,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This tag is already bound to that node",
        )
    row = await conn.fetchrow(f"{_BINDING_SELECT} WHERE id = $1", binding_id)
    return _binding_from_row(row)


@router.delete("/{binding_id}")
async def delete_binding(
    binding_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    result = await conn.execute("DELETE FROM bindings WHERE id = $1", binding_id)
    if result == "DELETE 0":
        raise HTTPException(status_code=404, detail="Binding not found")
    return {"status": "deleted"}
