import { authFetch } from "./auth.svelte";
import type {
    Binding,
    BindingList,
    Category,
    Client,
    DeepSearchResponse,
    Tag,
} from "./types";

async function parseError(res: Response): Promise<string> {
    try {
        const data = await res.json();
        if (typeof data?.detail === "string") return data.detail;
        if (Array.isArray(data?.detail)) {
            return data.detail
                .map((item: any) => item.msg || JSON.stringify(item))
                .join("; ");
        }
        return res.statusText || `Request failed (${res.status})`;
    } catch {
        return res.statusText || `Request failed (${res.status})`;
    }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
    const headers = new Headers(init?.headers);
    if (init?.body && !headers.has("Content-Type")) {
        headers.set("Content-Type", "application/json");
    }
    const res = await authFetch(path, { ...init, headers });
    if (!res.ok) {
        throw new Error(await parseError(res));
    }
    return (await res.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
    return { method, body: JSON.stringify(body) };
}

// Clients -----------------------------------------------------------------
export function getClients(): Promise<Client[]> {
    return api("/api/clients");
}

export function getClient(id: number): Promise<Client> {
    return api(`/api/clients/${id}`);
}

export function createClient(body: {
    key: string;
    name: string;
    host: string | null;
    ui_url: string | null;
}): Promise<Client> {
    return api("/api/clients", json("POST", body));
}

export function updateClient(
    id: number,
    body: {
        key?: string;
        name?: string;
        host?: string | null;
        ui_url?: string | null;
    },
): Promise<Client> {
    return api(`/api/clients/${id}`, json("PATCH", body));
}

export function deleteClient(id: number): Promise<{ status: string }> {
    return api(`/api/clients/${id}`, { method: "DELETE" });
}

// Categories --------------------------------------------------------------
export function getCategories(clientId?: number): Promise<Category[]> {
    const query = clientId != null ? `?client_id=${clientId}` : "";
    return api(`/api/categories${query}`);
}

export function createCategory(
    clientId: number,
    name: string,
): Promise<Category> {
    return api(`/api/clients/${clientId}/categories`, json("POST", { name }));
}

export function updateCategory(
    id: number,
    name: string,
): Promise<Category> {
    return api(`/api/categories/${id}`, json("PATCH", { name }));
}

export function deleteCategory(id: number): Promise<{ status: string }> {
    return api(`/api/categories/${id}`, { method: "DELETE" });
}

// Tags --------------------------------------------------------------------
export function getTags(params?: {
    category_id?: number;
    client_id?: number;
}): Promise<Tag[]> {
    const query = new URLSearchParams();
    if (params?.category_id != null)
        query.set("category_id", String(params.category_id));
    if (params?.client_id != null)
        query.set("client_id", String(params.client_id));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return api(`/api/tags${suffix}`);
}

export function createTag(
    categoryId: number,
    body: { name: string; exposed: boolean; parent_id: number | null },
): Promise<Tag> {
    return api(`/api/tags/categories/${categoryId}/tags`, json("POST", body));
}

export function updateTag(
    id: number,
    body: { name?: string; exposed?: boolean; parent_id?: number | null },
): Promise<Tag> {
    return api(`/api/tags/${id}`, json("PATCH", body));
}

export function deleteTag(id: number): Promise<{ status: string }> {
    return api(`/api/tags/${id}`, { method: "DELETE" });
}

// Bindings ----------------------------------------------------------------
export function getBindings(params?: {
    client_id?: number;
    tag_id?: number;
    tag_ref?: string;
}): Promise<BindingList> {
    const query = new URLSearchParams();
    if (params?.client_id != null)
        query.set("client_id", String(params.client_id));
    if (params?.tag_id != null) query.set("tag_id", String(params.tag_id));
    if (params?.tag_ref) query.set("tag_ref", params.tag_ref);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return api(`/api/bindings${suffix}`);
}

export function createBinding(body: {
    tag_id: number;
    client_id: number;
    client_node_id: string;
}): Promise<Binding> {
    return api("/api/bindings", json("POST", body));
}

export function updateBinding(
    id: number,
    body: {
        tag_id?: number;
        client_id?: number;
        client_node_id?: string;
    },
): Promise<Binding> {
    return api(`/api/bindings/${id}`, json("PATCH", body));
}

export function refreshBinding(id: number): Promise<Binding> {
    return api(`/api/bindings/${id}/refresh`, { method: "POST" });
}

export function deleteBinding(id: number): Promise<{ status: string }> {
    return api(`/api/bindings/${id}`, { method: "DELETE" });
}

// Deep search -------------------------------------------------------------
export function deepSearch(body: {
    tag_ids?: number[];
    tag_refs?: string[];
    include_descendants: boolean;
    include_bound: boolean;
    include_related: boolean;
}): Promise<DeepSearchResponse> {
    return api("/api/search/deep", json("POST", body));
}
