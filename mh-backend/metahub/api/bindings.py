"""Tag bindings to downstream nodes with cached client-side node info."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import asyncpg
import httpx
from asyncpg.connection import Connection
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from metahub.auth.permissions import require_admin, require_edit
from metahub.auth.provider import get_current_user
from metahub.db.connection import get_db
from metahub.models.bindings import (
    BindingCreate,
    BindingList,
    BindingRead,
    BindingUpdate,
)
from metahub.services.catalog import node_url, validate_tag_ids
from metahub.services.node_info import cache_fields_from_display, fetch_node_display

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/bindings")

_BINDING_SELECT = """
    SELECT b.id, b.tag_id, b.client_id, b.client_node_id,
           b.node_title, b.description, b.node_tag_ids, b.info_updated_at,
           b.created_at, b.updated_at,
           'metahub:tag:' || t.ref::text AS tag_ref,
           c.key AS client_key, c.name AS client_name,
           c.host AS client_host, c.ui_url AS client_ui_url,
           COALESCE(
               (SELECT array_agg('metahub:tag:' || nt.ref::text ORDER BY nt.id)
                FROM tags nt WHERE nt.id = ANY(b.node_tag_ids)),
               ARRAY[]::text[]
           ) AS node_tag_refs
    FROM bindings b
    JOIN tags t ON t.id = b.tag_id
    JOIN clients c ON c.id = b.client_id
