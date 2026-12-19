# Resource Database (RDB)

A team-oriented data asset manager built around a MetaHub tag service and a
TemplateClient (TC) storage/presentation layer. Store lightweight, structured
content, organise it with multi-dimensional hierarchical tags, and query or
aggregate across content types.

## Repository layout

| Path | Description |
|---|---|
| `tc-backend/` | TemplateClient backend — FastAPI + PostgreSQL |
| `tc-frontend/` | TemplateClient frontend — Svelte 5 + TypeScript |
| `mh-backend/` | MetaHub backend — tag management |
| `mh-frontend/` | MetaHub frontend |
| `docs/` | Design goals and architecture boundaries (`docs/ARCHITECTURE.md`) |
| `Dockerfile.tc`, `entrypoint.sh` | Container build/run for TemplateClient |

The Python projects form a uv workspace (`pyproject.toml`); the frontend
projects form a pnpm workspace (`pnpm-workspace.yaml`).

TC can run without MetaHub: `TC_TAG_PROVIDER=local` (the default) keeps the
tag catalog inside the TC database. Set `TC_TAG_PROVIDER=metahub` to mirror
MetaHub's catalog into TC; the frontend always talks to TC's own `/api/tags/*`
endpoints. See `docs/ARCHITECTURE.md` for the TC-core / RDB-extension boundary
(files and content types belong to the RDB extension, not the TC kernel).
