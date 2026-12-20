"""Shared catalog helpers and snapshot construction."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional

from asyncpg.connection import Connection

from metahub.models.clients import CategoryRead, ClientRead
from metahub.models.tags import (
    CatalogSnapshot,
    CategorySnapshotItem,
    ClientSnapshotInfo,
    TagRead,
    TagSnapshotItem,
)

PROVIDER_ID = "metahub"


def tag_ref(ref: Any) -> str:
    return f"{PROVIDER_ID}:tag:{ref}"


def category_ref(ref: Any) -> str:
    return f"{PROVIDER_ID}:category:{ref}"


async def bump_revision(conn: Connection) -> int:
    row = await conn.fetchrow(
        """
        UPDATE catalog_state
        SET revision = revision + 1, updated_at = CURRENT_TIMESTAMP
        WHERE id = 1
        RETURNING revision
        """
    )
    if row is None:
        await conn.execute(
            "INSERT INTO catalog_state (id, revision) VALUES (1, 2) "
            "ON CONFLICT (id) DO UPDATE "
            "SET revision = catalog_state.revision + 1, "
            "    updated_at = CURRENT_TIMESTAMP"
        )
        return await conn.fetchval("SELECT revision FROM catalog_state WHERE id = 1")
    return int(row["revision"])


async def get_revision(conn: Connection) -> tuple[int, datetime]:
    row = await conn.fetchrow(
        "SELECT revision, updated_at FROM catalog_state WHERE id = 1"
    )
    if row is None:
        await conn.execute(
            "INSERT INTO catalog_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING"
        )
        row = await conn.fetchrow(
            "SELECT revision, updated_at FROM catalog_state WHERE id = 1"
        )
    return int(row["revision"]), row["updated_at"]


def _row_get(row, key: str, default=None):
    return row[key] if key in row.keys() else default


def node_url(
    host: Optional[str], ui_url: Optional[str], node_id: Any
) -> Optional[str]:
    base = (ui_url or host or "").strip().rstrip("/")
    if not base:
        return None
    if not base.startswith(("http://", "https://")):
        base = f"http://{base}"
    return f"{base}/items/{node_id}"


def client_from_row(row) -> ClientRead:
    return ClientRead(
        id=row["id"],
        key=row["key"],
        name=row["name"],
        host=row["host"],
        ui_url=_row_get(row, "ui_url"),
        category_count=int(_row_get(row, "category_count", 0) or 0),
        tag_count=int(_row_get(row, "tag_count", 0) or 0),
        binding_count=int(_row_get(row, "binding_count", 0) or 0),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def category_from_row(row) -> CategoryRead:
    return CategoryRead(
        id=row["id"],
        ref=category_ref(row["ref"]),
        client_id=row["client_id"],
        name=row["name"],
        tag_count=int(_row_get(row, "tag_count", 0) or 0),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def tag_from_row(row) -> TagRead:
    return TagRead(
        id=row["id"],
        ref=tag_ref(row["ref"]),
        name=row["name"],
        category_id=row["category_id"],
        parent_id=row["parent_id"],
        exposed=bool(row["exposed"]),
        binding_count=int(_row_get(row, "binding_count", 0) or 0),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


async def expand_tag_ids(conn: Connection, tag_ids: Iterable[int]) -> list[int]:
    ids = sorted({int(value) for value in tag_ids})
    if not ids:
        return []
    rows = await conn.fetch(
        """
        WITH RECURSIVE descendants AS (
            SELECT id FROM tags WHERE parent_id = ANY($1::int[])
            UNION
            SELECT t.id
            FROM tags t
            JOIN descendants d ON t.parent_id = d.id
        )
        SELECT id FROM descendants
        UNION
        SELECT unnest($1::int[])
        """,
        ids,
    )
    return sorted({int(row["id"]) for row in rows})


async def would_create_cycle(
    conn: Connection, tag_id: int, parent_id: int
) -> bool:
    if tag_id == parent_id:
        return True
    row = await conn.fetchval(
        """
        WITH RECURSIVE ancestors AS (
            SELECT id, parent_id FROM tags WHERE id = $1
            UNION ALL
            SELECT t.id, t.parent_id
            FROM tags t
            JOIN ancestors a ON t.id = a.parent_id
        )
        SELECT 1 FROM ancestors WHERE id = $2
        """,
        parent_id,
        tag_id,
    )
    return row is not None


async def get_category_or_404(conn: Connection, category_id: int):
    from fastapi import HTTPException

    row = await conn.fetchrow(
        """
        SELECT c.id, c.ref, c.client_id, c.name, c.created_at, c.updated_at,
               (SELECT COUNT(*) FROM tags t WHERE t.category_id = c.id) AS tag_count
        FROM categories c
        WHERE c.id = $1
        """,
        category_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return category_from_row(row)


async def get_tag_or_404(conn: Connection, tag_id: int):
    from fastapi import HTTPException

    row = await conn.fetchrow(
        """
        SELECT t.id, t.ref, t.name, t.category_id, t.parent_id, t.exposed,
               t.created_at, t.updated_at,
               (SELECT COUNT(*) FROM bindings b WHERE b.tag_id = t.id) AS binding_count
        FROM tags t
        WHERE t.id = $1
        """,
        tag_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Tag not found")
    return tag_from_row(row)


async def validate_tag_ids(conn: Connection, tag_ids: Iterable[int]) -> list[int]:
    from fastapi import HTTPException

    ids = sorted({int(value) for value in tag_ids})
    if not ids:
        return []
    rows = await conn.fetch("SELECT id FROM tags WHERE id = ANY($1::int[])", ids)
    found = {int(row["id"]) for row in rows}
    missing = [value for value in ids if value not in found]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown tag ids: {', '.join(map(str, missing))}",
        )
    return ids


async def build_snapshot(
    conn: Connection, client_key: Optional[str] = None
) -> CatalogSnapshot:
    from fastapi import HTTPException

    client_info: Optional[ClientSnapshotInfo] = None
    client_id: Optional[int] = None
    if client_key:
        client = await conn.fetchrow(
            "SELECT id, key, name FROM clients WHERE key = $1", client_key
        )
        if client is None:
            raise HTTPException(status_code=404, detail="Client not found")
        client_id = client["id"]
        client_info = ClientSnapshotInfo(key=client["key"], name=client["name"])

    if client_id is not None:
        categories = await conn.fetch(
            """
            SELECT ref, name FROM categories
            WHERE client_id = $1
            ORDER BY name, id
            """,
            client_id,
        )
        tags = await conn.fetch(
            """
            SELECT t.id, t.ref, t.name, t.exposed, t.parent_id,
                   c.ref AS category_ref
            FROM tags t
            JOIN categories c ON c.id = t.category_id
            WHERE c.client_id = $1
            ORDER BY t.id
            """,
            client_id,
        )
    else:
        categories = await conn.fetch(
            "SELECT ref, name FROM categories ORDER BY name, id"
        )
        tags = await conn.fetch(
            """
            SELECT t.id, t.ref, t.name, t.exposed, t.parent_id,
                   c.ref AS category_ref
            FROM tags t
            JOIN categories c ON c.id = t.category_id
            ORDER BY t.id
            """
        )

    category_refs = {row["ref"]: category_ref(row["ref"]) for row in categories}
    tag_refs = {row["id"]: tag_ref(row["ref"]) for row in tags}

    revision, generated_at = await get_revision(conn)
    return CatalogSnapshot(
        revision=revision,
        generated_at=generated_at,
        client=client_info,
        categories=[
            CategorySnapshotItem(ref=category_refs[row["ref"]], name=row["name"])
            for row in categories
        ],
        tags=[
            TagSnapshotItem(
                ref=tag_refs[row["id"]],
                name=row["name"],
                category_ref=category_refs[row["category_ref"]],
                parent_ref=tag_refs.get(row["parent_id"]),
                exposed=bool(row["exposed"]),
            )
            for row in tags
        ],
    )
