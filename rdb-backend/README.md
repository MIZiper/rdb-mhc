# RDB backend

Independent RDB application built on the published TemplateClient core.

- Entrypoint: `rdb.main:app` (run from this directory with `uv run uvicorn --port=8030 rdb.main:app`).
- Owns RDB content types, JSONB content, projection/search, files, contributions and source links.
- Depends on `miz-tc` (TC core package) and applies `rdb/schema.sql` on startup after the core schema.

Environment:

- Core TC/Postgres/Keycloak/MetaHub variables are read by `miz-tc` (`POSTGRES_*`, `KEYCLOAK_*`, `TC_TAG_PROVIDER`, `TC_METAHUB`, `FRONTEND_DIST`).
- `RDB_STORAGE_ROOT` or `TC_STORAGE_ROOT` — upload directory (default `./storage`).
- `RDB_MAX_UPLOAD_MB` or `TC_MAX_UPLOAD_MB` — upload size limit (default 25).
