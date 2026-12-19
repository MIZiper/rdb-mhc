"""RDB startup hook: apply the RDB schema and seed content types."""

from __future__ import annotations

from pathlib import Path

from asyncpg.connection import Connection

from rdb.content_types.seed import seed_data_types

_SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


async def startup(conn: Connection) -> None:
    await conn.execute(_SCHEMA_FILE.read_text())
    await seed_data_types(conn)
