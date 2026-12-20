"""Tag catalog endpoints backed by TC's local mirror.

The frontend and node queries talk only to these endpoints. The configured
provider (local or MetaHub) only supplies/syncs the catalog.
"""

from __future__ import annotations

from typing import Optional

from asyncpg.connection import Connection
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from tc.auth.permissions import ROLE_EDIT_ANY
from tc.auth.provider import get_current_user, is_configured
from tc.db.connection import get_db
from tc.models.tag import (
    TagCategoryCreate,
    TagCategoryRead,
    TagCategoryUpdate,
    TagCreate,
    TagRead,
    TagResolved,
    TagUpdate,
)
from tc.services import tags as tag_service
from tc.services.tags import expand_tag_ids

router = APIRouter(prefix="/tags")


async def _require_tag_admin(user: dict = Depends(get_current_user)) -> dict:
    # Local/dev deployments without Keycloak keep the historical anonymous
    # behaviour. Once auth is configured, catalog mutations need edit_any.
    if not is_configured():
        return user
    if ROLE_EDIT_ANY not in user.get("roles", []):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{ROLE_EDIT_ANY}' required",
        )
    return user


def _row_to_tag(row) -> TagRead:
    return TagRead(
        id=row["id"],
        name=row["name"],
        parent_id=row["parent_id"],
        category_id=row["category_id"],
        exposed=row["exposed"],
        ref=row["ref"] if "ref" in row.keys() else row["external_ref"],
        state=row["state"],
    )


@router.get("/categories", response_model=list[TagCategoryRead])
async def list_categories(conn: Connection = Depends(get_db)):
    rows = await conn.fetch(
        """
        SELECT id, name, external_ref AS ref
        FROM tag_categories
        WHERE provider_id = $1 AND state = 'active'
        ORDER BY name, id
        """,
        tag_service.current_provider(),
    )
    return [
        TagCategoryRead(id=r["id"], name=r["name"], ref=r["ref"]) for r in rows
    ]


@router.get("/with-parent", response_model=list[TagRead])
async def list_tags_with_parent(
    category_id: int = Query(...),
    exposed_only: bool = Query(False),
    conn: Connection = Depends(get_db),
):
    rows = await conn.fetch(
        """
        SELECT id, name, parent_id, category_id, exposed, external_ref, state
        FROM tag_catalog
        WHERE provider_id = $1 AND category_id = $2 AND state = 'active'
          AND ($3::boolean = FALSE OR exposed = TRUE)
        ORDER BY id
        """,
        tag_service.current_provider(),
        category_id,
        exposed_only,
    )
    return [_row_to_tag(r) for r in rows]


@router.post("/resolve", response_model=list[TagResolved])
async def resolve_tags(tag_ids: list[int] = Body(...), conn: Connection = Depends(get_db)):
    if not tag_ids:
        return []
    rows = await conn.fetch(
        """
        SELECT id, name, parent_id, external_ref
        FROM tag_catalog
        WHERE id = ANY($1::int[])
        ORDER BY id
        """,
        tag_ids,
    )
    return [
        TagResolved(
            id=r["id"],
            name=r["name"],
            parent_id=r["parent_id"],
            ref=r["external_ref"],
        )
        for r in rows
    ]


@router.post("/expand", response_model=list[int])
async def expand_tags(tag_ids: list[int] = Body(...), conn: Connection = Depends(get_db)):
    return await expand_tag_ids(conn, tag_ids)


@router.get("/exposed", response_model=list[TagRead])
async def list_exposed_tags(
    category_id: Optional[int] = Query(None),
    conn: Connection = Depends(get_db),
):
    if category_id is not None:
        rows = await conn.fetch(
            """
            SELECT id, name, parent_id, category_id, exposed, external_ref, state
            FROM tag_catalog
            WHERE provider_id = $1 AND state = 'active'
              AND exposed = TRUE AND category_id = $2
            ORDER BY id
            """,
            tag_service.current_provider(),
            category_id,
        )
    else:
        rows = await conn.fetch(
            """
            SELECT id, name, parent_id, category_id, exposed, external_ref, state
            FROM tag_catalog
            WHERE provider_id = $1 AND state = 'active' AND exposed = TRUE
            ORDER BY id
            """,
            tag_service.current_provider(),
        )
    return [_row_to_tag(r) for r in rows]


