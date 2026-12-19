<script lang="ts">
    import {
        Badge,
        Button,
        Card,
        CardBody,
        CardHeader,
        Col,
        Container,
        Input,
        Label,
        Row,
    } from "@sveltestrap/sveltestrap";
    import { getContext, onMount } from "svelte";
    import type { ItemDetail, TagMeta } from "../types";
    import { authFetch, getAuthState, hasRole } from "../lib/auth";
    import { constructTagsById, fetchTagsInfo } from "../lib/api/tags";
    import { updateNodeState } from "../lib/api/nodes";
    import TagsSelector from "../components/TagsSelector.svelte";
    import TagChip from "../components/ui/TagChip.svelte";
    import {
        statusColor,
        statusLabel,
        visibilityColor,
    } from "../lib/utils/ui";

    let router: any = getContext("router");
    const item_id = router.route.getParams("/items/:id").id;

    let item: ItemDetail | null = $state(null);
    let error = $state("");
    let editMode = $state(false);
    let editTitle = $state("");
    let editDescription = $state("");
    let editVisibility = $state("public");
    let editTags: TagMeta[] = $state([]);
    let tagSelectorOpen = $state(false);
    let saving = $state(false);
    let statusSaving = $state(false);
    let selectedStatus = $state("");
    let statusError = $state("");

    const reviewStatuses = ["draft", "published", "archived"];

    function canEdit(): boolean {
        if (hasRole("nodes:edit_any")) return true;
        if (!item) return false;
        return item.status === "draft" && item.creator_sub === getAuthState().user?.sub;
    }

    async function load() {
        const res = await authFetch(`/api/nodes/${item_id}/meta`);
        if (!res.ok) {
            error = res.status === 404 ? "Resource not found" : "Failed to load resource";
            return;
        }
        const data = await res.json();
        const cache = await fetchTagsInfo(data.tag_ids ?? []);
        item = {
            id: data.id,
            title: data.title,
            description: data.description ?? "",
            created_at: data.updated_at ? new Date(data.updated_at) : null,
            update_time: new Date(data.updated_at),
            tags: constructTagsById(data.tag_ids ?? [], cache),
            creator_name: data.creator_name,
            creator_sub: data.creator_sub,
            status: data.status,
            visibility: data.visibility || "public",
        };
    }

    function startEdit() {
        if (!item) return;
        editMode = true;
        editTitle = item.title;
        editDescription = item.description;
        editVisibility = item.visibility;
        editTags = [...item.tags];
    }

    async function saveMeta() {
        if (!item || saving) return;
        saving = true;
        error = "";
        try {
            const res = await authFetch(`/api/nodes/${item.id}/meta`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    title: editTitle,
                    description: editDescription,
                    visibility: editVisibility,
                    tag_ids: editTags.map((t) => t.id),
                }),
            });
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                throw new Error(data.detail || "Failed to save");
            }
            editMode = false;
            await load();
        } catch (e: any) {
            error = e.message || "Failed to save";
        } finally {
            saving = false;
        }
    }

    async function saveStatus(status: string) {
        if (!item || !status || statusSaving) return;
        statusSaving = true;
        statusError = "";
        try {
            await updateNodeState(item.id!, status);
            selectedStatus = "";
            await load();
        } catch (e: any) {
            statusError = e.message || "Failed to update status";
        } finally {
            statusSaving = false;
        }
    }

    async function submitForReview() {
        await saveStatus("pending_review");
    }

    function unselectTag(tag: TagMeta) {
        editTags = editTags.filter((t) => t !== tag);
    }

    onMount(load);
</script>

