<script lang="ts">
    import { Button, Container, ListGroup } from "@sveltestrap/sveltestrap";
    import ResourceItem from "../components/ResourceItem.svelte";
    import type { ItemMeta } from "../types";

    import { getContext } from "svelte";
    import { constructTagsById, fetchTagsInfo } from "@mizip/tc";
    import { authFetch, getAuthContext } from "@mizip/tc";

    let router: any = getContext("router");
    let items: ItemMeta[] = $state([]);
    let loading = $state(false);
    let isDeepResult = $state(false);
    let error = $state("");
    let currentTagId: number | null = $state(null);
    let totalItems = $state(0);

    async function loadData(tag_ids: number[], deep = false) {
        loading = true;
        error = "";
        try {
            const res = await authFetch(
                deep ? "/api/nodes/deep-search" : "/api/nodes/by-tags",
                {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(
                        deep
                            ? {
                                  tag_ids,
                                  include_descendants: true,
                                  include_bound: true,
                                  include_related: true,
                              }
                            : tag_ids,
                    ),
                },
            );
            if (!res.ok) {
                const detail = await res.json().catch(() => ({}));
                throw new Error(
                    (detail as any)?.detail ||
                        `Request failed (${res.status})`,
                );
            }
            const data = await res.json();

            const uniqueTagIds = [
                ...new Set(data.items.flatMap((item: any) => item.tag_ids)),
            ] as number[];

            const tags_cache = await fetchTagsInfo(uniqueTagIds);

            items = data.items.map((e: any) => ({
                id: e.id,
                title: e.title,
                description: e.description,
                update_time: new Date(e.updated_at),
                tags: constructTagsById(e.tag_ids, tags_cache),
                data_type: e.data_type ?? null,
                creator_name: e.creator_name,
                creator_sub: e.creator_sub,
                status: e.status,
                visibility: e.visibility || "public",
                source_system: e.source_system ?? null,
                source_id: e.source_id ?? null,
                source_part: e.source_part ?? null,
                source_url: e.source_url ?? null,
                frozen: !!e.frozen,
                source_item: !!e.source_item,
            }));
            totalItems = data.total || 0;
            isDeepResult = deep;
        } catch (e: any) {
            items = [];
            totalItems = 0;
            error = e?.message || "Search failed";
        } finally {
            loading = false;
        }
    }

    function runDeepSearch() {
        if (currentTagId == null) return;
        loadData([currentTagId], true);
    }

    $effect(() => {
        const tag_id_str = router.route.getParams(
            "/tags/:tag_id/:tag_str",
        ).tag_id;
        const _auth = getAuthContext();
        currentTagId = Number(tag_id_str);
        loadData([currentTagId]).then(() => {});
    });
</script>

<Container class="my-2" fluid>
    <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
        <p class="text-muted small mb-0">
            {isDeepResult ? "Deep search results" : "Local tag match"} · Top
            {totalItems} items displayed.
        </p>
        <Button
            size="sm"
            color="primary"
            disabled={loading || currentTagId == null}
            onclick={runDeepSearch}
        >
            {loading ? "Searching..." : "Deep Search"}
        </Button>
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}

    {#if loading}
        <p class="text-muted">Loading...</p>
    {:else if items.length === 0}
        <p class="text-muted">No items found.</p>
    {:else}
        <ListGroup class="mt-2 d-flex flex-column gap-2">
            {#each items as item}
                <ResourceItem {item} />
            {/each}
        </ListGroup>
    {/if}
</Container>
