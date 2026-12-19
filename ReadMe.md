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
