from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from metahub.api.bindings import router as bindings_router
from metahub.api.clients import router as clients_router
from metahub.api.config import router as config_router
from metahub.api.search import router as search_router
from metahub.api.tags import router as tags_router
from metahub.db import connection
from metahub.db.schema import ensure_schema
from metahub.services.node_info import close_client as close_node_info_client


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await connection.init_pool()
        if connection.pool is not None:
            async with connection.pool.acquire() as conn:
                await ensure_schema(conn)
        yield
        await connection.close_pool()
        await close_node_info_client()

    app = FastAPI(lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://localhost:{port}" for port in range(5130, 5140)
        ]
        + [f"http://localhost:{port}" for port in range(8030, 8040)],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(config_router, prefix="/api")
    app.include_router(clients_router, prefix="/api")
    app.include_router(tags_router, prefix="/api")
    app.include_router(bindings_router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app=app)
