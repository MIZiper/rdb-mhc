"""Local tag catalog operations and provider synchronization.

TC stores item tags as local catalog ids in ``node_tags``. The catalog itself
(``tag_categories`` / ``tag_catalog``) is a local mirror: display, filtering
and parent/descendant expansion never require the provider to be online.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from asyncpg.connection import Connection

from tc.services import metahub
from tc.settings import settings

logger = logging.getLogger(__name__)

PROVIDER_LOCAL = "local"
PROVIDER_METAHUB = "metahub"
SUPPORTED_PROVIDERS = {PROVIDER_LOCAL, PROVIDER_METAHUB}


def current_provider() -> str:
    provider = (settings.tag_provider or PROVIDER_LOCAL).lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unknown TC_TAG_PROVIDER '{settings.tag_provider}'. "
            f"Expected one of: {', '.join(sorted(SUPPORTED_PROVIDERS))}"
        )
    return provider


def require_local_provider() -> None:
    if current_provider() != PROVIDER_LOCAL:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Tag catalog is managed by the configured external provider; "
                "edit tags there and sync the catalog"
            ),
        )


async def expand_tag_ids(conn: Connection, tag_ids: list[int]) -> list[int]:
    """Return the requested tag ids plus their active descendants."""
    if not tag_ids:
        return []
    rows = await conn.fetch(
        """
        WITH RECURSIVE descendants AS (
            SELECT id
            FROM tag_catalog
            WHERE parent_id = ANY($1::int[])
              AND state = 'active'
            UNION
            SELECT t.id
            FROM tag_catalog t
            JOIN descendants d ON t.parent_id = d.id
            WHERE t.state = 'active'
        )
        SELECT id FROM descendants
        UNION
        SELECT unnest($1::int[])
        """,
        tag_ids,
    )
    return sorted({row["id"] for row in rows})


async def create_local_category(conn: Connection, name: str) -> Any:
    ref = f"local:category:{uuid.uuid4().hex}"
    return await conn.fetchrow(
        """
        INSERT INTO tag_categories (provider_id, external_ref, name)
        VALUES ('local', $1, $2)
        RETURNING id, name, external_ref AS ref
        """,
        ref,
        name,
    )


async def create_local_tag(
    conn: Connection,
    *,
    name: str,
    category_id: int | None,
    parent_id: int | None,
    exposed: bool = True,
) -> Any:
    ref = f"local:tag:{uuid.uuid4().hex}"
    return await conn.fetchrow(
        """
        INSERT INTO tag_catalog
            (provider_id, external_ref, category_id, parent_id, name, exposed)
        VALUES ('local', $1, $2, $3, $4, $5)
        RETURNING id, name, parent_id, category_id, exposed,
                  external_ref AS ref, state
        """,
        ref,
        category_id,
        parent_id,
        name,
        exposed,
    )


async def would_create_cycle(
    conn: Connection, tag_id: int, parent_id: int
) -> bool:
    """Return True if making ``parent_id`` the parent of ``tag_id`` cycles."""
    if tag_id == parent_id:
        return True
    row = await conn.fetchrow(
        """
        WITH RECURSIVE ancestors AS (
            SELECT id, parent_id FROM tag_catalog WHERE id = $1
            UNION ALL
            SELECT t.id, t.parent_id
            FROM tag_catalog t
            JOIN ancestors a ON t.id = a.parent_id
        )
        SELECT 1 FROM ancestors WHERE id = $2
        """,
        parent_id,
        tag_id,
    )
    return row is not None


async def sync_metahub_tags(conn: Connection) -> dict[str, int]:
    """Mirror a MetaHub catalog snapshot into TC's local tag tables.

    Rows are matched by the provider-owned stable ``external_ref`` rather than
    the provider's numeric ids, so the same catalog can live alongside local
    tags without id collisions. Renames, recategorization and re-parenting
    only update ``tag_catalog``; ``node_tags`` assignments stay untouched.
    Tags missing from the snapshot are retained as tombstones so historical
    items can still resolve names.
    """
    snapshot = await metahub.fetch_snapshot()
    categories = snapshot.get("categories") or []
    tags = snapshot.get("tags") or []

    category_refs = {str(c["ref"]) for c in categories}
    tag_refs = {str(t["ref"]) for t in tags}

    async with conn.transaction():
        category_ids: dict[str, int] = {}
        for c in categories:
            ref = str(c["ref"])
            row = await conn.fetchrow(
                """
                INSERT INTO tag_categories
                    (provider_id, external_ref, name, state)
                VALUES ('metahub', $1, $2, 'active')
                ON CONFLICT (provider_id, external_ref) DO UPDATE
                SET name = EXCLUDED.name,
                    state = 'active',
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                ref,
                c["name"],
            )
            category_ids[ref] = row["id"]

        tag_ids: dict[str, int] = {}
        for t in tags:
            ref = str(t["ref"])
            category_ref = t.get("category_ref")
            local_category_id = (
                category_ids.get(str(category_ref))
                if category_ref in category_refs
                else None
            )
            row = await conn.fetchrow(
                """
                INSERT INTO tag_catalog
                    (provider_id, external_ref, category_id, name,
                     exposed, state)
                VALUES ('metahub', $1, $2, $3, $4, 'active')
                ON CONFLICT (provider_id, external_ref) DO UPDATE
                SET category_id = EXCLUDED.category_id,
                    name = EXCLUDED.name,
                    exposed = EXCLUDED.exposed,
                    state = 'active',
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
                """,
                ref,
                local_category_id,
                t["name"],
                bool(t.get("exposed", False)),
            )
            tag_ids[ref] = row["id"]

        # Parent links are applied in a second pass so children can appear
        # before parents in the snapshot.
        await conn.execute(
            "UPDATE tag_catalog SET parent_id = NULL WHERE provider_id = 'metahub'"
        )
        for t in tags:
            parent_ref = t.get("parent_ref")
            if not parent_ref or str(parent_ref) not in tag_ids:
                continue
            local_id = tag_ids[str(t["ref"])]
            parent_id = tag_ids[str(parent_ref)]
            if local_id == parent_id:
                continue
            await conn.execute(
                "UPDATE tag_catalog SET parent_id = $1 WHERE id = $2",
                parent_id,
                local_id,
            )

        await conn.execute(
            """
            UPDATE tag_catalog SET state = 'deleted'
            WHERE provider_id = 'metahub'
              AND NOT (external_ref = ANY($1::text[]))
            """,
            sorted(tag_refs),
        )
        await conn.execute(
            """
            UPDATE tag_categories SET state = 'deleted'
            WHERE provider_id = 'metahub'
              AND NOT (external_ref = ANY($1::text[]))
            """,
            sorted(category_refs),
        )
        await conn.execute(
            """
            INSERT INTO tag_sync_state (provider_id, synced_at, cursor)
            VALUES ('metahub', CURRENT_TIMESTAMP, $1)
            ON CONFLICT (provider_id) DO UPDATE
            SET synced_at = CURRENT_TIMESTAMP, cursor = EXCLUDED.cursor
            """,
            str(snapshot.get("revision"))
            if snapshot.get("revision") is not None
            else snapshot.get("cursor"),
        )

    return {"categories": len(categories), "tags": len(tags)}


async def sync_configured_provider(conn: Connection) -> dict[str, int] | None:
    provider = current_provider()
    if provider == PROVIDER_LOCAL:
        return None
    return await sync_metahub_tags(conn)
