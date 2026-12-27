# MetaHub frontend

Svelte 5 UI for the MetaHub tag catalog service (`@mizip/metahub`).

The package publishes TypeScript/Svelte source directly. Downstream Vite dev
servers should add `@mizip/metahub` to `optimizeDeps.exclude` so
`vite-plugin-svelte` does not prebundle its `.svelte.ts` rune modules without
TypeScript preprocessing.

## Features

- Keycloak login (shared realm `master`, client `miz`), dev-auth support from
  `/api/config`, and role-aware controls (`metahub:edit`, `tap:admin`).
- Clients table with edit/delete dialogs.
- Client tag management using a conventional list: category sidebar, searchable
  hierarchical tag table, modal create/edit forms with cycle-safe parent select,
  exposed toggle, and dependency-aware delete errors.
- Bindings table and form replacing the old draft "registered nodes" UI.
  Forms only capture client/tag/node; description and node tags are cached from
  the client instance, refreshable manually, with direct "Open node" links
  based on the client's `ui_url`.
- Tag detail page `/tags/:ref` showing tag metadata and bound node cache.
- Relation search page with multi-tag checklist and descendant/bound/related
  options; displays matched tags, related tags and bound node references.
  MetaHub does not fetch downstream item results — TC applications display
  the items.

The old canvas/d3-force graph editor and `Test Page` have been removed.

## Exposed variables

- `VITE_API_HOST` (default `localhost`)
- `VITE_API_PORT` (default `8000`; dev tasks use `8033`)

## Scripts

- `pnpm dev` — Vite dev server
- `pnpm build` — production app build
- `pnpm check` — svelte-check + tsc
- `pnpm pack` — npm tarball containing `src/` (published directly as source)
