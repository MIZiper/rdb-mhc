# Resource Database (RDB)

A team-oriented data asset manager built around a MetaHub tag service and a
TemplateClient (TC) storage/presentation layer. Store lightweight, structured
content, organise it with multi-dimensional hierarchical tags, and query or
aggregate across content types.

## Repository layout

| Path | Description |
|---|---|
| `tc-backend/` | Publishable TC core Python package (`miz-tc`) — reusable item/tag/auth/review backend |
| `tc-frontend/` | Publishable TC core UI package (`@mizip/tc`) — shell, components, tags, base pages |
| `rdb-backend/` | Independent RDB application backend (`miz-rdb`) — content types, JSONB, search/aggregate, files, source links; depends on `miz-tc` |
| `rdb-frontend/` | Independent RDB application frontend (`@mizip/rdb`) — processors, content views, query/aggregate; depends on `@mizip/tc` |
| `mh-backend/` | MetaHub backend — optional tag catalog service (`miz-metahub`) |
| `mh-frontend/` | MetaHub frontend — optional tag management UI (`@mizip/metahub`) |
| `docs/` | Design goals and architecture boundaries (`docs/ARCHITECTURE.md`) |
| `Dockerfile.tc`, `entrypoint.sh` | Container build/run for the RDB application |

The Python projects form a uv workspace (`pyproject.toml`); the frontend
projects form a pnpm workspace (`pnpm-workspace.yaml`). TC packages are built
to be published and consumed by downstream applications; RDB is the in-repo
downstream application.

TC can run without MetaHub: `TC_TAG_PROVIDER=local` (the default) keeps the
tag catalog inside the TC database. Set `TC_TAG_PROVIDER=metahub` to mirror
MetaHub's catalog into TC; the frontend always talks to TC's own `/api/tags/*`
endpoints. See `docs/ARCHITECTURE.md` for the TC-core / RDB-application
boundary.

## Standalone TC core

The TC packages can run on their own with only the base item shell, tags,
auth/review and visibility:

```bash
# PostgreSQL on 5430, database `tc`
cd tc-backend
uv run uvicorn --port=8030 tc.main:app

# In another terminal, from the repository root
VITE_API_PORT=8030 pnpm --filter @mizip/tc run dev --port 5130
```

For local development without Keycloak, enable the dev identity:

```bash
TC_TAG_PROVIDER=local TC_AUTH_DISABLED=true \
uv run uvicorn --port=8030 tc.main:app
```

`TC_DEV_ROLES` defaults to `nodes:create,nodes:read_all,nodes:edit_any,nodes:review`.
RDB and standalone TC share the same `5430/8030/5130` ports, so run only one
at a time. The root `.vscode/tasks.json` exposes the `TC` task for this mode.

## MetaHub

MetaHub is the optional shared tag catalog service. It applies its schema on
startup and uses the shared Keycloak convention (`KEYCLOAK_*`, realm `master`,
client `miz`) or the local dev identity:

```bash
cd mh-backend
MH_AUTH_DISABLED=true POSTGRES_PORT=5433 \
  uv run uvicorn --port=8033 metahub.main:app

# In another terminal, from the repository root
VITE_API_PORT=8033 pnpm --filter @mizip/metahub run dev --port 5133
```

Roles: `metahub:edit` manages categories/tags/bindings; `tap:admin` manages
clients and deletions. Configure TC to mirror MetaHub with:

```bash
TC_TAG_PROVIDER=metahub TC_METAHUB=localhost:8033 \
TC_METAHUB_CLIENT=pv TC_METAHUB_TOKEN=<METAHUB_SYNC_TOKEN> \
  uv run uvicorn --port=8030 tc.main:app
```

`TC_METAHUB_CLIENT` scopes the mirrored catalog to one client key. TC mirrors
by stable refs (`metahub:tag:<uuid>` / `metahub:category:<uuid>`), only exposes
selectable tags marked `exposed`, and can refresh from the tag admin page.
MetaHub deep search computes tag/binding relations only (`POST /api/search/deep`
returns matched tags, related tags and bound node refs; it does not fetch item
metadata). TC/RDB consume those relations through `POST /api/nodes/deep-search`
and load/display their own visible items. Tag search pages default to local
`/api/nodes/by-tags` matching; the "Deep Search" button triggers the MetaHub
relation-based deep search on demand.
Binding descriptions and node tags are cached from the client instance
(`GET /api/nodes/{id}/display`), can be refreshed manually, and link directly to
the TC node page via the client's `ui_url`. TC/RDB resource tag chips link
directly to MetaHub's `/tags/:ref` page (tag search pages omit the separate
button); they do not query MetaHub for binding info, and all binding/cache
details are displayed in MetaHub. Set `TC_METAHUB_UI` to the MetaHub frontend
origin when it is not `http://localhost:5133`. See
`docs/ARCHITECTURE.md` and each `mh-*/README.md`.

## Tests and CI

Backend integration tests live in `tests/` and require PostgreSQL 18. They
create TC, RDB and MetaHub schemas, then exercise the core item/review/tag API,
RDB typed-content/query/aggregate/push/source-link/frozen flows, and MetaHub
auth/CRUD/snapshot/binding/deep-search plus TC mirror sync.

```bash
# Example temporary PostgreSQL
podman run -d --rm --name rdb_test_pg \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=password -e POSTGRES_DB=tc \
  -p 55430:5432 docker.io/library/postgres:18

uv sync --all-packages --group dev
TEST_POSTGRES_PORT=55430 TEST_POSTGRES_DB=tc \
  uv run --all-packages --group dev pytest -q
```

Override the connection with `TEST_POSTGRES_HOST`, `TEST_POSTGRES_PORT`,
`TEST_POSTGRES_USER`, `TEST_POSTGRES_PASSWORD` and `TEST_POSTGRES_DB`.
`.github/workflows/ci.yml` runs the backend tests against a PostgreSQL service
container, checks/builds both frontends, and verifies the publishable packages.

## Packaging checks

```bash
# Python wheel/sdist (package includes tc/db/schema.sql)
cd tc-backend && uv build --out-dir dist

# npm tarball (publishes raw TypeScript/Svelte source)
cd tc-frontend && pnpm pack --pack-destination /tmp/tc-pack
```

Published `@mizip/tc` and `@mizip/metahub` publish `src/` directly:
`exports` (`types`/`svelte`/`default`) all point to `./src/index.ts`, and the
tarball does not contain a compiled `dist-lib/`. Downstream Svelte/Vite
projects compile the package source; there is no `build:svelte` step.

Source packages keep `.svelte.ts` rune modules with TypeScript syntax, so
downstream Vite dev servers must add the packages they consume to
`optimizeDeps.exclude` (for example
`optimizeDeps: { exclude: ["@mizip/tc"] }`). `vite-plugin-svelte`'s dev
dependency prebundler (`optimize-module`) calls `compileModule` without the
TypeScript preprocessor, so prebundling these packages fails with
`Unexpected token`. Alternatively set
`vitePlugin.prebundleSvelteLibraries: false` in `svelte.config.js`.

Use Vite 8+ with `@sveltejs/vite-plugin-svelte` 7.4+. Plugin 6.x fails to load
virtual CSS modules containing the `?v=<browserHash>` query that Vite adds to
excluded `node_modules` files.
