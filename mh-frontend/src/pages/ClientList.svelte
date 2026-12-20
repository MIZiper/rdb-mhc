<script lang="ts">
    import { onMount } from "svelte";
    import {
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
        createClient,
        deleteClient,
        getClients,
        updateClient,
    } from "../lib/api";
    import { auth } from "../lib/auth.svelte";
    import type { Client } from "../lib/types";

    let clients: Client[] = $state([]);
    let loading = $state(true);
    let error = $state("");
    let message = $state("");

    let modalOpen = $state(false);
    let editing: Client | null = $state(null);
    let keyDraft = $state("");
    let nameDraft = $state("");
    let hostDraft = $state("");
    let uiUrlDraft = $state("");
    let modalError = $state("");
    let saving = $state(false);

    async function load() {
        loading = true;
        error = "";
        try {
            clients = await getClients();
        } catch (e: any) {
            error = e.message || "Failed to load clients";
        } finally {
            loading = false;
        }
    }

    function openCreate() {
        editing = null;
        keyDraft = "";
        nameDraft = "";
        hostDraft = "";
        uiUrlDraft = "";
        modalError = "";
        modalOpen = true;
    }

    function openEdit(client: Client) {
        editing = client;
        keyDraft = client.key;
        nameDraft = client.name;
        hostDraft = client.host ?? "";
        uiUrlDraft = client.ui_url ?? "";
        modalError = "";
        modalOpen = true;
    }

    function closeModal() {
        modalOpen = false;
        modalError = "";
    }

    async function save() {
        if (!keyDraft.trim() || !nameDraft.trim()) {
            modalError = "Key and name are required";
            return;
        }
        saving = true;
        modalError = "";
        try {
            const payload = {
                key: keyDraft.trim(),
                name: nameDraft.trim(),
                host: hostDraft.trim() || null,
                ui_url: uiUrlDraft.trim() || null,
            };
            if (editing) {
                await updateClient(editing.id, payload);
                message = `Updated client "${payload.name}"`;
            } else {
                await createClient(payload);
                message = `Created client "${payload.name}"`;
            }
            closeModal();
            await load();
        } catch (e: any) {
            modalError = e.message || "Failed to save client";
        } finally {
            saving = false;
        }
    }

    async function remove(client: Client) {
        if (
            !window.confirm(
                `Delete client "${client.name}"? It must not have categories or bindings.`,
            )
        )
            return;
        error = "";
        message = "";
        try {
            await deleteClient(client.id);
            message = `Deleted client "${client.name}"`;
            await load();
        } catch (e: any) {
            error = e.message || "Failed to delete client";
        }
    }

    onMount(load);
</script>

<Container fluid class="py-3">
    <div class="d-flex align-items-center justify-content-between mb-3">
        <div>
            <h4 class="mb-0">Clients</h4>
            <p class="text-muted small mb-0">
                Downstream applications using this tag catalog.
            </p>
        </div>
        {#if auth.canAdmin}
            <Button color="primary" onclick={openCreate}>Add Client</Button>
        {/if}
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}
    {#if message}
        <div class="alert alert-success">{message}</div>
    {/if}

    {#if loading}
        <div class="text-center py-5"><Spinner /></div>
    {:else if clients.length === 0}
        <Card>
            <CardBody class="text-muted">
                No clients registered yet.
            </CardBody>
        </Card>
    {:else}
        <Card>
            <Table responsive hover class="align-middle mb-0">
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Key</th>
                        <th>Downstream API host</th>
                        <th>TC UI URL</th>
                        <th class="text-end">Categories</th>
                        <th class="text-end">Tags</th>
                        <th class="text-end">Bindings</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {#each clients as client (client.id)}
                        <tr>
                            <td class="fw-semibold">{client.name}</td>
                            <td><code>{client.key}</code></td>
                            <td>
                                {#if client.host}
                                    <code>{client.host}</code>
                                {:else}
                                    <span class="text-muted">Not set</span>
                                {/if}
                            </td>
                            <td>
                                {#if client.ui_url}
                                    <code>{client.ui_url}</code>
                                {:else}
                                    <span class="text-muted">Uses host</span>
                                {/if}
                            </td>
                            <td class="text-end">{client.category_count}</td>
                            <td class="text-end">{client.tag_count}</td>
                            <td class="text-end">{client.binding_count}</td>
                            <td class="text-end text-nowrap">
                                <Button
                                    size="sm"
                                    color="info"
                                    href={`/clients/${client.id}`}
                                >
                                    Tags
                                </Button>
                                {#if auth.canAdmin}
                                    <Button
                                        size="sm"
                                        color="secondary"
                                        class="ms-1"
                                        onclick={() => openEdit(client)}
                                    >
                                        Edit
                                    </Button>
                                    <Button
                                        size="sm"
                                        color="danger"
                                        class="ms-1"
                                        onclick={() => remove(client)}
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
    <ModalHeader>{editing ? "Edit Client" : "Add Client"}</ModalHeader>
    <ModalBody>
        {#if modalError}
            <div class="alert alert-danger">{modalError}</div>
        {/if}
        <FormGroup>
            <Label for="client-key">Key</Label>
            <Input
                id="client-key"
                placeholder="pv"
                bind:value={keyDraft}
                disabled={saving}
            />
            <div class="form-text">
                Stable identifier, lowercase letters, digits, - and _.
            </div>
        </FormGroup>
        <FormGroup>
            <Label for="client-name">Name</Label>
            <Input id="client-name" bind:value={nameDraft} disabled={saving} />
        </FormGroup>
        <FormGroup>
            <Label for="client-host">Downstream TC API host</Label>
            <Input
                id="client-host"
                placeholder="http://localhost:8030"
                bind:value={hostDraft}
                disabled={saving}
            />
        </FormGroup>
        <FormGroup>
            <Label for="client-ui-url">TC node page base URL</Label>
            <Input
                id="client-ui-url"
                placeholder="http://localhost:5130"
                bind:value={uiUrlDraft}
                disabled={saving}
            />
            <div class="form-text">
                Used for direct links to {`{base}/items/{node_id}`}. Falls back
                to the API host when empty.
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
