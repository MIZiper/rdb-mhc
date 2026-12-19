"""Core API routers, aggregated under the ``/api`` prefix.

Downstream applications mount their own routers on top of this core router.
"""

from __future__ import annotations

from fastapi import APIRouter

from tc.routes import admin, config, permissions, tags
from tc.routes.nodes import meta, state

api_router = APIRouter()

api_router.include_router(config.router)
api_router.include_router(permissions.router)
api_router.include_router(tags.router)
api_router.include_router(meta.router)
api_router.include_router(state.router)
api_router.include_router(admin.router)
