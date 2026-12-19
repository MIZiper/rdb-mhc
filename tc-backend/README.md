# TC backend (TemplateClient)

FastAPI + PostgreSQL backend for the Resource Database. Stores lightweight,
typed node content, projects it into a cross-type search index, and exposes a
REST API plus optional static hosting of the built frontend.

## Project layout

```
tc/
  app.py            # create_app(): CORS, routers, SPA static mount, lifespan
  main.py           # uvicorn entrypoint (tc.main:app)
  settings.py       # all environment configuration
  auth/
    provider.py     # Keycloak JWT verification
    permissions.py   # roles + visibility/ownership rules + FastAPI deps
  models/           # pydantic API schemas (node, content, file, query)
  content_types/    # per-type descriptors + field extraction + DB seed
  services/
    nodes.py        # content write path, projection, query SQL builder
    files.py        # upload storage + node file linking
    metahub.py      # MetaHub HTTP client
  routes/
    nodes/          # meta.py, content.py, state.py, push.py, contributions.py, query.py
    files.py  types.py  config.py  permissions.py  admin.py
  db/
    connection.py   # asyncpg pool
    schema.sql      # single idempotent schema, applied on startup
```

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
- `TC_STORAGE_ROOT` — directory for uploaded file bytes (default: `./storage`)
- `TC_MAX_UPLOAD_MB` — maximum upload size in MB (default: `25`)
- `TC_FROZEN_STATUSES` — comma-separated statuses that reject content pushes
  (default: `pending_review,published,archived`)
- `FRONTEND_DIST` — when set to a directory, serve it as the SPA at `/`

The schema is applied automatically on startup (`db/schema.sql`, idempotent).

### External source links

Nodes may represent resources owned by another application. The user creates a
single **Source Item** (`SourceItem.v00`) in TC, then the source application
attaches itself through:

- `GET /api/nodes/source-candidates` — unlinked Source Items the caller can edit
- `GET /api/nodes/{id}/state`
- `PATCH /api/nodes/{id}/state` — submit a draft for review (creator) or review
  a node in `pending_review` (reviewer)
- `GET/PUT/DELETE /api/nodes/{id}/source`

`PUT /api/nodes/{id}/source` accepts a `data_type` owned by that source (for
example `dac_web.project`, `tpl.plan`, `tpl.log`). TC writes `source_*` and
`content_type` atomically; `DELETE` restores `SourceItem.v00`. The unique source
tuple prevents two TC nodes from representing the same app resource part.
`dac_web.project`, `tpl.plan` and `tpl.log` are not offered in the generic
create picker (`ui.creatable = false`); they are filled in by the link request.
The TC detail page shows the source system, source part and an "Open in ..." link.

### Pushing content and frozen nodes

Source applications may push data into an existing node:

```text
PUT /api/nodes/{id}/push/data
{
  "content": { ... },
  "data_type": "Tabular.v00",
  "mode": "a",
  "source_system": "dac_web",
  "source_id": "<project-id>",
  "source_part": "result",
  "source_url": "..."
}
```

- `mode=w` replaces content; `mode=a` merges dicts and concatenates lists
  (Tabular `channels` are appended).
- A Source Item is typed by the first push; later pushes must use the same type.
- Every successful push upserts `node_contributions`, so one node can record
  multiple contributing projects.
- `GET /api/nodes/{id}/contributions` and
  `GET /api/nodes/contributions?source_system=...&source_id=...` expose them.
- Frozen nodes (status in `TC_FROZEN_STATUSES`, default
  `pending_review,published,archived`) reject pushes with `423 Locked`.
- Direct content writes on source-linked nodes are limited to
  `nodes:edit_any`; push permission follows the normal creator/`nodes:edit_any`
  edit check.

---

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

## Stored files

Uploads are written under `TC_STORAGE_ROOT` in a per-type subfolder
(`{TC_STORAGE_ROOT}/{data_type}/...`), with metadata in the `files` table.
Use `POST /api/files?data_type=...` (multipart `file`), then reference the
returned id from node content via a `file_id` field; files are linked to the
node on save and inherit its visibility. `GET /api/files/{id}` and
`GET /api/files/{id}/thumb` serve the bytes.

