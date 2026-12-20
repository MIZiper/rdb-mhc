from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Iterable

import pytest


# Configure the test environment before importing application modules: both
# tc.settings and rdb.settings snapshot the environment at import time.
os.environ["POSTGRES_HOST"] = os.getenv("TEST_POSTGRES_HOST", "localhost")
os.environ["POSTGRES_PORT"] = os.getenv(
    "TEST_POSTGRES_PORT", os.getenv("POSTGRES_PORT", "5432")
)
os.environ["POSTGRES_USER"] = os.getenv("TEST_POSTGRES_USER", "postgres")
os.environ["POSTGRES_PASSWORD"] = os.getenv("TEST_POSTGRES_PASSWORD", "password")
os.environ["POSTGRES_DB"] = os.getenv("TEST_POSTGRES_DB", "tc")
os.environ["KEYCLOAK_URL"] = ""
os.environ["KEYCLOAK_URL_PUBLIC"] = ""
os.environ["KEYCLOAK_REALM"] = ""
os.environ["KEYCLOAK_CLIENT_ID"] = ""
os.environ["TC_TAG_PROVIDER"] = "local"
os.environ["TC_AUTH_DISABLED"] = "false"
os.environ["MH_AUTH_DISABLED"] = "false"
os.environ["MH_DEV_USER_SUB"] = "dev"
os.environ["MH_DEV_USER_NAME"] = "Developer"
os.environ["MH_DEV_ROLES"] = "metahub:edit,tap:admin"
os.environ["METAHUB_SYNC_TOKEN"] = "test-sync-token"
os.environ["RDB_STORAGE_ROOT"] = tempfile.mkdtemp(prefix="rdb-tests-storage-")

import asyncpg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from metahub.auth.provider import (  # noqa: E402
    get_current_user as mh_get_current_user,
    get_optional_user as mh_get_optional_user,
)
from tc.auth.provider import get_current_user, get_optional_user  # noqa: E402
from tc.settings import settings  # noqa: E402


def _connection_kwargs() -> dict:
    return {
        "host": settings.postgres_host,
        "port": settings.postgres_port,
        "user": settings.postgres_user,
        "password": settings.postgres_password,
        "database": settings.postgres_db,
    }


async def _ping() -> None:
    conn = await asyncpg.connect(**_connection_kwargs())
    await conn.close()


async def _apply_schemas() -> None:
    core_schema = (
        Path(__file__).resolve().parents[1] / "tc-backend" / "tc" / "db" / "schema.sql"
    )
    conn = await asyncpg.connect(**_connection_kwargs())
    try:
        await conn.execute(core_schema.read_text())
        from rdb.startup import startup as rdb_startup
        from metahub.db.schema import ensure_schema as ensure_metahub_schema

        await rdb_startup(conn)
        await ensure_metahub_schema(conn)
    finally:
        await conn.close()


async def _truncate() -> None:
    conn = await asyncpg.connect(**_connection_kwargs())
    try:
        await conn.execute(
            """TRUNCATE nodes, tag_categories, tag_catalog, tag_sync_state,
                          bindings, tags, categories, clients
               RESTART IDENTITY CASCADE"""
        )
        await conn.execute(
            """UPDATE catalog_state
               SET revision = 1, updated_at = CURRENT_TIMESTAMP
               WHERE id = 1"""
        )
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def schema_ready() -> None:
    try:
        asyncio.run(_ping())
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"PostgreSQL test database is not available: {exc}")
    asyncio.run(_apply_schemas())


@pytest.fixture()
def clean_db(schema_ready) -> Iterable[None]:
    asyncio.run(_truncate())
    yield
    asyncio.run(_truncate())


@pytest.fixture(scope="session")
def core_client(schema_ready) -> Iterable[TestClient]:
    from tc.app import create_app

    app = create_app()
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="session")
def rdb_client(schema_ready) -> Iterable[TestClient]:
    from rdb.app import create_rdb_app

    app = create_rdb_app()
    with TestClient(app) as client:
        yield client


@pytest.fixture(scope="session")
def metahub_client(schema_ready) -> Iterable[TestClient]:
    from metahub.main import create_app

    app = create_app()
    with TestClient(app) as client:
        yield client


def use_user(
    client: TestClient,
    sub: str = "alice",
    roles: Iterable[str] = (),
    name: str | None = None,
) -> dict:
    user = {
        "sub": sub,
        "name": name or sub,
        "roles": list(roles),
    }
    client.app.dependency_overrides[get_current_user] = lambda: user
    client.app.dependency_overrides[get_optional_user] = lambda: user
    return user


def use_anonymous(client: TestClient) -> None:
    client.app.dependency_overrides.clear()
    client.app.dependency_overrides[get_optional_user] = lambda: None


def clear_auth(client: TestClient) -> None:
    client.app.dependency_overrides.clear()


@pytest.fixture()
def isolated_core(core_client: TestClient, clean_db) -> TestClient:
    clear_auth(core_client)
    yield core_client
    clear_auth(core_client)


@pytest.fixture()
def isolated_rdb(rdb_client: TestClient, clean_db) -> TestClient:
    clear_auth(rdb_client)
    yield rdb_client
    clear_auth(rdb_client)


def use_mh_user(
    client: TestClient,
    sub: str = "alice",
    roles: Iterable[str] = (),
    name: str | None = None,
) -> dict:
    user = {
        "sub": sub,
        "name": name or sub,
        "roles": list(roles),
    }
    client.app.dependency_overrides[mh_get_current_user] = lambda: user
    client.app.dependency_overrides[mh_get_optional_user] = lambda: user
    return user


def use_mh_anonymous(client: TestClient) -> None:
    client.app.dependency_overrides.clear()
    client.app.dependency_overrides[mh_get_optional_user] = lambda: None


def clear_mh_auth(client: TestClient) -> None:
    client.app.dependency_overrides.clear()


@pytest.fixture()
def isolated_metahub(metahub_client: TestClient, clean_db) -> TestClient:
    clear_mh_auth(metahub_client)
    yield metahub_client
    clear_mh_auth(metahub_client)
