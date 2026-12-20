"""Client and category management."""

from __future__ import annotations

import asyncpg
from asyncpg.connection import Connection
from fastapi import APIRouter, Depends, HTTPException, Query, status

from metahub.auth.permissions import require_admin, require_edit
from metahub.auth.provider import get_current_user
from metahub.db.connection import get_db
from metahub.models.clients import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ClientCreate,
    ClientRead,
    ClientUpdate,
)
from metahub.services.catalog import (
    bump_revision,
    category_from_row,
    client_from_row,
)
from metahub.services.catalog import get_category_or_404

router = APIRouter()

_CLIENT_SELECT = """
    SELECT c.id, c.key, c.name, c.host, c.ui_url, c.created_at, c.updated_at,
           (SELECT COUNT(*) FROM categories ca WHERE ca.client_id = c.id)
               AS category_count,
           (SELECT COUNT(*) FROM tags t
            JOIN categories ca ON ca.id = t.category_id
            WHERE ca.client_id = c.id) AS tag_count,
           (SELECT COUNT(*) FROM bindings b WHERE b.client_id = c.id)
               AS binding_count
    FROM clients c
"""

_CATEGORY_SELECT = """
    SELECT c.id, c.ref, c.client_id, c.name, c.created_at, c.updated_at,
           (SELECT COUNT(*) FROM tags t WHERE t.category_id = c.id)
               AS tag_count
    FROM categories c
"""


@router.get("/clients", response_model=list[ClientRead])
async def list_clients(
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    rows = await conn.fetch(f"{_CLIENT_SELECT} ORDER BY c.name, c.id")
    return [client_from_row(row) for row in rows]


@router.get("/clients/{client_id}", response_model=ClientRead)
async def get_client(
    client_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    row = await conn.fetchrow(f"{_CLIENT_SELECT} WHERE c.id = $1", client_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return client_from_row(row)


@router.post("/clients", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
async def create_client(
    body: ClientCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    try:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                INSERT INTO clients (key, name, host, ui_url)
                VALUES ($1, $2, $3, $4)
                RETURNING id
                """,
                body.key,
                body.name,
                body.host,
                body.ui_url,
            )
            await bump_revision(conn)
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A client with this key already exists",
        )
    result = await conn.fetchrow(f"{_CLIENT_SELECT} WHERE c.id = $1", row["id"])
    return client_from_row(result)


@router.patch("/clients/{client_id}", response_model=ClientRead)
async def update_client(
    client_id: int,
    body: ClientUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    existing = await conn.fetchrow("SELECT id FROM clients WHERE id = $1", client_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Client not found")

    sets: list[str] = []
    args: list = []

    def add(field: str, value) -> None:
        args.append(value)
        sets.append(f"{field} = ${len(args)}")

    for field in ("key", "name", "host", "ui_url"):
        if field in body.model_fields_set:
            add(field, getattr(body, field))

    if sets:
        sets.append("updated_at = CURRENT_TIMESTAMP")
        args.append(client_id)
        try:
            async with conn.transaction():
                await conn.execute(
                    f"UPDATE clients SET {', '.join(sets)} WHERE id = ${len(args)}",
                    *args,
                )
                await bump_revision(conn)
        except asyncpg.UniqueViolationError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A client with this key already exists",
            )

    row = await conn.fetchrow(f"{_CLIENT_SELECT} WHERE c.id = $1", client_id)
    return client_from_row(row)


@router.delete("/clients/{client_id}")
async def delete_client(
    client_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    existing = await conn.fetchrow("SELECT id FROM clients WHERE id = $1", client_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Client not found")

    category_count = await conn.fetchval(
        "SELECT COUNT(*) FROM categories WHERE client_id = $1", client_id
    )
    binding_count = await conn.fetchval(
        "SELECT COUNT(*) FROM bindings WHERE client_id = $1", client_id
    )
    if category_count or binding_count:
        detail = (
            "Client still has "
            + ", ".join(
                part
                for part in (
                    f"{category_count} categories" if category_count else "",
                    f"{binding_count} bindings" if binding_count else "",
                )
                if part
            )
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    async with conn.transaction():
        await conn.execute("DELETE FROM clients WHERE id = $1", client_id)
        await bump_revision(conn)
    return {"status": "deleted"}


@router.get("/categories", response_model=list[CategoryRead])
async def list_categories(
    client_id: int | None = Query(None),
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    if client_id is not None:
        rows = await conn.fetch(
            f"{_CATEGORY_SELECT} WHERE c.client_id = $1 ORDER BY c.name, c.id",
            client_id,
        )
    else:
        rows = await conn.fetch(
            f"{_CATEGORY_SELECT} ORDER BY c.client_id, c.name, c.id"
        )
    return [category_from_row(row) for row in rows]


@router.get(
    "/clients/{client_id}/categories", response_model=list[CategoryRead]
)
async def list_client_categories(
    client_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    exists = await conn.fetchval("SELECT 1 FROM clients WHERE id = $1", client_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Client not found")
    rows = await conn.fetch(
        f"{_CATEGORY_SELECT} WHERE c.client_id = $1 ORDER BY c.name, c.id",
        client_id,
    )
    return [category_from_row(row) for row in rows]


@router.post(
    "/clients/{client_id}/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    client_id: int,
    body: CategoryCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    exists = await conn.fetchval("SELECT 1 FROM clients WHERE id = $1", client_id)
    if not exists:
        raise HTTPException(status_code=404, detail="Client not found")
    try:
        async with conn.transaction():
            row = await conn.fetchrow(
                """
                INSERT INTO categories (client_id, name)
                VALUES ($1, $2)
                RETURNING id
                """,
                client_id,
                body.name,
            )
            await bump_revision(conn)
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists for this client",
        )
    return await get_category_or_404(conn, row["id"])


@router.patch("/categories/{category_id}", response_model=CategoryRead)
async def update_category(
    category_id: int,
    body: CategoryUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    try:
        async with conn.transaction():
            result = await conn.execute(
                """
                UPDATE categories
                SET name = $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
                """,
                body.name,
                category_id,
            )
            if result == "UPDATE 0":
                raise HTTPException(status_code=404, detail="Category not found")
            await bump_revision(conn)
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists for this client",
        )
    return await get_category_or_404(conn, category_id)


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_admin),
):
    existing = await conn.fetchrow(
        "SELECT id, name FROM categories WHERE id = $1", category_id
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Category not found")
    tag_count = await conn.fetchval(
        "SELECT COUNT(*) FROM tags WHERE category_id = $1", category_id
    )
    if tag_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category still contains {tag_count} tags",
        )
    async with conn.transaction():
        await conn.execute("DELETE FROM categories WHERE id = $1", category_id)
        await bump_revision(conn)
    return {"status": "deleted"}
