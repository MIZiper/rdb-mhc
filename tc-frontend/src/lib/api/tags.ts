import type { TagCategory, TagMeta } from "../../types";

type TagsCache = Record<number, TagMeta>;

/** Resolve tag ids to tag metadata via TC's local catalog mirror. */
export async function fetchTagsInfo(allTagIds: number[]): Promise<TagsCache> {
    if (allTagIds.length === 0) return {};
    try {
        const res = await fetch(`/api/tags/resolve`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(allTagIds),
        });
        if (!res.ok) return {};
        const data: TagMeta[] = await res.json();
        return Object.fromEntries(
            data.map((item) => [item.id, item]),
        ) as TagsCache;
    } catch {
        return {};
    }
}

export function constructTagsById(
    tagIds: number[],
    cache: TagsCache,
): TagMeta[] {
    return tagIds.map((id) => ({
        id,
        name: cache[id]?.name ?? `@${id}`,
        parent_id: cache[id]?.parent_id ?? null,
    }));
}

export async function fetchTagCategories(): Promise<TagCategory[]> {
    try {
        const res = await fetch(`/api/tags/categories`);
        if (!res.ok) return [];
        return await res.json();
    } catch {
        return [];
    }
}

export async function fetchCategoryTags(
    categoryId: number,
): Promise<TagMeta[]> {
    try {
        const res = await fetch(
            `/api/tags/with-parent?category_id=${encodeURIComponent(categoryId)}`,
        );
        if (!res.ok) return [];
        return await res.json();
    } catch {
        return [];
    }
}
