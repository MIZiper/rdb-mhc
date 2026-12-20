<script lang="ts">
    import { getContext, onMount } from "svelte";
    import {
        Badge,
        Button,
        Card,
        CardBody,
        CardHeader,
        Col,
        Container,
        FormGroup,
        Input,
        Label,
        Modal,
        ModalBody,
        ModalFooter,
        ModalHeader,
        Row,
        Spinner,
        Table,
    } from "@sveltestrap/sveltestrap";
    import {
        createCategory,
        createTag,
        deleteCategory,
        deleteTag,
        getCategories,
        getClient,
        getTags,
        updateCategory,
        updateTag,
    } from "../lib/api";
    import { auth } from "../lib/auth.svelte";
    import type { Category, Client, Tag } from "../lib/types";

    const router = getContext<any>("router");
    router.route.getParams("/clients/:id");
    const clientId = Number(router.route.params.id);

    let client: Client | null = $state(null);
    let categories: Category[] = $state([]);
    let tags: Tag[] = $state([]);
    let activeCategoryId: number | null = $state(null);
    let search = $state("");
    let loading = $state(true);
    let error = $state("");
    let message = $state("");

    let categoryModalOpen = $state(false);
    let editingCategory: Category | null = $state(null);
    let categoryNameDraft = $state("");
    let categoryError = $state("");
    let categorySaving = $state(false);

    let tagModalOpen = $state(false);
    let editingTag: Tag | null = $state(null);
    let tagNameDraft = $state("");
    let tagParentId: number | null = $state(null);
    let tagExposed: boolean = $state(false);
    let tagError = $state("");
    let tagSaving = $state(false);

    const activeCategory = $derived(
        categories.find((category) => category.id === activeCategoryId) ?? null,
    );

    const categoryTags = $derived(
        activeCategoryId == null
            ? []
            : tags.filter((tag) => tag.category_id === activeCategoryId),
    );

    const orderedTags = $derived.by(() => {
        const term = search.trim().toLowerCase();
        const visible = term
            ? categoryTags.filter((tag) =>
                  tag.name.toLowerCase().includes(term),
              )
            : categoryTags;
        const ids = new Set(visible.map((tag) => tag.id));
        const byParent = new Map<number | null, Tag[]>();
        for (const tag of visible) {
            const parent =
                tag.parent_id != null && ids.has(tag.parent_id)
                    ? tag.parent_id
                    : null;
            const group = byParent.get(parent) ?? [];
            group.push(tag);
            byParent.set(parent, group);
        }
        const result: { tag: Tag; depth: number }[] = [];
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
        for (const tag of visible) {
            if (!visited.has(tag.id)) result.push({ tag, depth: 0 });
        }
        return result;
    });

    const parentOptions = $derived.by(() => {
        if (!editingTag) return categoryTags;
        const excluded = new Set<number>([editingTag.id]);
        const childrenByParent = new Map<number, Tag[]>();
        for (const tag of categoryTags) {
            if (tag.parent_id == null) continue;
            const group = childrenByParent.get(tag.parent_id) ?? [];
            group.push(tag);
            childrenByParent.set(tag.parent_id, group);
        }
        const stack = [editingTag.id];
        while (stack.length) {
            const current = stack.pop()!;
            for (const child of childrenByParent.get(current) ?? []) {
                if (!excluded.has(child.id)) {
                    excluded.add(child.id);
                    stack.push(child.id);
                }
            }
        }
        return categoryTags.filter((tag) => !excluded.has(tag.id));
    });

    function clearMessages() {
        error = "";
        message = "";
    }

    async function load() {
        loading = true;
        clearMessages();
        try {
            const [clientRow, categoryRows, tagRows] = await Promise.all([
                getClient(clientId),
                getCategories(clientId),
                getTags({ client_id: clientId }),
            ]);
            client = clientRow;
            categories = categoryRows;
            tags = tagRows;
            if (
                activeCategoryId == null ||
                !categories.some((category) => category.id === activeCategoryId)
            ) {
                activeCategoryId = categories.length ? categories[0].id : null;
            }
        } catch (e: any) {
            error = e.message || "Failed to load client";
        } finally {
            loading = false;
        }
    }

    async function reloadCatalog() {
        const [categoryRows, tagRows] = await Promise.all([
            getCategories(clientId),
            getTags({ client_id: clientId }),
        ]);
        categories = categoryRows;
        tags = tagRows;
        if (
            activeCategoryId != null &&
            !categories.some((category) => category.id === activeCategoryId)
        ) {
            activeCategoryId = categories.length ? categories[0].id : null;
        }
    }

    function openCategoryModal(category: Category | null) {
        editingCategory = category;
        categoryNameDraft = category?.name ?? "";
        categoryError = "";
        categoryModalOpen = true;
    }

    function closeCategoryModal() {
        categoryModalOpen = false;
        categoryError = "";
    }

    async function saveCategory() {
        const name = categoryNameDraft.trim();
        if (!name) {
            categoryError = "Category name is required";
            return;
        }
        categorySaving = true;
        categoryError = "";
        try {
            if (editingCategory) {
                const updated = await updateCategory(editingCategory.id, name);
                categories = categories.map((category) =>
                    category.id === updated.id ? updated : category,
                );
                message = `Renamed category to "${updated.name}"`;
            } else {
                const created = await createCategory(clientId, name);
                categories = [...categories, created];
                activeCategoryId = created.id;
                message = `Created category "${created.name}"`;
            }
            closeCategoryModal();
            await load();
        } catch (e: any) {
            categoryError = e.message || "Failed to save category";
        } finally {
            categorySaving = false;
        }
    }

    async function removeCategory(category: Category) {
        if (
            !window.confirm(
                `Delete category "${category.name}"? It must not contain tags.`,
            )
        )
            return;
        clearMessages();
        try {
            await deleteCategory(category.id);
            if (activeCategoryId === category.id) activeCategoryId = null;
            await load();
            message = `Deleted category "${category.name}"`;
        } catch (e: any) {
            error = e.message || "Failed to delete category";
        }
    }

    function openTagModal(tag: Tag | null) {
        if (!activeCategory) return;
        editingTag = tag;
        tagNameDraft = tag?.name ?? "";
        tagParentId = tag?.parent_id ?? null;
        tagExposed = tag?.exposed ?? false;
        tagError = "";
        tagModalOpen = true;
    }

    function closeTagModal() {
        tagModalOpen = false;
        tagError = "";
    }

    async function saveTag() {
        if (!activeCategory) return;
        const name = tagNameDraft.trim();
        if (!name) {
            tagError = "Tag name is required";
            return;
        }
        tagSaving = true;
        tagError = "";
        try {
            if (editingTag) {
                await updateTag(editingTag.id, {
                    name,
                    exposed: tagExposed,
                    parent_id: tagParentId,
                });
                message = `Updated tag "${name}"`;
            } else {
                await createTag(activeCategory.id, {
                    name,
                    exposed: tagExposed,
                    parent_id: tagParentId,
                });
                message = `Created tag "${name}"`;
            }
            closeTagModal();
            await load();
        } catch (e: any) {
            tagError = e.message || "Failed to save tag";
        } finally {
            tagSaving = false;
        }
    }

    async function removeTag(tag: Tag) {
        if (!window.confirm(`Delete tag "${tag.name}"?`)) return;
        clearMessages();
        try {
            await deleteTag(tag.id);
            await load();
            message = `Deleted tag "${tag.name}"`;
        } catch (e: any) {
            error = e.message || "Failed to delete tag";
        }
    }

    onMount(load);
