import json
from typing import AsyncGenerator

import asyncpg

from metahub.settings import settings

pool = None


async def _init_connection(conn):
    await conn.set_type_codec(
        "jsonb",
        encoder=json.dumps,
        decoder=json.loads,
        schema="pg_catalog",
    )


async def init_pool():
    global pool

    pool = await asyncpg.create_pool(
        user=settings.postgres_user,
        password=settings.postgres_password,
        database=settings.postgres_db,
        host=settings.postgres_host,
        port=settings.postgres_port,
        init=_init_connection,
    )


async def close_pool():
    global pool

    if pool:
        await pool.close()
        pool = None


async def get_db() -> AsyncGenerator[asyncpg.connection.Connection, None]:
    if pool is None:
        raise RuntimeError("Database pool is not initialized")
    async with pool.acquire() as conn:
        yield conn
