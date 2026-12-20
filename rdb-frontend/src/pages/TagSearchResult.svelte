<script lang="ts">
    import { Container, ListGroup } from "@sveltestrap/sveltestrap";
    import ResourceItem from "../components/ResourceItem.svelte";
    import type { ItemMeta } from "../types";

    import { getContext, onMount } from "svelte";
    import { constructTagsById, fetchTagsInfo } from "@mizip/tc";
    import { authFetch, getAuthContext } from "@mizip/tc";

    let router: any = getContext("router");
    let items: ItemMeta[] = $state([]);
    let loading = $state(false);

    let totalItems = $state(0);

    async function loadData(tag_ids: number[]) {
        loading = true;

        const res = await authFetch(`/api/nodes/deep-search`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ tag_ids }),
        });
        if (!res.ok) return;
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

        loading = false;
    }

    $effect(() => {
        const tag_id_str = router.route.getParams(
            "/tags/:tag_id/:tag_str",
        ).tag_id;
        const _auth = getAuthContext();
        loadData([Number(tag_id_str)]).then(() => {});
    });
</script>

<Container class="my-2" fluid>
    {#if loading}
        <p class="text-muted">Loading...</p>
    {:else}
        <p class="text-muted small">
            Top {totalItems} items displayed.
        </p>

        <ListGroup class="mt-2 d-flex flex-column gap-2">
            {#each items as item}
                <ResourceItem {item} />
            {/each}
        </ListGroup>
    {/if}
</Container>