---

## Cross-type retrieval & aggregation

Content stays in `nodes.content` (JSONB) untouched, but every write also
projects declared fields into the `node_fields` index. Declared fields are
described per type in `tc/content_types/registry.py` and mapped onto
canonical, shareable keys so values from different types can be compared.

- `GET /api/types` — registered type descriptors (fields, preview, ui).
- `GET /api/nodes/fields` — the shared field-key vocabulary.
- `GET /api/nodes/fields/{key}/values` — facets for a keyword key, or
  min/max/count for a numeric key.
- `POST /api/nodes/query` — cross-type search/filter over text, tags,
  types and field conditions.
- `POST /api/nodes/aggregate` — group numeric metrics by field keys and/or tags.
- `GET /api/nodes/data?ids=a,b,c` — batch content fetch.
- `POST /api/admin/reindex` — rebuild projections (and upcast content)
  for all nodes; requires `nodes:edit_any`.

Adding a type is code-only: define a `TypeDescriptor` in
`tc/content_types/registry.py` and (optionally) register a frontend renderer
via `ui.component`.

---

## Role-based access control

All authorization is driven by Keycloak roles. The backend reads roles from
both **Realm roles** and **Client roles** under `resource_access.{KEYCLOAK_CLIENT_ID}`,
merging them into a single set.

### Built-in action roles

| Role | Effect |
|---|---|
| `nodes:create` | Create new nodes |
| `nodes:read_all` | See all nodes regardless of visibility |
| `nodes:edit_any` | Edit any node (bypasses creator check and review lock) |
| `nodes:review` | Process nodes in `pending_review` (to `draft`, `published` or `archived`) |

**Owner fallback:** a node's creator can always edit and see their own nodes,
even without the roles above.

### Review workflow

- A node is created as `draft`. Its creator (or a `nodes:edit_any` holder) can
  submit it with `PATCH /api/nodes/{id}/state` and `{"status": "pending_review"}`.
- Only `nodes:review` may change a `pending_review` node, and only to `draft`,
  `published` or `archived`. Other transitions (including creator withdrawal and
  `published → archived`) are rejected.
- Only `draft` nodes can be edited. Metadata or content changes to
  `pending_review`, `published` or `archived` nodes are rejected with `409`;
  `nodes:edit_any` remains the administrative repair path. Nodes in
  `pending_review` are also frozen for external source pushes
  (`TC_FROZEN_STATUSES`).

### Visibility roles

Each node has a `visibility` field (default: `"public"`). To control who can
see non-public nodes, create roles following the pattern `nodes:visibility:{name}`:

| Role | Effect |
|---|---|
| `nodes:visibility:internal` | See nodes with `visibility: "internal"` |
| `nodes:visibility:proj_a` | See nodes with `visibility: "proj_a"` |
| `nodes:visibility:proj_b` | See nodes with `visibility: "proj_b"` |

**Visibility rules** for read endpoints (list, search, get single node):

1. `nodes:read_all` → sees everything
2. `visibility == "public"` → everyone sees
3. `nodes:visibility:{x}` in user's roles → sees nodes with `visibility: "{x}"`
4. Creator of the node → always sees their own

Unauthenticated users can only see `public` nodes.

### Setting up in Keycloak

**Realm roles** (Realm → Roles): `nodes:create`, `nodes:visibility:proj_a`, `nodes:visibility:proj_b`.

**Client roles** (Clients → your-app → Roles):
- `admin` — associate: `nodes:read_all`, `nodes:create`, `nodes:edit_any`, `nodes:review`
- `member_proj_a` — associate: `nodes:create`, `nodes:visibility:proj_a`

### Downstream customization

If you run your own instance with a different Keycloak client, create the same
role names. The backend does not have a hardcoded role list — any role matching
the pattern `nodes:*` or `nodes:visibility:*` is honored.
