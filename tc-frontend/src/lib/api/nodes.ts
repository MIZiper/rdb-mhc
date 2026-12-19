import { request } from "./client";

export interface NodeState {
    id: string;
    title: string;
    description: string | null;
    data_type?: string | null;
    status: string;
    updated_at: string;
    tag_ids: number[];
    source_system: string | null;
    source_id: string | null;
    source_part: string | null;
    source_url: string | null;
    source_linked_at: string | null;
    source_linked_by: string | null;
    frozen: boolean;
    source_item: boolean;
}

export function getNodeState(id: string): Promise<NodeState> {
    return request<NodeState>(`/api/nodes/${id}/state`);
}

export function updateNodeState(id: string, status: string): Promise<NodeState> {
    return request<NodeState>(`/api/nodes/${id}/state`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
    });
}
