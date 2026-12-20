<script lang="ts">
    import { onMount } from "svelte";
    import { Button, Card, CardBody, Col, Container, Row, Spinner } from "@sveltestrap/sveltestrap";
    import { getBindings, getClients } from "../lib/api";
    import type { Client } from "../lib/types";

    let clients: Client[] = $state([]);
    let bindingCount = $state(0);
    let loading = $state(true);
    let error = $state("");

    onMount(async () => {
        try {
            const [clientRows, bindings] = await Promise.all([
                getClients(),
                getBindings(),
            ]);
            clients = clientRows;
            bindingCount = bindings.total;
        } catch (e: any) {
            error = e.message || "Failed to load dashboard";
        } finally {
            loading = false;
        }
    });

    const categoryCount = $derived(
        clients.reduce((sum, client) => sum + client.category_count, 0),
    );
    const tagCount = $derived(
        clients.reduce((sum, client) => sum + client.tag_count, 0),
    );
</script>

<Container fluid class="py-3">
    <Row class="mb-3">
        <Col>
            <h4>MetaHub Dashboard</h4>
            <p class="text-muted mb-0">
                Shared tag catalog for TC applications.
            </p>
        </Col>
    </Row>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}

    {#if loading}
        <div class="text-center py-5"><Spinner /></div>
    {:else}
        <Row class="mb-4 g-3">
            <Col md="3">
                <Card class="text-center h-100">
                    <CardBody>
                        <div class="fs-2 fw-bold">{clients.length}</div>
                        <div class="text-muted">Clients</div>
                    </CardBody>
                </Card>
            </Col>
            <Col md="3">
                <Card class="text-center h-100">
                    <CardBody>
                        <div class="fs-2 fw-bold">{categoryCount}</div>
                        <div class="text-muted">Categories</div>
                    </CardBody>
                </Card>
            </Col>
            <Col md="3">
                <Card class="text-center h-100">
                    <CardBody>
                        <div class="fs-2 fw-bold">{tagCount}</div>
                        <div class="text-muted">Tags</div>
                    </CardBody>
                </Card>
            </Col>
            <Col md="3">
                <Card class="text-center h-100">
                    <CardBody>
                        <div class="fs-2 fw-bold">{bindingCount}</div>
                        <div class="text-muted">Bindings</div>
                    </CardBody>
                </Card>
            </Col>
        </Row>

        <div class="d-flex flex-wrap gap-2">
            <Button color="primary" href="/clients">Manage clients</Button>
            <Button color="secondary" href="/bindings">Manage bindings</Button>
            <Button color="info" href="/search">Deep search</Button>
        </div>
    {/if}
</Container>
