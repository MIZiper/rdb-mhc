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
        Row,
        Table,
    } from "@sveltestrap/sveltestrap";
    import { onMount } from "svelte";
    import { authFetch } from "../lib/auth";
    import { fetchAppConfig } from "../lib/api/config";
    import type { TagCategory, TagMeta } from "../types";
    import {
        createTag,
        createTagCategory,
        deleteTag,
        deleteTagCategory,
        fetchCategoryTags,
        fetchTagCategories,
        updateTag,
        updateTagCategory,
    } from "../lib/api/tags";

    interface EditableTag extends TagMeta {
        draftName: string;
        draftParentId: number | null;
        draftExposed: boolean;
    }

    let providerMode = $state("local");
    let metahubUiUrl = $state("");
    let categories: TagCategory[] = $state([]);
    let selectedCategoryId: number | null = $state(null);
    let tags: EditableTag[] = $state([]);
    let loading = $state(false);
    let syncing = $state(false);
    let error = $state("");
    let message = $state("");

    let newCategoryName = $state("");
    let categoryNameDraft = $state("");
    let newTagName = $state("");
    let newTagParentId: number | null = $state(null);
    let newTagExposed = $state(true);

    const isLocal = $derived(providerMode === "local");

    let orderedTags = $derived.by(() => {
        const byParent = new Map<number | null, EditableTag[]>();
        const ids = new Set(tags.map((t) => t.id));
        for (const tag of tags) {
            const parent =
                tag.draftParentId != null && ids.has(tag.draftParentId)
                    ? tag.draftParentId
                    : null;
            const list = byParent.get(parent) ?? [];
            list.push(tag);
            byParent.set(parent, list);
        }
        const result: { tag: EditableTag; depth: number }[] = [];
        const visited = new Set<number>();
        function visit(parent: number | null, depth: number) {
            for (const tag of byParent.get(parent) ?? []) {
                if (tag.id == null || visited.has(tag.id)) continue;
                visited.add(tag.id);
                result.push({ tag, depth });
                visit(tag.id, depth + 1);
            }
        }
        visit(null, 0);
        // Tags caught in an unexpected cycle are still shown.
        for (const tag of tags) {
            if (tag.id != null && !visited.has(tag.id)) {
                result.push({ tag, depth: 0 });
            }
        }
        return result;
    });

    function resetMessages() {
        error = "";
        message = "";
    }

    async function loadCategories() {
        categories = await fetchTagCategories();
        if (
            selectedCategoryId == null ||
            !categories.some((c) => c.id === selectedCategoryId)
        ) {
            selectedCategoryId = categories.length ? categories[0].id : null;
        }
        categoryNameDraft =
            categories.find((c) => c.id === selectedCategoryId)?.name ?? "";
        await loadTags();
    }

    async function loadTags() {
        resetMessages();
        if (selectedCategoryId == null) {
            tags = [];
            return;
        }
        loading = true;
        try {
            const list = await fetchCategoryTags(selectedCategoryId);
            tags = list.map((tag) => ({
                ...tag,
                draftName: tag.name,
                draftParentId: tag.parent_id ?? null,
                draftExposed: !!tag.exposed,
            }));
        } finally {
            loading = false;
        }
    }

    async function selectCategory(id: number) {
        selectedCategoryId = id;
        categoryNameDraft =
            categories.find((c) => c.id === id)?.name ?? "";
        newTagParentId = null;
        await loadTags();
    }

    async function addCategory() {
        resetMessages();
        const name = newCategoryName.trim();
        if (!name) return;
        try {
            const created = await createTagCategory(name);
            newCategoryName = "";
            selectedCategoryId = created.id;
            await loadCategories();
            message = `Created category "${created.name}"`;
        } catch (e: any) {
            error = e.message || "Failed to create category";
        }
    }

    async function renameCategory() {
        if (selectedCategoryId == null) return;
        resetMessages();
        const name = categoryNameDraft.trim();
        if (!name) return;
        try {
            await updateTagCategory(selectedCategoryId, name);
            await loadCategories();
            message = "Category renamed";
        } catch (e: any) {
            error = e.message || "Failed to rename category";
        }
    }

    async function removeCategory() {
        if (selectedCategoryId == null) return;
        if (!window.confirm("Delete this category?")) return;
        resetMessages();
        try {
            await deleteTagCategory(selectedCategoryId);
            selectedCategoryId = null;
            await loadCategories();
            message = "Category deleted";
        } catch (e: any) {
            error = e.message || "Failed to delete category";
        }
    }

    async function addTag() {
        if (selectedCategoryId == null) return;
        resetMessages();
        const name = newTagName.trim();
        if (!name) return;
        try {
            await createTag({
                name,
                category_id: selectedCategoryId,
                parent_id: newTagParentId,
                exposed: newTagExposed,
            });
            newTagName = "";
            newTagParentId = null;
            newTagExposed = true;
            await loadTags();
            message = "Tag created";
        } catch (e: any) {
            error = e.message || "Failed to create tag";
        }
    }

    async function saveTag(tag: EditableTag) {
        if (tag.id == null) return;
        resetMessages();
        try {
            await updateTag(tag.id, {
                name: tag.draftName.trim(),
                parent_id: tag.draftParentId,
                exposed: tag.draftExposed,
            });
            await loadTags();
            message = "Tag saved";
        } catch (e: any) {
            error = e.message || "Failed to save tag";
        }
    }

    async function removeTag(tag: EditableTag) {
        if (tag.id == null) return;
        if (!window.confirm(`Delete tag "${tag.draftName}"?`)) return;
        resetMessages();
        try {
            await deleteTag(tag.id);
            await loadTags();
            message = "Tag deleted";
        } catch (e: any) {
            error = e.message || "Failed to delete tag";
        }
    }

    async function syncFromProvider() {
        if (isLocal || syncing) return;
        resetMessages();
        syncing = true;
        try {
            const res = await authFetch("/api/admin/tags/sync", {
                method: "POST",
            });
            if (!res.ok) {
                const data = await res.json().catch(() => ({}));
                throw new Error(data.detail || "Failed to sync tags");
            }
            const data = await res.json();
            await loadCategories();
            message = `Synced ${data.synced?.tags ?? 0} tags from ${data.provider}`;
        } catch (e: any) {
            error = e.message || "Failed to sync tags";
        } finally {
            syncing = false;
        }
    }

    onMount(async () => {
        try {
            const cfg = await fetchAppConfig();
            providerMode = cfg?.tags?.mode ?? "local";
            metahubUiUrl = (cfg?.metahub?.ui_url || "").replace(/\/$/, "");
        } catch {
            providerMode = "local";
            metahubUiUrl = "";
        }
        await loadCategories();
    });
