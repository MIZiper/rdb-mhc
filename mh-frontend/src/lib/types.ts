export interface Client {
    id: number;
    key: string;
    name: string;
    host: string | null;
    ui_url: string | null;
    category_count: number;
    tag_count: number;
    binding_count: number;
    created_at: string;
    updated_at: string;
}

export interface Category {
    id: number;
    ref: string;
    client_id: number;
    name: string;
    tag_count: number;
    created_at: string;
    updated_at: string;
}

export interface Tag {
    id: number;
    ref: string;
    name: string;
    category_id: number;
    parent_id: number | null;
    exposed: boolean;
    binding_count: number;
    created_at: string;
    updated_at: string;
}

export interface Binding {
    id: number;
    tag_id: number;
    tag_ref: string;
    client_id: number;
    client_key: string;
    client_name: string;
    client_node_id: string;
    node_url: string | null;
    node_title: string | null;
    description: string | null;
    node_tag_ids: number[];
    node_tag_refs: string[];
    info_updated_at: string | null;
    created_at: string;
    updated_at: string;
}

export interface BindingList {
    items: Binding[];
    total: number;
}

export interface SearchTag {
    id: number;
    ref: string;
    name: string;
}

export interface BoundNodeRelation {
    client_id: number;
    client_key: string;
    client_name: string;
    node_id: string;
    node_url: string | null;
    matched_tag_refs: string[];
    related_tag_refs: string[];
    binding_ids: number[];
}

export interface DeepSearchResponse {
    expanded_tag_ids: number[];
    matched_tags: SearchTag[];
    related_tags: SearchTag[];
    bound_nodes: BoundNodeRelation[];
}

export interface AppConfig {
    kc_url: string;
    kc_realm: string;
    kc_client_id: string;
    auth_disabled: boolean;
    permissions: {
        can_edit: boolean;
        can_admin: boolean;
    };
    user_sub?: string;
    user_name?: string;
    user_roles?: string[];
}