"""


def _binding_from_row(row) -> BindingRead:
    return BindingRead(
        id=row["id"],
        tag_id=row["tag_id"],
        tag_ref=row["tag_ref"],
        client_id=row["client_id"],
        client_key=row["client_key"],
        client_name=row["client_name"],
        client_node_id=row["client_node_id"],
        node_url=node_url(
            row["client_host"], row["client_ui_url"], row["client_node_id"]
        ),
        node_title=row["node_title"],
        description=row["description"],
        node_tag_ids=list(row["node_tag_ids"] or []),
        node_tag_refs=list(row["node_tag_refs"] or []),
        info_updated_at=row["info_updated_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def _binding_or_404(conn: Connection, binding_id: int) -> BindingRead:
    row = await conn.fetchrow(f"{_BINDING_SELECT} WHERE b.id = $1", binding_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    return _binding_from_row(row)


async def _validate_refs(
    conn: Connection,
    *,
    tag_id: int,
    client_id: int,
) -> None:
    tag_exists = await conn.fetchval("SELECT 1 FROM tags WHERE id = $1", tag_id)
    if not tag_exists:
        raise HTTPException(status_code=400, detail="Unknown tag_id")
    client_exists = await conn.fetchval(
        "SELECT 1 FROM clients WHERE id = $1", client_id
    )
    if not client_exists:
        raise HTTPException(status_code=400, detail="Unknown client_id")


async def _fetch_cache(
    conn: Connection,
    client_host: str | None,
    node_id,
    authorization: str | None,
    *,
    raise_on_error: bool = False,
) -> dict | None:
    if not client_host:
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Client has no downstream host configured",
            )
        return None
    try:
        display = await fetch_node_display(
            client_host, node_id, authorization=authorization
        )
    except Exception as exc:  # noqa: BLE001 - cache fetch is best effort
        logger.warning(
            "Could not fetch node info for %s from %s: %s",
            node_id,
            client_host,
            exc,
        )
        if raise_on_error:
            status_code = status.HTTP_502_BAD_GATEWAY
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 404:
                status_code = status.HTTP_404_NOT_FOUND
            raise HTTPException(
                status_code=status_code,
                detail=f"Failed to fetch node info from client: {exc}",
            )
        return None
    fields = await cache_fields_from_display(conn, display)
    fields["info_updated_at"] = datetime.now(timezone.utc)
    return fields


@router.get("", response_model=BindingList)
async def list_bindings(
    client_id: int | None = Query(None),
    client_key: str | None = Query(None),
    tag_id: int | None = Query(None),
    tag_ref: str | None = Query(None),
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    conditions: list[str] = []
    args: list = []
    if client_id is not None:
        args.append(client_id)
        conditions.append(f"b.client_id = ${len(args)}")
    if client_key is not None:
        args.append(client_key)
        conditions.append(f"c.key = ${len(args)}")
    if tag_id is not None:
        args.append(tag_id)
        conditions.append(f"b.tag_id = ${len(args)}")
    if tag_ref is not None:
        args.append(tag_ref)
        conditions.append(
            f"('metahub:tag:' || t.ref::text) = ${len(args)}"
        )
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await conn.fetch(f"{_BINDING_SELECT} {where} ORDER BY b.id", *args)
    items = [_binding_from_row(row) for row in rows]
    return BindingList(items=items, total=len(items))


@router.get("/{binding_id}", response_model=BindingRead)
async def get_binding(
    binding_id: int,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    return await _binding_or_404(conn, binding_id)


@router.post("", response_model=BindingRead, status_code=status.HTTP_201_CREATED)
async def create_binding(
    body: BindingCreate,
    request: Request,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    await _validate_refs(
        conn,
        tag_id=body.tag_id,
        client_id=body.client_id,
    )
    client = await conn.fetchrow(
        "SELECT host FROM clients WHERE id = $1", body.client_id
    )
    cache = await _fetch_cache(
        conn,
        client["host"],
        str(body.client_node_id),
        request.headers.get("authorization"),
    )
    node_title = cache["node_title"] if cache else None
    description = cache["description"] if cache else None
    node_tag_ids = cache["node_tag_ids"] if cache else []
    info_updated_at = cache["info_updated_at"] if cache else None
    try:
        row = await conn.fetchrow(
            """
            INSERT INTO bindings
                (tag_id, client_id, client_node_id, node_title, description,
                 node_tag_ids, info_updated_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
            """,
            body.tag_id,
            body.client_id,
            body.client_node_id,
            node_title,
            description,
            node_tag_ids,
            info_updated_at,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This tag is already bound to that node",
        )
    return await _binding_or_404(conn, row["id"])


@router.patch("/{binding_id}", response_model=BindingRead)
async def update_binding(
    binding_id: int,
    body: BindingUpdate,
    request: Request,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    existing = await conn.fetchrow(
        f"{_BINDING_SELECT} WHERE b.id = $1", binding_id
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
    await _validate_refs(conn, tag_id=tag_id, client_id=client_id)

    target_changed = (
        client_id != existing["client_id"]
        or client_node_id != existing["client_node_id"]
    )
    node_title = existing["node_title"]
    description = existing["description"]
    node_tag_ids = list(existing["node_tag_ids"] or [])
    info_updated_at = existing["info_updated_at"]

    if target_changed:
        client = await conn.fetchrow(
            "SELECT host FROM clients WHERE id = $1", client_id
        )
        cache = await _fetch_cache(
            conn,
            client["host"],
            str(client_node_id),
            request.headers.get("authorization"),
        )
        if cache:
            node_title = cache["node_title"]
            description = cache["description"]
            node_tag_ids = cache["node_tag_ids"]
            info_updated_at = cache["info_updated_at"]
        else:
            node_title = None
            description = None
            node_tag_ids = []
            info_updated_at = None

    try:
        await conn.execute(
            """
            UPDATE bindings
            SET tag_id = $1,
                client_id = $2,
                client_node_id = $3,
                node_title = $4,
                description = $5,
                node_tag_ids = $6,
                info_updated_at = $7,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $8
            """,
            tag_id,
            client_id,
            client_node_id,
            node_title,
            description,
            node_tag_ids,
            info_updated_at,
            binding_id,
        )
    except asyncpg.UniqueViolationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This tag is already bound to that node",
        )
    return await _binding_or_404(conn, binding_id)


@router.post("/{binding_id}/refresh", response_model=BindingRead)
async def refresh_binding(
    binding_id: int,
    request: Request,
    conn: Connection = Depends(get_db),
    _user: dict = Depends(require_edit),
):
    existing = await conn.fetchrow(
        f"{_BINDING_SELECT} WHERE b.id = $1", binding_id
    )
    if existing is None:
        raise HTTPException(status_code=404, detail="Binding not found")
    cache = await _fetch_cache(
        conn,
        existing["client_host"],
        str(existing["client_node_id"]),
        request.headers.get("authorization"),
        raise_on_error=True,
    )
    await conn.execute(
        """
        UPDATE bindings
        SET node_title = $1,
            description = $2,
            node_tag_ids = $3,
            info_updated_at = $4,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = $5
        """,
        cache["node_title"],
        cache["description"],
        cache["node_tag_ids"],
        cache["info_updated_at"],
        binding_id,
    )
    return await _binding_or_404(conn, binding_id)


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