<Container class="my-3" fluid>
    {#if item}
        <Row class="mb-3 align-items-center">
            <Col>
                <h4 class="mb-0">{item.title}</h4>
            </Col>
            <Col xs="auto" class="d-flex gap-2">
                <Badge class="text-bg-{visibilityColor(item.visibility)}">
                    {item.visibility}
                </Badge>
                <Badge class="text-bg-{statusColor(item.status)}">
                    {statusLabel(item.status)}
                </Badge>
            </Col>
        </Row>

        {#if error}
            <div class="alert alert-danger">{error}</div>
        {/if}

        <Card>
            <CardHeader>Metadata</CardHeader>
            <CardBody>
                {#if editMode}
                    <Label>Title</Label>
                    <Input bind:value={editTitle} />
                    <Label class="mt-2">Description</Label>
                    <Input type="textarea" bind:value={editDescription} />
                    <Label class="mt-2">Visibility</Label>
                    <Input bind:value={editVisibility} />
                    <div class="mt-2 d-flex flex-wrap gap-1 align-items-center">
                        {#each editTags as tag}
                            <Badge class="d-inline-flex align-items-center gap-1">
                                {tag.name}
                                <button
                                    type="button"
                                    class="btn-close btn-close-white"
                                    style="font-size:0.6rem;"
                                    aria-label="Remove {tag.name}"
                                    onclick={() => unselectTag(tag)}
                                ></button>
                            </Badge>
                        {/each}
                        <Button size="sm" color="link" onclick={() => (tagSelectorOpen = true)}>
                            Edit tags
                        </Button>
                    </div>
                    <div class="mt-3 d-flex gap-2">
                        <Button color="primary" disabled={saving} onclick={saveMeta}>
                            {saving ? "Saving..." : "Save"}
                        </Button>
                        <Button color="secondary" onclick={() => (editMode = false)}>Cancel</Button>
                    </div>
                {:else}
                    <p>{item.description}</p>
                    <div class="d-flex flex-wrap gap-1">
                        {#each item.tags as tag}
                            <TagChip {tag} />
                        {/each}
                    </div>
                    <p class="text-muted small mt-2 mb-0">
                        Created by {item.creator_name || item.creator_sub || "unknown"}
                    </p>
                {/if}
            </CardBody>
            {#if !editMode}
                <div class="p-3 border-top d-flex flex-wrap align-items-center gap-2">
                    {#if canEdit()}
                        <Button color="secondary" onclick={startEdit}>Edit</Button>
                    {/if}

                    {#if hasRole("nodes:review") && item.status === "pending_review"}
                        <Input
                            type="select"
                            class="w-auto"
                            bind:value={selectedStatus}
                            aria-label="Review status"
                        >
                            <option value="" disabled>Select new status...</option>
                            {#each reviewStatuses as reviewStatus}
                                <option value={reviewStatus}>{statusLabel(reviewStatus)}</option>
                            {/each}
                        </Input>
                        <Button
                            color="primary"
                            disabled={statusSaving || !selectedStatus}
                            onclick={() => saveStatus(selectedStatus)}
                        >
                            {statusSaving ? "Saving..." : "Update status"}
                        </Button>
                        {#if statusError}
                            <span class="text-danger small">{statusError}</span>
                        {/if}
                    {:else if item.status === "draft" && canEdit()}
                        {#if statusError}
                            <span class="text-danger small">{statusError}</span>
                        {/if}
                        <Button color="primary" disabled={statusSaving} onclick={submitForReview}>
                            {statusSaving ? "Submitting..." : "Submit for review"}
                        </Button>
                    {:else if item.status === "pending_review"}
                        <span class="text-secondary small">Waiting for review.</span>
                    {/if}
                </div>
            {/if}
        </Card>
    {:else if error}
        <p class="text-danger">{error}</p>
    {:else}
        <p class="text-muted">Loading...</p>
    {/if}
</Container>

{#if tagSelectorOpen}
    <TagsSelector
        isOpen={true}
        initialTags={editTags}
        allowEmpty
        onSelect={(tags) => {
            editTags = tags;
            tagSelectorOpen = false;
        }}
        onCancel={() => (tagSelectorOpen = false)}
    />
{/if}
