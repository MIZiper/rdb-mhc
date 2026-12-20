"""Client-instance node information lookup for binding cache refreshes."""

from __future__ import annotations

from typing import Any, Optional

import httpx
from asyncpg.connection import Connection

from metahub.services.catalog import tag_ref

_client: Optional[httpx.AsyncClient] = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0, connect=3.0),
            follow_redirects=False,
        )
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def normalize_host(host: str) -> str:
    host = host.strip().rstrip("/")
    if not host.startswith(("http://", "https://")):
        host = f"http://{host}"
    return host


async def fetch_node_display(
    host: str,
    node_id: Any,
    *,
    authorization: Optional[str] = None,
) -> dict:
    """Fetch base node display metadata from a downstream TC client."""
    headers: dict[str, str] = {}
    if authorization:
        headers["Authorization"] = authorization
    url = f"{normalize_host(host)}/api/nodes/{node_id}/display"
    resp = await get_client().get(url, headers=headers)
    resp.raise_for_status()
    return resp.json()


async def cache_fields_from_display(
    conn: Connection, display: dict
) -> dict[str, Any]:
    """Map a display response to cached binding fields.

    Client tags are converted from stable refs to MetaHub tag ids. Unknown
    refs (for example tags not present in this MetaHub catalog) are ignored.
    """
    refs = [
        str(tag["ref"])
        for tag in (display.get("tags") or [])
        if isinstance(tag, dict) and tag.get("ref")
    ]
    tag_ids: list[int] = []
    if refs:
        row_by_ref: dict[str, int] = {}
        rows = await conn.fetch("SELECT id, ref FROM tags")
        for row in rows:
            row_by_ref[tag_ref(row["ref"])] = int(row["id"])
        seen: set[int] = set()
        for ref in refs:
            tag_id = row_by_ref.get(ref)
            if tag_id is not None and tag_id not in seen:
                seen.add(tag_id)
                tag_ids.append(tag_id)
    return {
        "node_title": display.get("title"),
        "description": display.get("description"),
        "node_tag_ids": tag_ids,
    }
