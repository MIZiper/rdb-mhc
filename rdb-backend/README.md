# RDB backend

Independent RDB application built on the published TemplateClient core.

- Entrypoint: `rdb.main:app` (run from this directory with `uv run uvicorn --port=8030 rdb.main:app`).
- Owns RDB content types, JSONB content, projection/search, files, contributions and source links.
- Depends on `miz-tc` (TC core package) and applies `rdb/schema.sql` on startup after the core schema.
- RDB-owned tables:
  - `rdb_contents(node_id, data_type, content, validate_key)` — typed content payloads.
  - `rdb_source_links(node_id, source_system, source_id, source_part, source_url, source_linked_at, source_linked_by)` — external system binding.
  - `node_contributions`, `files`, `data_types`, `field_keys`, `node_fields`.
- RDB registers its enriched metadata/state routes before the core router so `/api/nodes/`, `/api/nodes/{id}/meta`, `/api/nodes/{id}/state` return `data_type`, `source_*`, `frozen` and `source_item` in this application.
- `rdb/app.py` is the reference for composing a downstream TC application: pass RDB routers as `extra_routers`, apply `rdb/schema.sql` and seed descriptors in a `startup_hook`, and add `profile`/`extensions` via `config_extra`. Core `tc/routes/nodes/*` remains mounted for endpoints RDB does not override.
- RDB frontend pages/components (list pages, `ResourceItem`, query/aggregate, type processors) are RDB-owned and imported from `../rdb-frontend`; only generic item shell/components/pages come from `@mizip/tc`.

Environment:

- Core TC/Postgres/Keycloak/MetaHub variables are read by `miz-tc` (`POSTGRES_*`, `KEYCLOAK_*`, `TC_TAG_PROVIDER`, `TC_METAHUB`, `FRONTEND_DIST`).
- `RDB_STORAGE_ROOT` or `TC_STORAGE_ROOT` — upload directory (default `./storage`).
- `RDB_MAX_UPLOAD_MB` or `TC_MAX_UPLOAD_MB` — upload size limit (default 25).
- `RDB_FROZEN_STATUSES` or `TC_FROZEN_STATUSES` — statuses that freeze RDB items against pushes/source edits (default `pending_review,published,archived`).