@router.post("/categories", response_model=TagCategoryRead)
async def create_category(
    body: TagCategoryCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    row = await tag_service.create_local_category(conn, body.name)
    return TagCategoryRead(id=row["id"], name=row["name"], ref=row["ref"])


@router.patch("/categories/{category_id}", response_model=TagCategoryRead)
async def update_category(
    category_id: int,
    body: TagCategoryUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    row = await conn.fetchrow(
        """
        UPDATE tag_categories
        SET name = $1, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2 AND provider_id = 'local' AND state = 'active'
        RETURNING id, name, external_ref AS ref
        """,
        body.name,
        category_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Tag category not found")
    return TagCategoryRead(id=row["id"], name=row["name"], ref=row["ref"])


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    has_tags = await conn.fetchval(
        """
        SELECT 1 FROM tag_catalog
        WHERE category_id = $1 AND provider_id = 'local' AND state = 'active'
        LIMIT 1
        """,
        category_id,
    )
    if has_tags:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category still contains tags; remove or move them first",
        )
    result = await conn.execute(
        """
        UPDATE tag_categories
        SET state = 'deleted', updated_at = CURRENT_TIMESTAMP
        WHERE id = $1 AND provider_id = 'local' AND state = 'active'
        """,
        category_id,
    )
    if result == "UPDATE 0":
        raise HTTPException(status_code=404, detail="Tag category not found")
    return {"status": "deleted"}


@router.post("", response_model=TagRead)
async def create_tag(
    body: TagCreate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    if body.category_id is not None:
        exists = await conn.fetchval(
            """
            SELECT 1 FROM tag_categories
            WHERE id = $1 AND provider_id = 'local' AND state = 'active'
            """,
            body.category_id,
        )
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unknown tag category",
            )
    if body.parent_id is not None:
        exists = await conn.fetchval(
            """
            SELECT 1 FROM tag_catalog
            WHERE id = $1 AND provider_id = 'local' AND state = 'active'
            """,
            body.parent_id,
        )
        if not exists:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unknown parent tag",
            )
    row = await tag_service.create_local_tag(
        conn,
        name=body.name,
        category_id=body.category_id,
        parent_id=body.parent_id,
        exposed=body.exposed,
    )
    return TagRead(
        id=row["id"],
        name=row["name"],
        parent_id=row["parent_id"],
        category_id=row["category_id"],
        exposed=row["exposed"],
        ref=row["ref"],
        state=row["state"],
    )


@router.patch("/{tag_id}", response_model=TagRead)
async def update_tag(
    tag_id: int,
    body: TagUpdate,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    existing = await conn.fetchrow(
        """
        SELECT id FROM tag_catalog
        WHERE id = $1 AND provider_id = 'local' AND state = 'active'
        """,
        tag_id,
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Tag not found")

    sets: list[str] = []
    args: list = []
    for field in ("name", "exposed"):
        value = getattr(body, field)
        if value is not None:
            args.append(value)
            sets.append(f"{field} = ${len(args)}")

    if "parent_id" in body.model_fields_set:
        parent_id = body.parent_id
        if parent_id is not None:
            parent = await conn.fetchval(
                """
                SELECT 1 FROM tag_catalog
                WHERE id = $1 AND provider_id = 'local' AND state = 'active'
                """,
                parent_id,
            )
            if not parent:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Unknown parent tag",
                )
            if await tag_service.would_create_cycle(conn, tag_id, parent_id):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Tag hierarchy cannot contain a cycle",
                )
        args.append(parent_id)
        sets.append(f"parent_id = ${len(args)}")

    if not sets:
        row = await conn.fetchrow(
            """
            SELECT id, name, parent_id, category_id, exposed,
                   external_ref AS ref, state
            FROM tag_catalog WHERE id = $1
            """,
            tag_id,
        )
        return _row_to_tag(row)

    args.append(tag_id)
    row = await conn.fetchrow(
        f"""
        UPDATE tag_catalog
        SET {', '.join(sets)}, updated_at = CURRENT_TIMESTAMP
        WHERE id = ${len(args)}
        RETURNING id, name, parent_id, category_id, exposed,
                  external_ref AS ref, state
        """,
        *args,
    )
    return _row_to_tag(row)


@router.delete("/{tag_id}")
async def delete_tag(
    tag_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(_require_tag_admin),
):
    tag_service.require_local_provider()
    result = await conn.execute(
        """
        UPDATE tag_catalog
        SET state = 'deleted', updated_at = CURRENT_TIMESTAMP
        WHERE id = $1 AND provider_id = 'local' AND state = 'active'
        """,
        tag_id,
    )
    if result == "UPDATE 0":
        raise HTTPException(status_code=404, detail="Tag not found")
    return {"status": "deleted"}


@router.get("/{tag_id}/children", response_model=list[int])
async def get_tag_children(tag_id: int, conn: Connection = Depends(get_db)):
    rows = await conn.fetch(
        """
        SELECT id FROM tag_catalog
        WHERE parent_id = $1 AND state = 'active'
        ORDER BY id
        """,
        tag_id,
    )
    return [r["id"] for r in rows]
