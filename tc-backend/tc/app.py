"""Reusable FastAPI application factory for TemplateClient core.

Downstream applications (for example RDB) import :func:`create_app` and pass
their own routers, startup hooks and config payload instead of modifying the
core package.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Awaitable, Callable, Optional, Sequence

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from tc.db import connection
from tc.db.schema import ensure_schema
from tc.routes import api_router
from tc.services.metahub import close_client
from tc.services.tags import sync_configured_provider
from tc.settings import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

StartupHook = Callable[[object], Awaitable[None]]

# Vite dev servers for frontends (5130-5139) and MetaHub (8030-8039).
_DEV_CORS_ORIGINS = [
    f"http://localhost:{port}" for port in (*range(5130, 5140), *range(8030, 8040))
]


def create_app(
    *,
    title: str = "TemplateClient",
    extra_routers: Sequence[APIRouter] = (),
    startup_hooks: Sequence[StartupHook] = (),
    config_extra: Optional[dict] = None,
    frontend_dist: Optional[str] = None,
) -> FastAPI:
    routers = list(extra_routers)
    hooks = list(startup_hooks)
    dist = frontend_dist if frontend_dist is not None else settings.frontend_dist

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await connection.init_pool()
        if connection.pool is not None:
            async with connection.pool.acquire() as conn:
                await ensure_schema(conn)
                for hook in hooks:
                    await hook(conn)
                try:
                    synced = await sync_configured_provider(conn)
                    if synced is not None:
                        logger.info("Synced tag catalog from provider: %s", synced)
                except Exception as exc:  # noqa: BLE001 - offline mirror stays usable
                    logger.warning(
                        "Tag catalog sync failed (using local mirror): %s", exc
                    )
        yield
        await connection.close_pool()
        await close_client()

    app = FastAPI(title=title, lifespan=lifespan)
    app.state.config_extra = dict(config_extra or {})
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_DEV_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Downstream routers are registered first so an application can override
    # core item endpoints (for example RDB-enriched metadata/state responses).
    for router in routers:
        app.include_router(router, prefix="/api")
    app.include_router(api_router, prefix="/api")
    _mount_frontend(app, dist)
    return app


def _mount_frontend(app: FastAPI, dist: Optional[str]) -> None:
    """Serve the built SPA when *dist* points at a directory."""
    if not dist or not os.path.isdir(dist):
        return

    app.mount("/static", StaticFiles(directory=dist), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(os.path.join(dist, "index.html"))

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        file_path = os.path.join(dist, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(dist, "index.html"))


app = create_app()
