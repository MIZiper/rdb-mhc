"""HTTP adapter for the optional MetaHub tag-catalog provider.

TC does not call MetaHub on the read path. This module only fetches a catalog
snapshot that is mirrored into TC's local tag tables.
"""

from __future__ import annotations

from typing import Optional

import httpx

from tc.settings import settings

_client: Optional[httpx.AsyncClient] = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=30.0)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def _url(path: str) -> str:
    host = settings.metahub_host
    if not host.startswith("http"):
        host = f"http://{host}"
    return f"{host}{path}"


async def fetch_snapshot() -> dict:
    """Fetch the tag catalog snapshot from MetaHub."""
    params: dict[str, str] = {}
    if settings.metahub_client:
        params["client"] = settings.metahub_client
    headers: dict[str, str] = {}
    if settings.metahub_token:
        headers["Authorization"] = f"Bearer {settings.metahub_token}"
    resp = await get_client().get(
        _url("/api/tags/snapshot"),
        params=params,
        headers=headers,
        timeout=10.0,
    )
    resp.raise_for_status()
    return resp.json()


async def deep_search(
    tag_refs: list[str],
    *,
    include_descendants: bool = True,
    include_bound: bool = True,
    include_related: bool = True,
    authorization: str | None = None,
) -> dict:
    """Ask MetaHub for tag/binding relations; TC loads the actual items."""
    headers: dict[str, str] = {}
    if authorization:
        headers["Authorization"] = authorization
    resp = await get_client().post(
        _url("/api/search/deep"),
        json={
            "tag_refs": tag_refs,
            "include_descendants": include_descendants,
            "include_bound": include_bound,
            "include_related": include_related,
        },
        headers=headers,
        timeout=10.0,
    )
    resp.raise_for_status()
    return resp.json()
