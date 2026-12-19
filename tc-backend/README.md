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

Downstream example: `../rdb-backend` depends on `miz-tc`, passes its router
via `create_app(extra_routers=[...], startup_hooks=[...], config_extra={...})`,
and applies its own schema after the core schema.

## Environment variables

- `TC_TAG_PROVIDER` — tag catalog provider: `local` (default) or `metahub`.
  `local` needs no external tag service; `metahub` mirrors MetaHub's catalog
  into local tables.
- `TC_METAHUB` — MetaHub service host (default: `localhost:8033`, used only
  when `TC_TAG_PROVIDER=metahub`)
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
categories and parent links may change without rewriting `node_tags`.
Switch to MetaHub with `TC_TAG_PROVIDER=metahub`; startup and
`POST /api/admin/tags/sync` refresh the local mirror from
`GET /api/tags/snapshot`. If MetaHub is offline, the last mirror stays usable
for display and direct tag filtering.

## Standalone core development

Run the core-only app from this directory:

```bash
uv run uvicorn --port=8030 tc.main:app
```

For the full RDB application use `../rdb-backend` (`rdb.main:app`).