</script>

<Container class="my-3" fluid>
    <Row class="mb-3 align-items-center">
        <Col>
            <h4 class="mb-0">Tags</h4>
        </Col>
        <Col xs="auto" class="d-flex align-items-center gap-2">
            <Badge class="text-bg-secondary">provider: {providerMode}</Badge>
            {#if !isLocal}
                <Button
                    size="sm"
                    color="primary"
                    disabled={syncing}
                    onclick={syncFromProvider}
                >
                    {syncing ? "Syncing..." : "Sync now"}
                </Button>
            {/if}
        </Col>
    </Row>

    {#if !isLocal}
        <div class="alert alert-info">
            The tag catalog is managed by MetaHub. This view is read-only; edit
            tags in MetaHub and use Sync now to refresh the mirror. Click a tag
            name to open its MetaHub page.
        </div>
    {/if}

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}
    {#if message}
        <div class="alert alert-success">{message}</div>
    {/if}

    <Row class="g-3">
        <Col md={3}>
            <Card>
                <CardHeader>Categories</CardHeader>
                <CardBody>
                    {#if isLocal}
                        <div class="d-flex gap-1 mb-3">
                            <Input
                                placeholder="New category"
                                bind:value={newCategoryName}
                                onkeydown={(e) => {
                                    if (e.key === "Enter") addCategory();
                                }}
                            />
                            <Button
                                color="primary"
                                onclick={addCategory}>Add</Button
                            >
                        </div>
                    {/if}

                    <div class="d-flex flex-column gap-1">
                        {#each categories as category}
                            <Button
                                color={category.id === selectedCategoryId
                                    ? "primary"
                                    : "light"}
                                class="text-start"
                                onclick={() => selectCategory(category.id)}
                                >{category.name}</Button
                            >
                        {/each}
                        {#if categories.length === 0}
                            <p class="text-muted small mb-0">
                                No categories yet.
                            </p>
                        {/if}
                    </div>

                    {#if isLocal && selectedCategoryId != null}
                        <hr />
                        <div class="d-flex gap-1">
                            <Input
                                bind:value={categoryNameDraft}
                                aria-label="Category name"
                            />
                            <Button
                                color="secondary"
                                onclick={renameCategory}>Rename</Button
                            >
                            <Button
                                color="danger"
                                outline
                                onclick={removeCategory}>Delete</Button
                            >
                        </div>
                    {/if}
                </CardBody>
            </Card>
        </Col>

        <Col md={9}>
            <Card>
                <CardHeader>
                    Tags
                    {#if selectedCategoryId != null}
                        <span class="text-muted small ms-2">
                            in {categories.find((c) => c.id === selectedCategoryId)?.name}
                        </span>
                    {/if}
                </CardHeader>
                <CardBody>
                    {#if isLocal && selectedCategoryId != null}
                        <div class="d-flex flex-wrap gap-2 align-items-center mb-3">
                            <Input
                                class="flex-grow-1"
                                placeholder="New tag name"
                                bind:value={newTagName}
                                onkeydown={(e) => {
                                    if (e.key === "Enter") addTag();
                                }}
                            />
                            <Input
                                type="select"
                                class="w-auto"
                                bind:value={newTagParentId}
                                aria-label="Parent tag"
                            >
                                <option value={null}>No parent</option>
                                {#each tags as tag}
                                    <option value={tag.id}>{tag.name}</option>
                                {/each}
                            </Input>
                            <Input
                                type="checkbox"
                                label="Exposed"
                                bind:checked={newTagExposed}
                            />
                            <Button size="sm" color="primary" onclick={addTag}
                                >Add tag</Button
                            >
                        </div>
                    {/if}

                    {#if loading}
                        <p class="text-muted">Loading...</p>
                    {:else if orderedTags.length === 0}
                        <p class="text-muted mb-0">
                            No tags in this category.
                        </p>
                    {:else}
                        <Table size="sm" responsive class="align-middle mb-0">
                            <thead>
                                <tr>
                                    <th>Name</th>
                                    <th style="min-width: 12rem;">Parent</th>
                                    <th>Exposed</th>
                                    {#if isLocal}
                                        <th></th>
                                    {/if}
                                </tr>
                            </thead>
                            <tbody>
                                {#each orderedTags as entry (entry.tag.id)}
                                    <tr>
                                        <td>
                                            <div
                                                class="d-flex align-items-center"
                                                style="padding-left: {entry.depth * 1.25}rem"
                                            >
                                                {#if entry.depth > 0}
                                                    <span class="text-muted me-1">↳</span>
                                                {/if}
                                                {#if isLocal}
                                                    <Input
                                                                                bind:value={entry.tag.draftName}
                                                        aria-label="Tag name"
                                                    />
                                                {:else if metahubUiUrl && entry.tag.ref}
                                                    <a
                                                        href={`${metahubUiUrl}/tags/${encodeURIComponent(entry.tag.ref)}`}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                    >
                                                        {entry.tag.name} ↗
                                                    </a>
                                                {:else}
                                                    <span>{entry.tag.name}</span>
                                                {/if}
                                            </div>
                                        </td>
                                        <td>
                                            {#if isLocal}
                                                <Input
                                                                        type="select"
                                                    bind:value={entry.tag.draftParentId}
                                                    aria-label="Parent tag"
                                                >
                                                    <option value={null}>No parent</option>
                                                    {#each tags as candidate}
                                                        {#if candidate.id !== entry.tag.id}
                                                            <option value={candidate.id}>
                                                                {candidate.name}
                                                            </option>
                                                        {/if}
                                                    {/each}
                                                </Input>
                                            {:else}
                                                {tags.find(
                                                    (t) =>
                                                        t.id ===
                                                        entry.tag.draftParentId,
                                                )?.name ?? "—"}
                                            {/if}
                                        </td>
                                        <td>
                                            {#if isLocal}
                                                <Input
                                                    type="checkbox"
                                                    bind:checked={entry.tag.draftExposed}
                                                />
                                            {:else}
                                                <Badge
                                                    class={entry.tag.exposed
                                                        ? "text-bg-success"
                                                        : "text-bg-secondary"}
                                                >
                                                    {entry.tag.exposed
                                                        ? "exposed"
                                                        : "hidden"}
                                                </Badge>
                                            {/if}
                                        </td>
                                        {#if isLocal}
                                            <td class="text-nowrap">
                                                <Button
                                                                        color="primary"
                                                    class="me-1"
                                                    onclick={() =>
                                                        saveTag(entry.tag)}
                                                    >Save</Button
                                                >
                                                <Button
                                                                        color="danger"
                                                    outline
                                                    onclick={() =>
                                                        removeTag(entry.tag)}
                                                    >Delete</Button
                                                >
                                            </td>
                                        {/if}
                                    </tr>
                                {/each}
                            </tbody>
                        </Table>
                    {/if}
                </CardBody>
            </Card>
        </Col>
    </Row>
</Container>
