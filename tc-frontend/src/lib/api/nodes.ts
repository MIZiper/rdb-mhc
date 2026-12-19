import { request } from "./client";

export interface NodeState {
    id: string;
    title: string;
    description: string | null;
    status: string;
    updated_at: string;
    tag_ids: number[];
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
