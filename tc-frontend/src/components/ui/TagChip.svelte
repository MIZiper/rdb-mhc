<script lang="ts">
    import { onMount } from "svelte";
    import {
        ensureMetaHubConfig,
        metaHubTagUrl,
    } from "../../lib/metahub.svelte";

    let {
        tag,
        link = true,
        class: className = "",
    }: {
        tag: { id: number | null; name: string; ref?: string | null };
        link?: boolean;
        class?: string;
    } = $props();

    const tagHref = $derived(
        tag.id == null ? "#" : `/tags/${tag.id}/${encodeURIComponent(tag.name)}`,
    );
    const metaHref = $derived(link ? metaHubTagUrl(tag.ref) : null);

    onMount(() => {
        if (link) ensureMetaHubConfig();
    });
</script>

<span class="tag-chip-wrap">
    <span class="badge rounded-pill tag-chip {className}">
        {#if link}
            <a class="tag-name" href={tagHref}>{tag.name}</a>
        {:else}
            <span class="tag-name">{tag.name}</span>
        {/if}
    </span>
    {#if metaHref}
        <a
            class="meta-link"
            href={metaHref}
            target="_blank"
            rel="noreferrer"
            title="Open in MetaHub"
            aria-label="Open {tag.name} in MetaHub"
        >
            ↗
        </a>
    {/if}
</span>

<style>
    .tag-chip-wrap {
        display: inline-flex;
        align-items: center;
        gap: 0.15rem;
    }
    .tag-chip {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        border: 1px solid var(--bs-border-color);
        background: var(--bs-tertiary-bg);
        color: var(--bs-body-color);
        font-weight: 500;
        text-decoration: none;
    }
    .tag-name {
        color: inherit;
        text-decoration: none;
    }
    .tag-name:hover {
        color: var(--bs-link-hover-color);
    }
    .meta-link {
        color: var(--bs-secondary-color);
        font-size: 0.75rem;
        line-height: 1;
        text-decoration: none;
    }
    .meta-link:hover {
        color: var(--bs-link-hover-color);
    }
</style>
