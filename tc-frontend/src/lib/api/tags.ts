import type { TagCategory, TagMeta } from "../../types";
import { postJson, request } from "./client";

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
        ref: cache[id]?.ref,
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
    exposedOnly = false,
): Promise<TagMeta[]> {
    try {
        const query = new URLSearchParams({
            category_id: String(categoryId),
        });
        if (exposedOnly) query.set("exposed_only", "true");
        const res = await fetch(`/api/tags/with-parent?${query.toString()}`);
        if (!res.ok) return [];
        return await res.json();
    } catch {
        return [];
    }
}

export function createTagCategory(name: string): Promise<TagCategory> {
    return postJson<TagCategory>("/api/tags/categories", { name });
}

export function updateTagCategory(
    id: number,
    name: string,
): Promise<TagCategory> {
    return request<TagCategory>(`/api/tags/categories/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
    });
}

export function deleteTagCategory(id: number): Promise<{ status: string }> {
    return request<{ status: string }>(`/api/tags/categories/${id}`, {
        method: "DELETE",
    });
}

export interface TagWrite {
    name: string;
    category_id?: number | null;
    parent_id?: number | null;
    exposed?: boolean;
}

export function createTag(body: TagWrite): Promise<TagMeta> {
    return postJson<TagMeta>("/api/tags", body);
}

export function updateTag(
    id: number,
    body: Partial<TagWrite>,
): Promise<TagMeta> {
    return request<TagMeta>(`/api/tags/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
}

export function deleteTag(id: number): Promise<{ status: string }> {
    return request<{ status: string }>(`/api/tags/${id}`, {
        method: "DELETE",
    });
}
