"""RDB extension API routers."""

from __future__ import annotations

from fastapi import APIRouter

from rdb.routes import admin, files, types
from rdb.routes.nodes import (
    content,
    contributions,
    push,
    query,
    source,
)

router = APIRouter()
router.include_router(types.router)
router.include_router(content.router)
router.include_router(push.router)
router.include_router(contributions.router)
router.include_router(query.router)
router.include_router(source.router)
router.include_router(files.router)
router.include_router(admin.router)
