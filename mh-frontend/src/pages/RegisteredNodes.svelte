<script lang="ts">
    import { onMount } from "svelte";
    import {
        Badge,
        Button,
        Card,
        CardBody,
        Container,
        FormGroup,
        Input,
        Label,
        Modal,
        ModalBody,
        ModalFooter,
        ModalHeader,
        Spinner,
        Table,
    } from "@sveltestrap/sveltestrap";
    import {
        createBinding,
        deleteBinding,
        getBindings,
        getCategories,
        getClients,
        getTags,
        updateBinding,
    } from "../lib/api";
    import { auth } from "../lib/auth.svelte";
    import TagChecklist from "../lib/TagChecklist.svelte";
    import type { Binding, Category, Client, Tag } from "../lib/types";

    let bindings: Binding[] = $state([]);
    let clients: Client[] = $state([]);
    let categories: Category[] = $state([]);
    let tags: Tag[] = $state([]);
    let loading = $state(true);
    let error = $state("");
    let message = $state("");
    let filterClientId: number | null = $state(null);
    let filterTagId: number | null = $state(null);

    let modalOpen = $state(false);
    let editing: Binding | null = $state(null);
    let formClientId: number | null = $state(null);
    let formTagId: number | null = $state(null);
    let formNodeId = $state("");
    let formNodeTagIds: number[] = $state([]);
    let formDescription = $state("");
    let formLink = $state("");
    let modalError = $state("");
    let saving = $state(false);

    const tagById = $derived(
        Object.fromEntries(tags.map((tag) => [tag.id, tag])) as Record<
            number,
            Tag
        >,
    );
    const clientById = $derived(
        Object.fromEntries(clients.map((client) => [client.id, client])) as Record<
            number,
            Client
        >,
    );
    const clientCategoryIds = $derived(
        formClientId == null
            ? null
            : new Set(
                  categories
                      .filter((category) => category.client_id === formClientId)
                      .map((category) => category.id),
              ),
    );
    const formCategories = $derived(
        formClientId == null
            ? categories
            : categories.filter((category) => category.client_id === formClientId),
    );
    const formTags = $derived(
        formClientId == null
            ? tags
            : tags.filter((tag) => clientCategoryIds?.has(tag.category_id)),
    );
    const tagOptions = $derived(
        formClientId == null
            ? tags
            : tags.filter((tag) => clientCategoryIds?.has(tag.category_id)),
    );

    function tagName(id: number): string {
        return tagById[id]?.name ?? `#${id}`;
    }

    async function load() {
        loading = true;
        error = "";
        try {
            const [bindingData, clientRows, categoryRows, tagRows] =
                await Promise.all([
                    getBindings({
                        client_id: filterClientId ?? undefined,
                        tag_id: filterTagId ?? undefined,
                    }),
                    getClients(),
                    getCategories(),
                    getTags(),
                ]);
            bindings = bindingData.items;
            clients = clientRows;
            categories = categoryRows;
            tags = tagRows;
        } catch (e: any) {
            error = e.message || "Failed to load bindings";
        } finally {
            loading = false;
        }
    }

    function openCreate() {
        editing = null;
        formClientId = clients[0]?.id ?? null;
        formTagId = null;
        formNodeId = "";
        formNodeTagIds = [];
        formDescription = "";
        formLink = "";
        modalError = "";
        modalOpen = true;
    }

    function openEdit(binding: Binding) {
        editing = binding;
        formClientId = binding.client_id;
        formTagId = binding.tag_id;
        formNodeId = binding.client_node_id;
        formNodeTagIds = [...binding.node_tag_ids];
        formDescription = binding.description ?? "";
        formLink = binding.link ?? "";
        modalError = "";
        modalOpen = true;
    }

    function closeModal() {
        modalOpen = false;
        modalError = "";
    }

    async function save() {
        if (formClientId == null || formTagId == null) {
            modalError = "Client and tag are required";
            return;
        }
        if (!formNodeId.trim()) {
            modalError = "Node UUID is required";
            return;
        }
        saving = true;
        modalError = "";
        try {
            const payload = {
                tag_id: formTagId,
                client_id: formClientId,
                client_node_id: formNodeId.trim(),
                node_tag_ids: formNodeTagIds,
                description: formDescription.trim() || null,
                link: formLink.trim() || null,
            };
            if (editing) {
                await updateBinding(editing.id, payload);
                message = "Updated binding";
            } else {
                await createBinding(payload);
                message = "Created binding";
            }
            closeModal();
            await load();
        } catch (e: any) {
            modalError = e.message || "Failed to save binding";
        } finally {
            saving = false;
        }
    }

    async function remove(binding: Binding) {
        if (!window.confirm("Delete this binding?")) return;
        error = "";
        message = "";
        try {
            await deleteBinding(binding.id);
            message = "Deleted binding";
            await load();
        } catch (e: any) {
            error = e.message || "Failed to delete binding";
        }
    }

    onMount(load);
</script>

