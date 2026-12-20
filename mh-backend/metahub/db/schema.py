"""Apply the consolidated MetaHub SQL schema."""

from __future__ import annotations

from pathlib import Path

from asyncpg.connection import Connection

_SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


async def ensure_schema(conn: Connection) -> None:
    """Apply ``schema.sql`` (idempotent)."""
    await conn.execute(_SCHEMA_FILE.read_text())
