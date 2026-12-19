"""Core item persistence and shared query helpers.

TC core owns the item shell (metadata, status, visibility, tags). Content
projection and typed content persistence belong to the RDB extension.
"""

from __future__ import annotations

from typing import Any, Callable, Optional
from uuid import UUID

from asyncpg.connection import Connection

from tc.auth.permissions import ROLE_READ_ALL
from tc.models.node import NodeMetaRead
from tc.settings import settings

# Type name reserved by the TC source-linking contract.
SOURCE_ITEM_TYPE = "SourceItem.v00"

# Column list used by every "meta" SELECT; row_to_meta expects this shape.
NODE_META_COLUMNS = """n.id, n.title, n.description, n.updated_at, n.content_type,
                       n.creator_name, n.creator_sub, n.status, n.visibility,
                       n.source_system, n.source_id, n.source_part, n.source_url,
                       n.source_linked_at, n.source_linked_by"""


def is_frozen(status: Optional[str]) -> bool:
    return bool(status and status in settings.frozen_status_set)


def is_source_item(content_type: Optional[str]) -> bool:
    return content_type == SOURCE_ITEM_TYPE


def row_to_meta(row, tag_ids: Optional[list[int]] = None) -> NodeMetaRead:
    return NodeMetaRead(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        updated_at=row["updated_at"],
        tag_ids=tag_ids or [],
        data_type=row["content_type"],
        creator_name=row["creator_name"],
        creator_sub=row["creator_sub"],
        status=row["status"],
        visibility=row["visibility"],
        source_system=row.get("source_system"),
        source_id=row.get("source_id"),
        source_part=row.get("source_part"),
        source_url=row.get("source_url"),
        source_linked_at=row.get("source_linked_at"),
        source_linked_by=row.get("source_linked_by"),
        frozen=is_frozen(row["status"]),
        source_item=is_source_item(row["content_type"]),
    )


async def load_tags_map(
    conn: Connection, node_ids: list[UUID]
) -> dict[UUID, list[int]]:
    if not node_ids:
        return {}
    rows = await conn.fetch(
        "SELECT node_id, tag_id FROM node_tags WHERE node_id = ANY($1)", node_ids
    )
    result: dict[UUID, list[int]] = {nid: [] for nid in node_ids}
    for row in rows:
        result.setdefault(row["node_id"], []).append(row["tag_id"])
    return result


# --- visibility / filter SQL -------------------------------------------------
# The two builders below share semantics but differ in how they consume query
# parameters: ``add_visibility`` appends to a caller-owned argument list and
# returns ``$N`` placeholders, while ``visibility_clause`` returns a standalone
# clause starting at a fixed ``$start_index`` for the legacy positional style.


def add_visibility(
    user: Optional[dict],
    add: Callable[[Any], int],
    table_alias: str = "n",
    prefix: str = "",
) -> Optional[str]:
    """Return a bare visibility expression, optionally led by ``prefix``.

    ``prefix`` defaults to empty because the common caller (``build_conditions``)
    joins conditions itself; pass ``"WHERE"``/``"AND"`` when the result is
    embedded directly into a query.
    """
    lead = f"{prefix} " if prefix else ""
    if user is None:
        return f"{lead}{table_alias}.visibility = 'public'"
    roles = user.get("roles", [])
    if ROLE_READ_ALL in roles:
        return None
    role_idx = add(list(roles))
    sub_idx = add(user["sub"])
    return (
        f"{lead}({table_alias}.visibility = 'public' "
        f"OR ('nodes:visibility:' || {table_alias}.visibility) = ANY(${role_idx}::text[]) "
        f"OR {table_alias}.creator_sub = ${sub_idx})"
    )


def visibility_clause(
    user: Optional[dict],
    table_alias: str = "n",
    start_index: int = 1,
    use_and: bool = False,
) -> tuple[str, list]:
    args: list = []

    def _add(value: Any) -> int:
        args.append(value)
        return start_index + len(args) - 1

    clause = add_visibility(
        user, _add, table_alias, "AND" if use_and else "WHERE"
    )
    if clause is None:
        return "", []
    return clause, args
