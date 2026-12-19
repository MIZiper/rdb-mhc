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

/** A base item as shown in core lists. */
export interface ItemMeta {
    id: string | null;
    title: string;
    description: string;
    created_at?: Date | null;
    update_time: Date;
    tags: TagMeta[];
    creator_name: string | null;
    creator_sub: string | null;
    status: string;
    visibility: string;
}

/** A core item detail (extensions may add payload fields in their own app). */
export interface ItemDetail extends ItemMeta {}
