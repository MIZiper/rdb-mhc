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
        refreshBinding,
        updateBinding,
    } from "../lib/api";
    import { auth } from "../lib/auth.svelte";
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
    let refreshingId: number | null = $state(null);

    let modalOpen = $state(false);
    let editing: Binding | null = $state(null);
    let formClientId: number | null = $state(null);
    let formTagId: number | null = $state(null);
    let formNodeId = $state("");
    let modalError = $state("");
    let saving = $state(false);

    const tagById = $derived(
        Object.fromEntries(tags.map((tag) => [tag.id, tag])) as Record<
            number,
            Tag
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
    const tagOptions = $derived(
        formClientId == null
            ? tags
            : tags.filter((tag) => clientCategoryIds?.has(tag.category_id)),
    );

    function tagName(id: number): string {
        return tagById[id]?.name ?? `#${id}`;
    }

    function formatTime(value: string | null): string {
        if (!value) return "Never";
        return new Date(value).toLocaleString();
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
        modalError = "";
        modalOpen = true;
    }

    function openEdit(binding: Binding) {
        editing = binding;
        formClientId = binding.client_id;
        formTagId = binding.tag_id;
        formNodeId = binding.client_node_id;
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
            };
            let saved: Binding;
            if (editing) {
                saved = await updateBinding(editing.id, payload);
                message = "Updated binding";
            } else {
                saved = await createBinding(payload);
                message = "Created binding";
            }
            if (!saved.info_updated_at) {
                message +=
                    " (node info could not be fetched from the client; use Refresh later)";
            }
            closeModal();
            await load();
        } catch (e: any) {
            modalError = e.message || "Failed to save binding";
        } finally {
            saving = false;
        }
    }

    async function refresh(binding: Binding) {
        refreshingId = binding.id;
        error = "";
        message = "";
        try {
            const updated = await refreshBinding(binding.id);
            bindings = bindings.map((entry) =>
                entry.id === updated.id ? updated : entry,
            );
            message = `Refreshed node info for binding #${binding.id}`;
        } catch (e: any) {
            error = e.message || "Failed to refresh node info";
        } finally {
            refreshingId = null;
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
                Tags linked to downstream nodes. Description and tags are cached
                from the client instance and can be refreshed manually.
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
                        <th>Node</th>
                        <th>Description (cached)</th>
                        <th>Node tags (cached)</th>
                        <th>Info updated</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {#each bindings as binding (binding.id)}
                        <tr>
                            <td class="fw-semibold">
                                <a
                                    href={`/tags/${encodeURIComponent(binding.tag_ref)}`}
                                >
                                    {tagName(binding.tag_id)}
                                </a>
                            </td>
                            <td>{binding.client_name}</td>
                            <td>
                                <div>
                                    <code title={binding.client_node_id}>
                                        {binding.client_node_id.slice(0, 8)}...
                                    </code>
                                </div>
                                {#if binding.node_url}
                                    <a
                                        href={binding.node_url}
                                        target="_blank"
                                        rel="noreferrer"
                                        class="small"
                                    >
                                        Open node ↗
                                    </a>
                                {/if}
                            </td>
                            <td>
                                {#if binding.node_title}
                                    <div class="fw-semibold small">
                                        {binding.node_title}
                                    </div>
                                {/if}
                                {#if binding.description}
                                    <div class="small text-muted">
                                        {binding.description}
                                    </div>
                                {:else if !binding.info_updated_at}
                                    <span class="text-warning small">
                                        Not fetched yet
                                    </span>
                                {:else}
                                    <span class="text-muted">—</span>
                                {/if}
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
                            <td class="small text-muted">
                                {formatTime(binding.info_updated_at)}
                            </td>
                            <td class="text-end text-nowrap">
                                {#if auth.canEdit}
                                    <Button
                                        size="sm"
                                        color="info"
                                        disabled={refreshingId === binding.id}
                                        onclick={() => refresh(binding)}
                                    >
                                        {refreshingId === binding.id
                                            ? "Refreshing..."
                                            : "Refresh"}
                                    </Button>
                                    <Button
                                        size="sm"
                                        color="secondary"
                                        class="ms-1"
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

<Modal isOpen={modalOpen} toggle={closeModal}>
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
                        !tagOptions.some((tag) => tag.id === formTagId)
                    ) {
                        formTagId = null;
                    }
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
            <div class="form-text">
                Description and node tags are fetched from the client instance
                when the binding is created, and can be refreshed later.
            </div>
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
