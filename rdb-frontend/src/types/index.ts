import type { ItemMeta as CoreItemMeta, TagMeta, TagCategory } from "@mizip/tc";

export type { TagMeta, TagCategory };

export interface ItemMeta extends CoreItemMeta {
    data_type: string | null;
    source_system?: string | null;
    source_id?: string | null;
    source_part?: string | null;
    source_url?: string | null;
    frozen?: boolean;
    source_item?: boolean;
    fields?: Record<string, unknown>;
}

export interface ItemDetail extends ItemMeta {
    content: any;
}

export interface NodeContribution {
    node_id: string;
    node_title: string;
    data_type: string | null;
    status: string | null;
    source_system: string;
    source_id: string;
    source_part: string;
    source_url: string | null;
    contributed_type: string | null;
    mode: string;
    push_count: number;
    pushed_at: string;
    pushed_by: string | null;
}

export type FieldKind = "text" | "number" | "keyword" | "date";

export interface FieldSpec {
    path: string;
    key: string;
    kind: FieldKind;
    unit: string | null;
    label: string | null;
    comparable: boolean;
}

export interface TypeDescriptor {
    type: string;
    display_name: string;
    version: number;
    schema: any;
    preview: string[];
    ui: {
        component?: string;
        creatable?: boolean;
        source_system?: string;
        source_item?: boolean;
    };
    fields: FieldSpec[];
}

export interface FieldKey {
    key: string;
    kind: FieldKind;
    unit: string | null;
    label: string | null;
    comparable: boolean;
}

export type FilterOp = "eq" | "ne" | "gt" | "gte" | "lt" | "lte" | "contains";
export type TagMode = "exact" | "ancestors";
export type AggFunc = "count" | "avg" | "min" | "max" | "sum";

export interface QueryFilter {
    key: string;
    op: FilterOp;
    value: any;
}

export interface NodeQuery {
    text?: string;
    types?: string[];
    tag_ids?: number[];
    tag_mode?: TagMode;
    filters?: QueryFilter[];
    status?: string;
    page?: number;
    page_size?: number;
}

export interface NodeQueryResult {
    items: any[];
    total: number;
}

export interface AggregateRequest {
    types?: string[];
    tag_ids?: number[];
    tag_mode?: TagMode;
    filters?: QueryFilter[];
    status?: string;
    group_by?: string[];
    group_by_tag?: boolean;
    metric?: string | null;
    func?: AggFunc;
}

export interface AggregateGroup {
    group: Record<string, any>;
    value: number | null;
    count: number;
    sample_size: number;
}

export interface AggregateResult {
    groups: AggregateGroup[];
    total_nodes: number;
}
