# TC backend (TemplateClient core package)

FastAPI + PostgreSQL core package for TemplateClient applications. It owns
the reusable item shell (metadata, lifecycle, tags, auth, review, visibility)
and exposes a reusable `create_app()` factory; downstream applications such as
RDB add their own routers, startup hooks and schema.

Published package name: `miz-tc` (import package: `tc`).

## Project layout

```
tc/
  app.py            # create_app(): reusable core factory + SPA mount
  main.py           # core-only uvicorn entrypoint (tc.main:app)
  settings.py       # core environment configuration
  auth/
    provider.py     # Keycloak JWT verification
    permissions.py  # roles + visibility/ownership rules + FastAPI deps
  models/           # core API schemas (node, tag)
  services/
    nodes.py        # core item shell, visibility and tag helpers
    tags.py         # local tag catalog mirror, hierarchy expansion/sync
    metahub.py      # MetaHub snapshot HTTP adapter
  routes/
    nodes/          # meta.py, state.py
    tags.py  config.py  permissions.py  admin.py
  db/
    connection.py   # asyncpg pool
    schema.sql      # core schema (items + tags), applied on startup
```

## Using as a downstream package

Install `miz-tc` (from PyPI, a wheel, or another workspace) and compose your
application with `tc.app.create_app()`. Downstream routers are registered
before the core router, so they can add routes or override core item endpoints
such as `/api/nodes/`, `/api/nodes/{id}/meta` and `/api/nodes/{id}/state`:

```python
from pathlib import Path

from fastapi import APIRouter, Depends
from asyncpg.connection import Connection

from tc.app import create_app
from tc.auth.provider import get_current_user
from tc.db.connection import get_db

router = APIRouter(prefix="/nodes")


@router.get("/")
async def list_nodes(conn: Connection = Depends(get_db), user=Depends(get_current_user)):
    # Return base metadata plus application-specific fields.
    ...


async def apply_my_schema(conn: Connection) -> None:
    await conn.execute((Path(__file__).parent / "schema.sql").read_text())


app = create_app(
    title="My TC Application",
    extra_routers=[router],
    startup_hooks=[apply_my_schema],
    config_extra={"profile": "my-app"},
)
```

Startup order is: core connection pool → core `tc/db/schema.sql` → each
`startup_hooks` entry → core router. Keep application tables and extra fields
in your own schema/tables; the core `nodes` table only stores base item fields.
See `../rdb-backend/rdb/app.py` for a complete downstream example.

The package does not import downstream modules. A wheel build contains
`tc/db/schema.sql` and can be installed outside this repository:

```bash
cd tc-backend
uv build --out-dir dist
python -m venv /tmp/tc-wheel
/tmp/tc-wheel/bin/pip install dist/*.whl
```

## Environment variables

- `TC_TAG_PROVIDER` — tag catalog provider: `local` (default) or `metahub`.
  `local` needs no external tag service; `metahub` mirrors MetaHub's catalog
  into local tables.
- `TC_METAHUB` — MetaHub service host (default: `localhost:8033`, used only
  when `TC_TAG_PROVIDER=metahub`)
- `TC_METAHUB_CLIENT` — optional MetaHub client key; when set, only that
  client's categories/tags are mirrored
- `TC_METAHUB_TOKEN` — optional bearer token (`METAHUB_SYNC_TOKEN` on the
  MetaHub side) used to read `GET /api/tags/snapshot` when auth is enabled
- `TC_METAHUB_UI` — MetaHub frontend URL used for "Open in MetaHub" links
  (default `http://localhost:5133`)
- `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_HOST` / `POSTGRES_PORT`
- `KEYCLOAK_URL` / `KEYCLOAK_URL_PUBLIC` / `KEYCLOAK_REALM` / `KEYCLOAK_CLIENT_ID` — Keycloak
  (`KEYCLOAK_URL_PUBLIC` is the browser-reachable URL used as the token issuer;
  local development uses realm `master` and client `miz`)
- `TC_AUTH_DISABLED=true` — local development auth bypass; uses the dev user
  below instead of Keycloak. Frontends honor `/api/config.auth_disabled`.
- `TC_DEV_USER_SUB` / `TC_DEV_USER_NAME` / `TC_DEV_ROLES` — dev identity and
  comma-separated roles (default `nodes:create,nodes:read_all,nodes:edit_any,nodes:review`)
- `FRONTEND_DIST` — when set to a directory, serve it as the SPA at `/`

External-source links, push/frozen state and typed content belong to downstream
applications such as `../rdb-backend`; the TC core schema keeps only base item
fields.

The core schema is applied automatically on startup (`db/schema.sql`, idempotent).

## Tag catalog

TC owns a local tag mirror (`tag_categories`, `tag_catalog`), so display,
tag filtering and parent-tag expansion do not call MetaHub at runtime:

- `GET /api/tags/categories` — active categories
- `GET /api/tags/with-parent?category_id=...` — tags and parent links
- `POST /api/tags/resolve` — resolve local tag ids to metadata
- `POST /api/tags/expand` — requested ids plus active descendants
- `POST /api/tags`, `PATCH /api/tags/{id}`, `POST /api/tags/categories` —
  local-provider catalog management (requires `nodes:edit_any` when auth is
  configured; rejected for external providers)

`tag_catalog.external_ref` is the provider-owned stable reference; names,
categories and parent links may change without rewriting `node_tags`. Sync
matches rows by `(provider_id, external_ref)` rather than provider numeric ids,
so external refs such as `metahub:tag:<uuid>` coexist safely with local tags.
Switch to MetaHub with `TC_TAG_PROVIDER=metahub`; startup and
`POST /api/admin/tags/sync` refresh the local mirror from
`GET /api/tags/snapshot`. The mirror keeps hidden tags for historical name
resolution, while `/api/tags/with-parent?exposed_only=true` and the tag
selector only offer `exposed=true` tags. `GET /api/nodes/{id}/display` returns a lightweight node summary (title,
description, tags with stable refs) used by MetaHub binding caches.
`POST /api/nodes/by-tag-refs` resolves
stable provider refs to local tags and applies normal visibility checks.
TC/RDB frontend resource tag chips build a link to MetaHub `/tags/:ref` using
`TC_METAHUB_UI` and the mirrored tag ref (tag search pages do not show a
separate link; TagAdmin links tag names directly). Binding details are shown in
MetaHub itself, without extra MetaHub lookups from TC.
`POST /api/nodes/deep-search` asks MetaHub `POST /api/search/deep` for
matched/related tags and bound node refs (forwarding the caller's
`Authorization`), then loads visible local items and marks each item as
`direct`, `related` or `bound`. Downstream applications can override this route
to add their own metadata (RDB does this). If MetaHub is offline or the local
provider is used, deep search falls back to local descendant expansion and
direct matches. The last mirror stays usable for display and direct tag
filtering.

## Standalone core development

Run the core-only app from this directory:

```bash
uv run uvicorn --port=8030 tc.main:app
```

For a local development identity without Keycloak:

```bash
TC_TAG_PROVIDER=local TC_AUTH_DISABLED=true \
uv run uvicorn --port=8030 tc.main:app
```

The dev user comes from `TC_DEV_USER_SUB` / `TC_DEV_USER_NAME` and roles from
`TC_DEV_ROLES` (defaults include all `nodes:*` roles). `/api/config` returns
`auth_disabled`, `user_sub`, `user_name` and `user_roles`; frontends bypass
Keycloak when `auth_disabled` is true.

For the full RDB application use `../rdb-backend` (`rdb.main:app`).
