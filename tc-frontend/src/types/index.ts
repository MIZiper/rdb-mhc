/** A tag as exposed by TC's local tag catalog mirror. */
export interface TagMeta {
    id: number | null;
    name: string;
    parent_id?: number | null;
    category_id?: number | null;
    exposed?: boolean;
    ref?: string;
    state?: string;
}

export interface TagCategory {
    id: number;
    name: string;
    ref?: string;
}

/** A node/item as shown in lists. */
export interface ItemMeta {
    id: string | null;
    title: string;
    description: string;
    created_at?: Date | null;
    update_time: Date;
    tags: TagMeta[];
    data_type: string | null;
    creator_name: string | null;
    creator_sub: string | null;
    status: string;
    visibility: string;
    source_system?: string | null;
    source_id?: string | null;
    source_part?: string | null;
    source_url?: string | null;
    frozen?: boolean;
    source_item?: boolean;
    /** Optional projected preview fields supplied by an extension. */
    fields?: Record<string, unknown>;
}

/** A node with its full content, as shown in the detail view. */
export interface ItemDetail extends ItemMeta {
    content: any;
}
