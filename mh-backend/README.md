# MetaHub backend

MetaHub (`miz-metahub`) is the shared tag-catalog service for TC applications.
It owns clients, categories, hierarchical tags, tag `exposed` visibility,
downstream bindings and deep search. It does not store downstream node content.

The schema (`metahub/db/schema.sql`) is applied idempotently on startup. The
`db/z_001_insertion.sql` file is optional development seed data.

## Exposed variables

- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT`
- `KEYCLOAK_URL`, `KEYCLOAK_URL_PUBLIC`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID` —
  shared realm `master`, client `miz`
- `MH_AUTH_DISABLED=true` — local development auth bypass; uses the dev identity
- `MH_DEV_USER_SUB`, `MH_DEV_USER_NAME`, `MH_DEV_ROLES` — dev user and roles
  (default `metahub:edit,tap:admin`)
- `METAHUB_SYNC_TOKEN` — optional shared bearer token accepted by
  `GET /api/tags/snapshot` for machine-to-machine TC sync

## Roles

- Authenticated user: read catalog, bindings and deep search.
- `metahub:edit`: create/edit categories, tags and bindings, re-parent tags,
  change `exposed`.
- `tap:admin`: manage clients, delete categories/tags/bindings.

Roles are merged from realm roles and `resource_access.<client>.roles`; backend
routes enforce them. The frontend reads `/api/config` for UI hints only.

## API overview

- `GET /api/config`
- `/api/clients` — client CRUD (`tap:admin` writes), including `ui_url` for node-page links
- `/api/categories`, `/api/clients/{id}/categories` — category CRUD
- `/api/tags`, `/api/tags/categories/{category_id}/tags` — tag CRUD
- `/api/tags/snapshot?client=<key>` — versioned catalog snapshot for TC mirrors
- `/api/bindings` — tag-to-downstream-node bindings
- `POST /api/bindings/{id}/refresh` — re-fetch cached node info from the client
- `POST /api/search/deep` — compute matched tags, one-hop related tags and bound node relations

## Bindings

A binding stores `tag_id`, `client_id`, `client_node_id` and a cache of node
information fetched from the client's `GET /api/nodes/{id}/display` endpoint:
`node_title`, `description`, `node_tag_ids`, and `info_updated_at`. There is no
manual description/link input. Creation attempts to fetch the node info
(forwarding the caller's `Authorization`); failure does not block creation and
the cache can be refreshed manually through `POST /api/bindings/{id}/refresh`.
`node_url` is built from the client's `ui_url` (falling back to `host`) plus
`/items/{node_id}`. The cached node tags are what deep search uses for one-hop
related tags until the next refresh.

## Snapshot contract

`GET /api/tags/snapshot` returns schema version 2 with a monotonic catalog
revision, stable `metahub:category:<uuid>` / `metahub:tag:<uuid>` refs,
`parent_ref`/`category_ref`, and `exposed`. TC mirrors rows by external ref,
not by provider numeric ids. When a client key is supplied, only that client's
categories/tags are returned.

## Deep search

MetaHub only computes **relations**, never item metadata: it does not call
downstream TC hosts. `POST /api/search/deep` accepts `tag_ids` or stable
`tag_refs` and returns:

- `matched_tags`: selected tags plus active descendants
- `related_tags`: tags attached to bound nodes (one hop, optional)
- `bound_nodes`: client key/name, node UUID, matched/related tag refs and
  binding ids

TC applications call this endpoint (for example TC's
`POST /api/nodes/deep-search`), then load and display their own visible items
from the returned refs/node ids. The RDB application mounts TC core, so the
same deep-search route is available there with RDB-enriched item metadata.
