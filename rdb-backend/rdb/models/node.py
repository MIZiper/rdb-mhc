"""RDB node metadata/state API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from tc.models.node import NodeMetaRead, NodeStateRead


class RdbNodeMetaRead(NodeMetaRead):
    data_type: Optional[str] = None
    source_system: Optional[str] = None
    source_id: Optional[str] = None
    source_part: Optional[str] = None
    source_url: Optional[str] = None
    source_linked_at: Optional[datetime] = None
    source_linked_by: Optional[str] = None
    frozen: bool = False
    source_item: bool = False


class RdbNodeStateRead(NodeStateRead):
    data_type: Optional[str] = None
    source_system: Optional[str] = None
    source_id: Optional[str] = None
    source_part: Optional[str] = None
    source_url: Optional[str] = None
    source_linked_at: Optional[datetime] = None
    source_linked_by: Optional[str] = None
    frozen: bool = False
    source_item: bool = False


class RdbNodeMetaList(BaseModel):
    items: list[RdbNodeMetaRead]
    total: int


class RdbNodeDeepSearchMetaRead(RdbNodeMetaRead):
    tag_refs: list[str] = Field(default_factory=list)
    via: str = "direct"
    matched_tag_ids: list[int] = Field(default_factory=list)


class RdbNodeDeepSearchList(BaseModel):
    items: list[RdbNodeDeepSearchMetaRead]
    total: int
    matched_tag_ids: list[int] = Field(default_factory=list)
    related_tag_ids: list[int] = Field(default_factory=list)
    matched_tag_refs: list[str] = Field(default_factory=list)
    related_tag_refs: list[str] = Field(default_factory=list)


class NodeSourceUpdate(BaseModel):
    source_system: str = Field(..., min_length=1, max_length=50)
    source_id: str = Field(..., min_length=1, max_length=255)
    source_part: str = Field(..., min_length=1, max_length=50)
    source_url: str = Field(..., min_length=1)
    data_type: Optional[str] = Field(
        None, description="Concrete content type owned by the source application"
    )


class NodeContributionRead(BaseModel):
    node_id: UUID
    node_title: str
    data_type: Optional[str] = None
    status: Optional[str] = None
    source_system: str
    source_id: str
    source_part: str
    source_url: Optional[str] = None
    contributed_type: Optional[str] = None
    mode: str = "a"
    push_count: int = 1
    pushed_at: datetime
    pushed_by: Optional[str] = None
