<script lang="ts">
    import { onMount } from "svelte";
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
        Row,
        Spinner,
        Table,
    } from "@sveltestrap/sveltestrap";
    import { deepSearch, getCategories, getTags } from "../lib/api";
    import TagChecklist from "../lib/TagChecklist.svelte";
    import type {
        Category,
        DeepSearchResponse,
        Tag,
    } from "../lib/types";

    let categories: Category[] = $state([]);
    let tags: Tag[] = $state([]);
    let selectedTagIds: number[] = $state([]);
    let includeDescendants = $state(true);
    let includeBound = $state(true);
    let includeRelated = $state(true);
    let loadingSetup = $state(true);
    let searching = $state(false);
    let error = $state("");
    let result: DeepSearchResponse | null = $state(null);

    const tagByRef = $derived(
        Object.fromEntries(tags.map((tag) => [tag.ref, tag])) as Record<
            string,
            Tag
        >,
    );

    async function loadSetup() {
        loadingSetup = true;
        error = "";
        try {
            const [categoryRows, tagRows] = await Promise.all([
                getCategories(),
                getTags(),
            ]);
            categories = categoryRows;
            tags = tagRows;
        } catch (e: any) {
            error = e.message || "Failed to load catalog";
        } finally {
            loadingSetup = false;
        }
    }

    async function runSearch() {
        if (selectedTagIds.length === 0) {
            error = "Select at least one tag";
            return;
        }
        searching = true;
        error = "";
        try {
            result = await deepSearch({
                tag_ids: selectedTagIds,
                include_descendants: includeDescendants,
                include_bound: includeBound,
                include_related: includeRelated,
            });
        } catch (e: any) {
            error = e.message || "Relation search failed";
        } finally {
            searching = false;
        }
    }

    function tagNamesForRefs(refs: string[]): string[] {
        return refs.map((ref) => tagByRef[ref]?.name ?? ref);
    }

    onMount(loadSetup);
</script>

<Container fluid class="py-3">
    <div class="mb-3">
        <h4 class="mb-0">Relation Search</h4>
        <p class="text-muted small mb-0">
            MetaHub computes matched tags, related tags and bound node
            references. TC applications use this relation result to load and
            display their own items.
        </p>
    </div>

    {#if error}
        <div class="alert alert-danger">{error}</div>
    {/if}

    {#if loadingSetup}
        <div class="text-center py-5"><Spinner /></div>
    {:else}
        <Row class="g-3">
            <Col lg="4">
                <Card>
                    <CardHeader>Query</CardHeader>
                    <CardBody>
                        <FormGroup>
                            <Label>Tags</Label>
                            <TagChecklist
                                {tags}
                                {categories}
                                selected={selectedTagIds}
                                onchange={(ids) => (selectedTagIds = ids)}
                                emptyText="No tags in the catalog."
                            />
                        </FormGroup>
                        <FormGroup check>
                            <Input
                                id="search-descendants"
                                type="checkbox"
                                bind:checked={includeDescendants}
                            />
                            <Label for="search-descendants" check>
                                Include descendant tags
                            </Label>
                        </FormGroup>
                        <FormGroup check>
                            <Input
                                id="search-bound"
                                type="checkbox"
                                bind:checked={includeBound}
                            />
                            <Label for="search-bound" check>
                                Include bound node references
                            </Label>
                        </FormGroup>
                        <FormGroup check>
                            <Input
                                id="search-related"
                                type="checkbox"
                                bind:checked={includeRelated}
                            />
                            <Label for="search-related" check>
                                Collect related tags from bound nodes (one hop)
                            </Label>
                        </FormGroup>
                        <Button
                            color="primary"
                            class="mt-2"
                            disabled={searching || selectedTagIds.length === 0}
                            onclick={runSearch}
                        >
                            {searching ? "Searching..." : "Find relations"}
                        </Button>
                    </CardBody>
                </Card>
            </Col>

            <Col lg="8">
                {#if result}
                    <Card class="mb-3">
                        <CardHeader>
                            Matched tags ({result.matched_tags.length})
                        </CardHeader>
                        <CardBody>
                            {#if result.matched_tags.length === 0}
                                <span class="text-muted">None</span>
                            {:else}
                                {#each result.matched_tags as tag (tag.id)}
                                    <Badge
                                        color="secondary"
                                        class="me-1 mb-1"
                                    >
                                        {tag.name}
                                    </Badge>
                                {/each}
                            {/if}
                        </CardBody>
                    </Card>

                    <Card class="mb-3">
                        <CardHeader>
                            Related tags ({result.related_tags.length})
                        </CardHeader>
                        <CardBody>
                            {#if result.related_tags.length === 0}
                                <span class="text-muted">None</span>
                            {:else}
                                {#each result.related_tags as tag (tag.id)}
                                    <Badge
                                        color="info"
                                        class="me-1 mb-1"
                                    >
                                        {tag.name}
                                    </Badge>
                                {/each}
                            {/if}
                        </CardBody>
                    </Card>

                    <Card>
                        <CardHeader>
                            Bound nodes ({result.bound_nodes.length})
                        </CardHeader>
                        <CardBody class="p-0">
                            {#if result.bound_nodes.length === 0}
                                <p class="text-muted p-3 mb-0">
                                    No bound node relations found.
                                </p>
                            {:else}
                                <Table responsive hover class="align-middle mb-0">
                                    <thead>
                                        <tr>
                                            <th>Client</th>
                                            <th>Node UUID</th>
                                            <th>Matched tags</th>
                                            <th>Related tags</th>
                                            <th>Bindings</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {#each result.bound_nodes as node (`${node.client_id}:${node.node_id}`)}
                                            <tr>
                                                <td>{node.client_name}</td>
                                                <td>
                                                    <code>{node.node_id}</code>
                                                    {#if node.node_url}
                                                        <div>
                                                            <a
                                                                href={node.node_url}
                                                                target="_blank"
                                                                rel="noreferrer"
                                                                class="small"
                                                            >
                                                                Open node ↗
                                                            </a>
                                                        </div>
                                                    {/if}
                                                </td>
                                                <td>
                                                    {#each tagNamesForRefs(
                                                        node.matched_tag_refs,
                                                    ) as name}
                                                        <Badge
                                                            color="secondary"
                                                            class="me-1"
                                                        >
                                                            {name}
                                                        </Badge>
                                                    {/each}
                                                </td>
                                                <td>
                                                    {#each tagNamesForRefs(
                                                        node.related_tag_refs,
                                                    ) as name}
                                                        <Badge
                                                            color="info"
                                                            class="me-1"
                                                        >
                                                            {name}
                                                        </Badge>
                                                    {/each}
                                                </td>
                                                <td>
                                                    {#each node.binding_ids as id (id)}
                                                        <Badge
                                                            color="light"
                                                            class="border text-dark me-1"
                                                        >
                                                            #{id}
                                                        </Badge>
                                                    {/each}
                                                </td>
                                            </tr>
                                        {/each}
                                    </tbody>
                                </Table>
                            {/if}
                        </CardBody>
                    </Card>
                {:else}
                    <Card>
                        <CardBody class="text-muted">
                            Select tags on the left to compute tag and binding
                            relations.
                        </CardBody>
                    </Card>
                {/if}
            </Col>
        </Row>
    {/if}
</Container>