<Container fluid class="py-3">
    <div class="d-flex flex-wrap align-items-end justify-content-between gap-2 mb-3">
        <div>
            <h4 class="mb-0">Bindings</h4>
            <p class="text-muted small mb-0">
                Tags linked to concrete downstream nodes.
            </p>
        </div>
        <div class="d-flex flex-wrap align-items-center gap-2">
            <select
                class="form-select form-select-sm w-auto"
                aria-label="Filter by client"
                bind:value={filterClientId}
                onchange={() => load()}
            >
                <option value={null}>All clients</option>
                {#each clients as client (client.id)}
                    <option value={client.id}>{client.name}</option>
                {/each}
            </select>
            <select
                class="form-select form-select-sm w-auto"
                aria-label="Filter by tag"
                bind:value={filterTagId}
                onchange={() => load()}
            >
                <option value={null}>All tags</option>
                {#each tags as tag (tag.id)}
                    <option value={tag.id}>{tag.name}</option>
                {/each}
            </select>
            {#if auth.canEdit}
                <Button color="primary" onclick={openCreate}>
                    Add Binding
                </Button>
            {/if}
        </div>
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}
    {#if message}
        <div class="alert alert-success">{message}</div>
    {/if}

    {#if loading}
        <div class="text-center py-5"><Spinner /></div>
    {:else if bindings.length === 0}
        <Card>
            <CardBody class="text-muted">No bindings found.</CardBody>
        </Card>
    {:else}
        <Card>
            <Table responsive hover class="align-middle mb-0">
                <thead>
                    <tr>
                        <th>Tag</th>
                        <th>Client</th>
                        <th>Node UUID</th>
                        <th>Node tags</th>
                        <th>Description</th>
                        <th>Link</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {#each bindings as binding (binding.id)}
                        <tr>
                            <td class="fw-semibold">
                                {tagName(binding.tag_id)}
                            </td>
                            <td>
                                {clientById[binding.client_id]?.name ??
                                    `#${binding.client_id}`}
                            </td>
                            <td>
                                <code title={binding.client_node_id}>
                                    {binding.client_node_id.slice(0, 8)}...
                                </code>
                            </td>
                            <td>
                                {#each binding.node_tag_ids as tagId (tagId)}
                                    <Badge
                                        color="light"
                                        class="border text-dark me-1"
                                    >
                                        {tagName(tagId)}
                                    </Badge>
                                {/each}
                                {#if binding.node_tag_ids.length === 0}
                                    <span class="text-muted small">None</span>
                                {/if}
                            </td>
                            <td>{binding.description || "—"}</td>
                            <td>
                                {#if binding.link}
                                    <a
                                        href={binding.link}
                                        target="_blank"
                                        rel="noreferrer"
                                    >
                                        Open
                                    </a>
                                {:else}
                                    <span class="text-muted">—</span>
                                {/if}
                            </td>
                            <td class="text-end text-nowrap">
                                {#if auth.canEdit}
                                    <Button
                                        size="sm"
                                        color="secondary"
                                        onclick={() => openEdit(binding)}
                                    >
                                        Edit
                                    </Button>
                                {/if}
                                {#if auth.canAdmin}
                                    <Button
                                        size="sm"
                                        color="danger"
                                        class="ms-1"
                                        onclick={() => remove(binding)}
                                    >
                                        Delete
                                    </Button>
                                {/if}
                            </td>
                        </tr>
                    {/each}
                </tbody>
            </Table>
        </Card>
    {/if}
</Container>

<Modal isOpen={modalOpen} toggle={closeModal} size="lg">
    <ModalHeader>
        {editing ? "Edit Binding" : "Add Binding"}
    </ModalHeader>
    <ModalBody>
        {#if modalError}
            <div class="alert alert-danger">{modalError}</div>
        {/if}
        <FormGroup>
            <Label for="binding-client">Client</Label>
            <Input
                id="binding-client"
                type="select"
                bind:value={formClientId}
                disabled={saving}
                onchange={() => {
                    if (
                        formTagId != null &&
                        !formTags.some((tag) => tag.id === formTagId)
                    ) {
                        formTagId = null;
                    }
                    formNodeTagIds = formNodeTagIds.filter((id) =>
                        formTags.some((tag) => tag.id === id),
                    );
                }}
            >
                {#each clients as client (client.id)}
                    <option value={client.id}>{client.name}</option>
                {/each}
            </Input>
        </FormGroup>
        <FormGroup>
            <Label for="binding-tag">Tag</Label>
            <Input
                id="binding-tag"
                type="select"
                bind:value={formTagId}
                disabled={saving}
            >
                <option value={null}>Select tag</option>
                {#each tagOptions as tag (tag.id)}
                    <option value={tag.id}>
                        {categories.find((c) => c.id === tag.category_id)?.name ??
                            "?"} / {tag.name}
                    </option>
                {/each}
            </Input>
        </FormGroup>
        <FormGroup>
            <Label for="binding-node">Node UUID</Label>
            <Input
                id="binding-node"
                placeholder="00000000-0000-0000-0000-000000000000"
                bind:value={formNodeId}
                disabled={saving}
            />
        </FormGroup>
        <FormGroup>
            <Label>Tags attached to the bound node</Label>
            <TagChecklist
                tags={formTags}
                categories={formCategories}
                selected={formNodeTagIds}
                onchange={(ids) => (formNodeTagIds = ids)}
            />
        </FormGroup>
        <FormGroup>
            <Label for="binding-description">Description</Label>
            <Input
                id="binding-description"
                bind:value={formDescription}
                disabled={saving}
            />
        </FormGroup>
        <FormGroup>
            <Label for="binding-link">Link</Label>
            <Input
                id="binding-link"
                placeholder="https://..."
                bind:value={formLink}
                disabled={saving}
            />
        </FormGroup>
    </ModalBody>
    <ModalFooter>
        <Button color="primary" onclick={save} disabled={saving}>
            {saving ? "Saving..." : "Save"}
        </Button>
        <Button color="secondary" onclick={closeModal} disabled={saving}>
            Cancel
        </Button>
    </ModalFooter>
</Modal>
