<script lang="ts">
    import { onMount, untrack } from "svelte";
    import {
        Button,
        Modal,
        ModalBody,
        ModalFooter,
        ModalHeader,
    } from "@sveltestrap/sveltestrap";
    import { getCategories, getTags } from "./api";
    import TagChecklist from "./TagChecklist.svelte";
    import type { Category, Tag } from "./types";

    interface SelectedTag {
        id?: number | null;
        name: string;
        parent_id?: number | null;
    }

    let {
        onSelect = null,
        onCancel = null,
        isOpen = true,
        initialTags = [],
        allowEmpty = false,
    }: {
        onSelect: ((tags: SelectedTag[]) => void) | null;
        isOpen: boolean;
        onCancel: (() => void) | null;
        initialTags?: SelectedTag[];
        allowEmpty?: boolean;
    } = $props();

    let categories: Category[] = $state([]);
    let tags: Tag[] = $state([]);
    let selectedIds: number[] = $state([]);
    let error = $state("");
    let loading = $state(true);

    const selectedTags = $derived(
        tags.filter((tag) => selectedIds.includes(tag.id)),
    );

    onMount(async () => {
        try {
            const [categoryRows, tagRows] = await Promise.all([
                getCategories(),
                getTags(),
            ]);
            categories = categoryRows;
            tags = tagRows;
            const initial = untrack(() => initialTags);
            selectedIds = tagRows
                .filter((tag) =>
                    initial.some(
                        (item) =>
                            (item.id != null && item.id === tag.id) ||
                            item.name === tag.name,
                    ),
                )
                .map((tag) => tag.id);
        } catch (e: any) {
            error = e.message || "Failed to load tags";
        } finally {
            loading = false;
        }
    });
</script>

<Modal {isOpen}>
    <ModalHeader>Tags selector</ModalHeader>
    <ModalBody>
        {#if error}
            <div class="alert alert-danger">{error}</div>
        {/if}
        {#if loading}
            <p class="text-muted mb-0">Loading...</p>
        {:else}
            <TagChecklist
                {tags}
                {categories}
                selected={selectedIds}
                onchange={(ids) => (selectedIds = ids)}
            />
        {/if}
    </ModalBody>
    <ModalFooter>
        <Button
            color="primary"
            disabled={selectedTags.length === 0 && !allowEmpty}
            onclick={() => onSelect?.(selectedTags)}
        >
            Submit
        </Button>
        <Button color="secondary" onclick={() => onCancel?.()}>Cancel</Button>
    </ModalFooter>
</Modal>
