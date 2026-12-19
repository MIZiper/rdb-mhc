# TC frontend (TemplateClient core UI package)

Svelte 5 + TypeScript reusable UI package for TemplateClient applications.
Published as `@mizip/tc`; downstream apps (such as `../rdb-frontend`) import
its shell components, tag UI, API helpers, types and base pages.

## Project layout

```
src/
  main.ts           # core-only app entry
  App.svelte        # core shell, auth bootstrap, navigation
  router.ts         # core routes (items, tags, workspace)
  index.ts          # public package exports
  types/            # core item/tag types
  lib/
    auth.ts         # Keycloak integration + authFetch
    api/            # core API client (client, tags, node state)
    utils/          # env runtime config, shared UI helpers
    useNodeList.svelte.ts
  components/       # NewResource, ResourceItem, Pagination, TagsSelector, TagChip, Stack, Legend
  pages/            # MainPage, MySpace, ResourceDetail, TagAdmin, TagSearchResult
  styles/           # global styles
```

RDB-specific processors, content-type renderers, query/aggregate pages, files
and image components live in `../rdb-frontend`.

## Styling

The UI is built on Bootstrap 5 via `@sveltestrap/sveltestrap`. Bootstrap and
Bootstrap Icons are loaded by the `<Styles />` component in `App.svelte` (CDN),
so downstream consumers must render `<Styles />` or provide the same styles.

## Scripts

- `pnpm dev` — core-only Vite dev server
- `pnpm build` — production build to `dist/`
- `pnpm build:svelte` — library build to `dist-lib/`
- `pnpm check` — svelte-check + tsc
