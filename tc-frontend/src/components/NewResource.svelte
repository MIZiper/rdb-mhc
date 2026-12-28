<script lang="ts">
    import TagsSelector from "./TagsSelector.svelte";
    import type { TagMeta } from "../types";
    import {
        Badge,
        Button,
        Card,
        CardBody,
        CardFooter,
        CardHeader,
        CardTitle,
        Col,
        Container,
        Input,
        Label,
        Row,
    } from "@sveltestrap/sveltestrap";
    import { getContext } from "svelte";
    import type { ItemMeta } from "../types";
    import { authFetch } from "../lib/auth";

    const router: any = getContext("router");

    let item: ItemMeta = $state({
        title: "",
        description: "",
        id: null,
        update_time: new Date(),
        tags: [],
        creator_name: null,
        creator_sub: null,
        status: "draft",
        visibility: "public",
    });
    let tagSelectorOpen: boolean = $state(false);
    let visibilityPreset: string = $state("public");
    let customVisibility: string = $state("");

    let {
        onSubmit,
        class: className = "",
    }: {
        onSubmit?: (item: ItemMeta) => void;
        class?: string;
    } = $props();

    function useTags(_tags: TagMeta[]) {
        if (item) {
            item.tags = _tags;
        }
        tagSelectorOpen = false;
    }

    function removeTag(tag: TagMeta) {
        item.tags = item.tags.filter((t) => t !== tag);
    }

    let saving = $state(false);
    let errorMsg = $state("");

    $effect(() => {
        if (visibilityPreset !== "__custom__") {
            item.visibility = visibilityPreset;
        }
    });

    async function addResource() {
        saving = true;
        errorMsg = "";
        try {
            const res = await authFetch(`/api/nodes/`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    title: item.title,
                    description: item.description,
                    tag_ids: item.tags.map((e) => e.id),
                    visibility: item.visibility,
                }),
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                errorMsg = err.detail || "Failed to create resource";
            } else {
                const data = await res.json();
                router.navigate(`/items/${data.id}`);
            }
        } catch (e: any) {
            errorMsg = e.message;
        } finally {
            saving = false;
        }
    }
</script>

<Card class={className}>
    <CardHeader>
        <CardTitle>New Resource</CardTitle>
    </CardHeader>
    <CardBody>
        <Label>Title</Label>
        <Input type="text" bind:value={item.title} />
        <Label>Description</Label>
        <Input type="textarea" bind:value={item.description} />

        <Label>Visibility</Label>
        <Input type="select" bind:value={visibilityPreset}>
            <option value="public">Public</option>
            <option value="internal">Internal</option>
            <option value="confidential">Confidential</option>
            <option value="__custom__">Custom...</option>
        </Input>
        {#if visibilityPreset === "__custom__"}
            <Input
                type="text"
                class="mt-2"
                placeholder="e.g. proj_a"
                bind:value={customVisibility}
                oninput={() => {
                    item.visibility = customVisibility;
                }}
            />
        {/if}

        <Label class="mt-4">Tags</Label>
        <div class="d-flex flex-wrap align-items-center gap-1">
            {#each item.tags as tag (tag.id ?? tag.name)}
                <Badge class="d-inline-flex align-items-center gap-1 pe-1">
                    {tag.name}
                    <button
                        type="button"
                        class="btn-close btn-close-white"
                        style="font-size:0.6rem;"
                        aria-label="Remove {tag.name}"
                        title="Remove"
                        onclick={() => removeTag(tag)}
                    ></button>
                </Badge>
            {/each}
            {#if item.tags.length === 0}
                <span class="small text-secondary">No tags selected</span>
            {/if}
            <Button
                size="sm"
                color="link"
                class="p-0 ms-1"
                onclick={() => {
                    tagSelectorOpen = true;
                }}>Edit Tags</Button
            >
        </div>
    </CardBody>
    <CardFooter>
        {#if errorMsg}
            <div class="text-danger mb-2">{errorMsg}</div>
        {/if}
        <Button
            color="primary"
            disabled={saving}
            onclick={() => {
                if (onSubmit) onSubmit(item);
                else addResource();
            }}>{saving ? "Saving..." : "Add Resource"}</Button
        >
    </CardFooter>
</Card>

{#if tagSelectorOpen}
    <TagsSelector
        isOpen={true}
        initialTags={item.tags}
        allowEmpty
        onSelect={useTags}
        onCancel={() => {
            tagSelectorOpen = false;
        }}
    />
{/if}
