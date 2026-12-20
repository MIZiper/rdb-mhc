from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class DeepSearchRequest(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)
    tag_refs: list[str] = Field(default_factory=list)
    include_descendants: bool = True
    include_bound: bool = True
    include_related: bool = True


class SearchTag(BaseModel):
    id: int
    ref: str
    name: str


class BoundNodeRelation(BaseModel):
    client_id: int
    client_key: str
    client_name: str
    node_id: str
    node_url: Optional[str] = None
    matched_tag_refs: list[str] = Field(default_factory=list)
    related_tag_refs: list[str] = Field(default_factory=list)
    binding_ids: list[int] = Field(default_factory=list)


class DeepSearchResponse(BaseModel):
    """Tag/relation result only; item metadata is owned by downstream TC apps."""

    expanded_tag_ids: list[int]
    matched_tags: list[SearchTag]
    related_tags: list[SearchTag]
    bound_nodes: list[BoundNodeRelation]


class NodeMetaItem(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    updated_at: Optional[str] = None
    tag_ids: list[int] = Field(default_factory=list)
    tag_refs: list[str] = Field(default_factory=list)
    creator_name: Optional[str] = None
    creator_sub: Optional[str] = None
    status: Optional[str] = None
    visibility: Optional[str] = None


class NodeMetaList(BaseModel):
    items: list[NodeMetaItem]
    total: int
