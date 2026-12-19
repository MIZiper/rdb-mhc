"""Core administrative maintenance endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from asyncpg.connection import Connection

from tc.auth.permissions import ROLE_EDIT_ANY, require_role
from tc.db.connection import get_db
from tc.services.tags import current_provider, sync_configured_provider

router = APIRouter(prefix="/admin")


@router.post("/tags/sync")
async def sync_tags(
    conn: Connection = Depends(get_db),
    user: dict = Depends(require_role(ROLE_EDIT_ANY)),
):
    """Refresh the local tag mirror from the configured catalog provider."""
    provider = current_provider()
    synced = await sync_configured_provider(conn)
    return {
        "status": "ok",
        "provider": provider,
        "synced": synced,
    }
