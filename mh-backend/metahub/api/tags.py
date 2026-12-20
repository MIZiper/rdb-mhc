"""Tag catalog CRUD and snapshot endpoint."""

from __future__ import annotations

import asyncpg
from asyncpg.connection import Connection
from fastapi import APIRouter, Depends, HTTPException, Query, status

from metahub.auth.permissions import require_admin, require_edit
from metahub.auth.provider import (
    get_current_user,
    require_snapshot_access,
)
from metahub.db.connection import get_db
from metahub.models.tags import (
    CatalogSnapshot,
    TagCreate,
    TagDescendant,
    TagRead,
    TagUpdate,
)
from metahub.services.catalog import (
    bump_revision,
    build_snapshot,
    get_tag_or_404,
    tag_from_row,
    would_create_cycle,
)

router = APIRouter(prefix="/tags")

_TAG_SELECT = """
    SELECT t.id, t.ref, t.name, t.category_id, t.parent_id, t.exposed,
           t.created_at, t.updated_at,
           (SELECT COUNT(*) FROM bindings b WHERE b.tag_id = t.id)
               AS binding_count
    FROM tags t
"""


@router.get("/snapshot", response_model=CatalogSnapshot)
async def get_snapshot(
    client: str | None = Query(None, description="Optional client key filter"),
    conn: Connection = Depends(get_db),
    _user=Depends(require_snapshot_access),
):
    return await build_snapshot(conn, client)


@router.get("", response_model=list[TagRead])
async def list_tags(
    category_id: int | None = Query(None),
    client_id: int | None = Query(None),
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    conditions: list[str] = []
    args: list = []
    if category_id is not None:
        args.append(category_id)
        conditions.append(f"t.category_id = ${len(args)}")
    if client_id is not None:
        args.append(client_id)
        conditions.append(
            f"t.category_id IN (SELECT id FROM categories WHERE client_id = ${len(args)})"
        )
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await conn.fetch(
        f"{_TAG_SELECT} {where} ORDER BY t.category_id, t.id", *args
    )
    return [tag_from_row(row) for row in rows]


@router.get("/with-parent", response_model=list[TagRead])
async def list_tags_with_parent(
    category_id: int = Query(...),
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    rows = await conn.fetch(
        f"{_TAG_SELECT} WHERE t.category_id = $1 ORDER BY t.id", category_id
    )
    return [tag_from_row(row) for row in rows]


@router.post(
    "/categories/{category_id}/tags",
    response_model=TagRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_tag(
    category_id: int,
    body: TagCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    category = await conn.fetchrow(
        "SELECT id FROM categories WHERE id = $1", category_id
    )
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")

    if body.parent_id is not None:
        parent = await conn.fetchrow(
            "SELECT id, category_id FROM tags WHERE id = $1", body.parent_id
        )
        if parent is None:
            raise HTTPException(status_code=400, detail="Unknown parent tag")
        if parent["category_id"] != category_id:
            raise HTTPException(
                status_code=400,
                detail="Parent tag must belong to the same category",
            )

    try:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                INSERT INTO tags (category_id, parent_id, name, exposed)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                category_id,
                body.parent_id,
                body.name,
                body.exposed,
            )
            await bump_revision(conn)
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A tag with this name already exists under the same parent",
        )
    return await get_tag_or_404(conn, row["id"])


@router.patch("/{tag_id}", response_model=TagRead)
async def update_tag(
    tag_id: int,
    body: TagUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    existing = await conn.fetchrow(
        "SELECT id, category_id FROM tags WHERE id = $1", tag_id
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Tag not found")

    sets: list[str] = []
    args: list = []

    def add(field: str, value) -> None:
        args.append(value)
        sets.append(f"{field} = ${len(args)}")

    if body.name is not None:
        add("name", body.name)
    if body.exposed is not None:
        add("exposed", body.exposed)

    if "parent_id" in body.model_fields_set:
        parent_id = body.parent_id
        if parent_id is not None:
            if parent_id == tag_id:
                raise HTTPException(
                    status_code=400, detail="A tag cannot be its own parent"
                )
            parent = await conn.fetchrow(
                "SELECT id, category_id FROM tags WHERE id = $1", parent_id
            )
            if parent is None:
                raise HTTPException(status_code=400, detail="Unknown parent tag")
            if parent["category_id"] != existing["category_id"]:
                raise HTTPException(
                    status_code=400,
                    detail="Parent tag must belong to the same category",
                )
            if await would_create_cycle(conn, tag_id, parent_id):
                raise HTTPException(
                    status_code=400,
                    detail="Tag hierarchy cannot contain a cycle",
                )
        add("parent_id", parent_id)

    if sets:
        sets.append("updated_at = CURRENT_TIMESTAMP")
        args.append(tag_id)
        try:
            async with conn.transaction():
                await conn.execute(
                    f"UPDATE tags SET {', '.join(sets)} WHERE id = ${len(args)}",
                    *args,
                )
                await bump_revision(conn)
        except asyncpg.UniqueViolationError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A tag with this name already exists under the same parent",
            )
    return await get_tag_or_404(conn, tag_id)


@router.delete("/{tag_id}")
async def delete_tag(
    tag_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    existing = await conn.fetchrow(
        "SELECT id, name FROM tags WHERE id = $1", tag_id
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Tag not found")

    child_count = await conn.fetchval(
        "SELECT COUNT(*) FROM tags WHERE parent_id = $1", tag_id
    )
    binding_count = await conn.fetchval(
        "SELECT COUNT(*) FROM bindings WHERE tag_id = $1 OR $1 = ANY(node_tag_ids)",
        tag_id,
    )
    if child_count or binding_count:
        parts = []
        if child_count:
            parts.append(f"{child_count} child tags")
        if binding_count:
            parts.append(f"{binding_count} bindings")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tag still has " + " and ".join(parts),
        )

    async with conn.transaction():
        await conn.execute("DELETE FROM tags WHERE id = $1", tag_id)
        await bump_revision(conn)
    return {"status": "deleted"}


@router.get("/{tag_id}/children", response_model=list[int])
async def get_tag_children(
    tag_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    exists = await conn.fetchval("SELECT 1 FROM tags WHERE id = $1", tag_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Tag not found")
    rows = await conn.fetch(
        "SELECT id FROM tags WHERE parent_id = $1 ORDER BY id", tag_id
    )
    return [row["id"] for row in rows]


@router.get("/{tag_id}/descendants", response_model=list[TagDescendant])
async def get_tag_descendants(
    tag_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    exists = await conn.fetchval("SELECT 1 FROM tags WHERE id = $1", tag_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Tag not found")
    rows = await conn.fetch(
        """
        WITH RECURSIVE descendants AS (
            SELECT id, name, parent_id, 1 AS depth
            FROM tags WHERE parent_id = $1
            UNION ALL
            SELECT t.id, t.name, t.parent_id, d.depth + 1
            FROM tags t
            JOIN descendants d ON t.parent_id = d.id
            WHERE d.depth < 100
        )
        SELECT DISTINCT id, name, parent_id FROM descendants ORDER BY id
        """,
        tag_id,
    )
    return [
        TagDescendant(id=row["id"], name=row["name"], parent_id=row["parent_id"])
        for row in rows
    ]
