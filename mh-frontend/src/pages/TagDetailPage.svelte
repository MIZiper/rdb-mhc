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
        Row,
        Spinner,
        Table,
    } from "@sveltestrap/sveltestrap";
    import {
        getBindings,
        getCategories,
        getClients,
        getTags,
        refreshBinding,
    } from "../lib/api";
    import { auth } from "../lib/auth.svelte";
    import type { Binding, Category, Client, Tag } from "../lib/types";

    const router = getContext<any>("router");
    router.route.getParams("/tags/:ref");
    let rawRef = String(router.route.params.ref || "");
    try {
        rawRef = decodeURIComponent(rawRef);
    } catch {
        // keep raw param
    }
    const tagRef = rawRef;

    let tags: Tag[] = $state([]);
    let categories: Category[] = $state([]);
    let clients: Client[] = $state([]);
    let bindings: Binding[] = $state([]);
    let loading = $state(true);
    let error = $state("");
    let message = $state("");
    let refreshingId: number | null = $state(null);

    const tag = $derived(tags.find((entry) => entry.ref === tagRef) ?? null);
    const category = $derived(
        tag ? categories.find((entry) => entry.id === tag.category_id) ?? null : null,
    );
    const client = $derived(
        category
            ? clients.find((entry) => entry.id === category.client_id) ?? null
            : null,
    );
    const parent = $derived(
        tag?.parent_id != null
            ? tags.find((entry) => entry.id === tag.parent_id) ?? null
            : null,
    );
    const tagById = $derived(
        Object.fromEntries(tags.map((entry) => [entry.id, entry])) as Record<
            number,
            Tag
        >,
    );

    function formatTime(value: string | null): string {
        if (!value) return "Never";
        return new Date(value).toLocaleString();
    }

    async function load() {
        loading = true;
        error = "";
        try {
            const [tagRows, categoryRows, clientRows, bindingData] =
                await Promise.all([
                    getTags(),
                    getCategories(),
                    getClients(),
                    getBindings({ tag_ref: tagRef }),
                ]);
            tags = tagRows;
            categories = categoryRows;
            clients = clientRows;
            bindings = bindingData.items;
        } catch (e: any) {
            error = e.message || "Failed to load tag";
        } finally {
            loading = false;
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

    onMount(load);
</script>

<Container fluid class="py-3">
    <div class="mb-3">
        <a href="/clients" class="small">&larr; Back to clients</a>
        {#if tag}
            <div class="d-flex flex-wrap align-items-baseline gap-2 mt-1">
                <h4 class="mb-0">{tag.name}</h4>
                <Badge class={tag.exposed ? "text-bg-success" : "text-bg-secondary"}>
                    {tag.exposed ? "exposed" : "hidden"}
                </Badge>
            </div>
        {/if}
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}
    {#if message}
        <div class="alert alert-success">{message}</div>
    {/if}

    {#if loading && !tag}
        <div class="text-center py-5"><Spinner /></div>
    {:else if !tag}
        <Card>
            <CardBody class="text-muted">Tag not found.</CardBody>
        </Card>
    {:else}
        <Row class="g-3">
            <Col lg="4">
                <Card>
                    <CardHeader>Tag</CardHeader>
                    <CardBody>
                        <dl class="row mb-0 small">
                            <dt class="col-4 text-muted">Name</dt>
                            <dd class="col-8">{tag.name}</dd>
                            <dt class="col-4 text-muted">ID</dt>
                            <dd class="col-8">{tag.id}</dd>
                            <dt class="col-4 text-muted">Ref</dt>
                            <dd class="col-8"><code>{tag.ref}</code></dd>
                            <dt class="col-4 text-muted">Client</dt>
                            <dd class="col-8">
                                {#if client}
                                    <a href={`/clients/${client.id}`}>
                                        {client.name}
                                    </a>
                                    <code class="ms-1">{client.key}</code>
                                {:else}
                                    —
                                {/if}
                            </dd>
                            <dt class="col-4 text-muted">Category</dt>
                            <dd class="col-8">{category?.name ?? "—"}</dd>
                            <dt class="col-4 text-muted">Parent</dt>
                            <dd class="col-8">
                                {#if parent}
                                    <a
                                        href={`/tags/${encodeURIComponent(parent.ref)}`}
                                    >
                                        {parent.name}
                                    </a>
                                {:else}
                                    —
                                {/if}
                            </dd>
                            <dt class="col-4 text-muted">Bindings</dt>
                            <dd class="col-8">{bindings.length}</dd>
                        </dl>
                        {#if category && client}
                            <div class="mt-3">
                                <Button
                                    size="sm"
                                    color="secondary"
                                    href={`/clients/${client.id}`}
                                >
                                    Manage in {client.name}
                                </Button>
                            </div>
                        {/if}
                    </CardBody>
                </Card>
            </Col>

            <Col lg="8">
                <Card>
                    <CardHeader>
                        Bound nodes ({bindings.length})
                    </CardHeader>
                    <CardBody class="p-0">
                        {#if bindings.length === 0}
                            <p class="text-muted p-3 mb-0">
                                This tag is not bound to any downstream node.
                            </p>
                        {:else}
                            <Table responsive hover class="align-middle mb-0">
                                <thead>
                                    <tr>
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
                                                        {tagById[tagId]?.name ??
                                                            `#${tagId}`}
                                                    </Badge>
                                                {/each}
                                                {#if binding.node_tag_ids.length === 0}
                                                    <span class="text-muted small">
                                                        None
                                                    </span>
                                                {/if}
                                            </td>
                                            <td class="small text-muted">
                                                {formatTime(binding.info_updated_at)}
                                            </td>
                                            <td class="text-end">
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
