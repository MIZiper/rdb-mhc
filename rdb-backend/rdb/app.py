"""RDB FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

from fastapi import FastAPI

from rdb.routes import router as rdb_router
from rdb.startup import startup
from tc.app import create_app


def create_rdb_app() -> FastAPI:
    return create_app(
        title="RDB",
        extra_routers=[rdb_router],
        startup_hooks=[startup],
        config_extra={"profile": "rdb", "extensions": ["rdb"]},
    )


app = create_rdb_app()
