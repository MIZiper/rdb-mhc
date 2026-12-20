<script lang="ts">
    import type { Category, Tag } from "./types";

    let {
        tags,
        categories,
        selected,
        onchange,
        emptyText = "No tags available.",
    }: {
        tags: Tag[];
        categories: Category[];
        selected: number[];
        onchange: (ids: number[]) => void;
        emptyText?: string;
    } = $props();

    let search = $state("");

    interface Row {
        tag: Tag;
        depth: number;
    }

    function orderCategory(categoryId: number, source: Tag[]): Row[] {
        const list = source.filter((tag) => tag.category_id === categoryId);
        const ids = new Set(list.map((tag) => tag.id));
        const byParent = new Map<number | null, Tag[]>();
        for (const tag of list) {
            const parent =
                tag.parent_id != null && ids.has(tag.parent_id)
                    ? tag.parent_id
                    : null;
            const group = byParent.get(parent) ?? [];
            group.push(tag);
            byParent.set(parent, group);
        }
        const result: Row[] = [];
        const visited = new Set<number>();
        function visit(parent: number | null, depth: number) {
            for (const tag of byParent.get(parent) ?? []) {
                if (visited.has(tag.id)) continue;
                visited.add(tag.id);
                result.push({ tag, depth });
                visit(tag.id, depth + 1);
            }
        }
        visit(null, 0);
        for (const tag of list) {
            if (!visited.has(tag.id)) result.push({ tag, depth: 0 });
        }
        return result;
    }

    const sections = $derived.by(() => {
        const term = search.trim().toLowerCase();
        const matching = term
            ? tags.filter((tag) => tag.name.toLowerCase().includes(term))
            : tags;
        const result: { category: Category; rows: Row[] }[] = [];
        for (const category of categories) {
            const rows = orderCategory(category.id, matching);
            if (rows.length) result.push({ category, rows });
        }
        return result;
    });

    function toggle(id: number) {
        if (selected.includes(id)) {
            onchange(selected.filter((value) => value !== id));
        } else {
            onchange([...selected, id]);
        }
    }
</script>

<div class="tag-checklist border rounded">
    <div class="p-2 border-bottom bg-body-tertiary">
        <input
            class="form-control form-control-sm"
            placeholder="Filter tags..."
            bind:value={search}
        />
    </div>
    <div class="tag-checklist-scroll p-2">
        {#if sections.length === 0}
            <p class="text-muted small mb-0">{emptyText}</p>
        {:else}
            {#each sections as section (section.category.id)}
                <div class="mb-2">
                    <div class="small fw-semibold text-secondary mb-1">
                        {section.category.name}
                    </div>
                    {#each section.rows as row (row.tag.id)}
                        <label
                            class="d-flex align-items-center gap-2 py-1"
                            style="padding-left: {row.depth * 1.25}rem"
                        >
                            <input
                                class="form-check-input mt-0"
                                type="checkbox"
                                checked={selected.includes(row.tag.id)}
                                onchange={() => toggle(row.tag.id)}
                            />
                            <span>{row.tag.name}</span>
                            {#if !row.tag.exposed}
                                <span class="badge text-bg-light border"
                                    >hidden</span
                                >
                            {/if}
                        </label>
                    {/each}
                </div>
            {/each}
        {/if}
    </div>
</div>

<style>
    .tag-checklist-scroll {
        max-height: 18rem;
        overflow-y: auto;
    }
</style>