</script>

<Container fluid class="py-3">
    <div class="mb-3">
        <a href="/clients" class="small">&larr; Back to clients</a>
        {#if client}
            <div class="d-flex flex-wrap align-items-baseline gap-2 mt-1">
                <h4 class="mb-0">{client.name}</h4>
                <code>{client.key}</code>
                {#if client.host}
                    <span class="text-muted small">{client.host}</span>
                {/if}
            </div>
        {/if}
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}
    {#if message}
        <div class="alert alert-success">{message}</div>
    {/if}

    {#if loading && !client}
        <div class="text-center py-5"><Spinner /></div>
    {:else}
        <Row class="g-3">
            <Col lg="3">
                <Card>
                    <CardHeader class="d-flex align-items-center justify-content-between">
                        <span>Categories</span>
                        {#if auth.canEdit}
                            <Button
                                size="sm"
                                color="primary"
                                onclick={() => openCategoryModal(null)}
                            >
                                Add
                            </Button>
                        {/if}
                    </CardHeader>
                    <CardBody class="p-2">
                        {#if categories.length === 0}
                            <p class="text-muted small mb-0 p-2">
                                No categories yet.
                            </p>
                        {:else}
                            <div class="list-group list-group-flush">
                                {#each categories as category (category.id)}
                                    <button
                                        type="button"
                                        class="list-group-item list-group-item-action d-flex justify-content-between align-items-center {category.id ===
                                        activeCategoryId
                                            ? 'active'
                                            : ''}"
                                        onclick={() =>
                                            (activeCategoryId = category.id)}
                                    >
                                        <span>{category.name}</span>
                                        <span class="badge text-bg-secondary">
                                            {category.tag_count}
                                        </span>
                                    </button>
                                {/each}
                            </div>
                        {/if}
                    </CardBody>
                </Card>
            </Col>

            <Col lg="9">
                <Card>
                    <CardHeader>
                        <div class="d-flex flex-wrap align-items-center gap-2">
                            <span class="fw-semibold">
                                Tags
                                {#if activeCategory}
                                    <span class="text-muted small ms-1">
                                        in {activeCategory.name}
                                    </span>
                                {/if}
                            </span>
                            {#if activeCategory}
                                {#if auth.canEdit}
                                    <Button
                                        size="sm"
                                        color="primary"
                                        onclick={() => openTagModal(null)}
                                    >
                                        Add Tag
                                    </Button>
                                    <Button
                                        size="sm"
                                        color="secondary"
                                        outline
                                        onclick={() =>
                                            openCategoryModal(activeCategory)}
                                    >
                                        Rename Category
                                    </Button>
                                {/if}
                                {#if auth.canAdmin}
                                    <Button
                                        size="sm"
                                        color="danger"
                                        outline
                                        onclick={() =>
                                            removeCategory(activeCategory)}
                                    >
                                        Delete Category
                                    </Button>
                                {/if}
                            {/if}
                            <div class="ms-auto" style="min-width: 12rem;">
                                <Input
                                    type="search"
                                    placeholder="Search tags..."
                                    bind:value={search}
                                    aria-label="Search tags"
                                />
                            </div>
                        </div>
                    </CardHeader>
                    <CardBody class="p-0">
                        {#if !activeCategory}
                            <p class="text-muted p-3 mb-0">
                                Select or create a category to manage its tags.
                            </p>
                        {:else if orderedTags.length === 0}
                            <p class="text-muted p-3 mb-0">
                                No tags in this category.
                            </p>
                        {:else}
                            <Table responsive hover class="align-middle mb-0">
                                <thead>
                                    <tr>
                                        <th>Name</th>
                                        <th>Parent</th>
                                        <th>Exposed</th>
                                        <th class="text-end">Bindings</th>
                                        <th></th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {#each orderedTags as entry (entry.tag.id)}
                                        <tr>
                                            <td>
                                                <div
                                                    style="padding-left: {entry
                                                        .depth * 1.25}rem"
                                                >
                                                    {#if entry.depth > 0}
                                                        <span class="text-muted me-1"
                                                            >↳</span
                                                        >
                                                    {/if}
                                                    <a
                                                        href={`/tags/${encodeURIComponent(entry.tag.ref)}`}
                                                    >
                                                        {entry.tag.name}
                                                    </a>
                                                </div>
                                            </td>
                                            <td class="text-muted small">
                                                {entry.tag.parent_id == null
                                                    ? "—"
                                                    : categoryTags.find(
                                                          (tag) =>
                                                              tag.id ===
                                                              entry.tag.parent_id,
                                                      )?.name ?? "—"}
                                            </td>
                                            <td>
                                                {#if entry.tag.exposed}
                                                    <Badge color="success"
                                                        >exposed</Badge
                                                    >
                                                {:else}
                                                    <Badge color="secondary"
                                                        >hidden</Badge
                                                    >
                                                {/if}
                                            </td>
                                            <td class="text-end">
                                                {entry.tag.binding_count}
                                            </td>
                                            <td class="text-end text-nowrap">
                                                {#if auth.canEdit}
                                                    <Button
                                                        size="sm"
                                                        color="secondary"
                                                        onclick={() =>
                                                            openTagModal(
                                                                entry.tag,
                                                            )}
                                                    >
                                                        Edit
                                                    </Button>
                                                {/if}
                                                {#if auth.canAdmin}
                                                    <Button
                                                        size="sm"
                                                        color="danger"
                                                        class="ms-1"
                                                        onclick={() =>
                                                            removeTag(
                                                                entry.tag,
                                                            )}
                                                    >
                                                        Delete
                                                    </Button>
                                                {/if}
                                            </td>
                                        </tr>
                                    {/each}
                                </tbody>
                            </Table>
                        {/if}
                    </CardBody>
                </Card>
            </Col>
        </Row>
    {/if}
</Container>

<Modal isOpen={categoryModalOpen} toggle={closeCategoryModal}>
    <ModalHeader>
        {editingCategory ? "Rename Category" : "Add Category"}
    </ModalHeader>
    <ModalBody>
        {#if categoryError}
            <div class="alert alert-danger">{categoryError}</div>
        {/if}
        <FormGroup>
            <Label for="category-name">Name</Label>
            <Input
                id="category-name"
                bind:value={categoryNameDraft}
                disabled={categorySaving}
            />
        </FormGroup>
    </ModalBody>
    <ModalFooter>
        <Button color="primary" onclick={saveCategory} disabled={categorySaving}>
            {categorySaving ? "Saving..." : "Save"}
        </Button>
        <Button
            color="secondary"
            onclick={closeCategoryModal}
            disabled={categorySaving}
        >
            Cancel
        </Button>
    </ModalFooter>
</Modal>

<Modal isOpen={tagModalOpen} toggle={closeTagModal}>
    <ModalHeader>{editingTag ? "Edit Tag" : "Add Tag"}</ModalHeader>
    <ModalBody>
        {#if tagError}
            <div class="alert alert-danger">{tagError}</div>
        {/if}
        <FormGroup>
            <Label for="tag-name">Name</Label>
            <Input
                id="tag-name"
                bind:value={tagNameDraft}
                disabled={tagSaving}
            />
        </FormGroup>
        <FormGroup>
            <Label for="tag-parent">Parent tag</Label>
            <Input
                id="tag-parent"
                type="select"
                bind:value={tagParentId}
                disabled={tagSaving}
            >
                <option value={null}>No parent</option>
                {#each parentOptions as option (option.id)}
                    <option value={option.id}>{option.name}</option>
                {/each}
            </Input>
        </FormGroup>
        <FormGroup check>
            <Input
                id="tag-exposed"
                type="checkbox"
                bind:checked={tagExposed}
                disabled={tagSaving}
            />
            <Label for="tag-exposed" check>
                Exposed to downstream TC applications
            </Label>
        </FormGroup>
    </ModalBody>
    <ModalFooter>
        <Button color="primary" onclick={saveTag} disabled={tagSaving}>
            {tagSaving ? "Saving..." : "Save"}
        </Button>
        <Button color="secondary" onclick={closeTagModal} disabled={tagSaving}>
            Cancel
        </Button>
    </ModalFooter>
</Modal>
