"""Core node metadata API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class NodeMetaRead(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    updated_at: datetime
    tag_ids: list[int]
    creator_name: Optional[str] = None
    creator_sub: Optional[str] = None
    status: str = Field("draft", description="draft | pending_review | published | archived")
    visibility: str = Field("public", description="Visibility label")


class NodeStateRead(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    status: str
    updated_at: datetime
    tag_ids: list[int] = Field(default_factory=list)


class NodeMetaList(BaseModel):
    items: list[NodeMetaRead]
    total: int


class NodeTagRefSearch(BaseModel):
    tag_refs: list[str] = Field(default_factory=list)


class NodeTagRefMetaRead(NodeMetaRead):
    tag_refs: list[str] = Field(default_factory=list)


class NodeTagRefMetaList(BaseModel):
    items: list[NodeTagRefMetaRead]
    total: int


class NodeDeepSearchRequest(BaseModel):
    tag_ids: list[int] = Field(default_factory=list)
    include_descendants: bool = True
    include_bound: bool = True
    include_related: bool = True


class NodeDeepSearchMetaRead(NodeMetaRead):
    tag_refs: list[str] = Field(default_factory=list)
    via: str = "direct"
    matched_tag_ids: list[int] = Field(default_factory=list)


class NodeDeepSearchList(BaseModel):
    items: list[NodeDeepSearchMetaRead]
    total: int
    matched_tag_ids: list[int] = Field(default_factory=list)
    related_tag_ids: list[int] = Field(default_factory=list)
    matched_tag_refs: list[str] = Field(default_factory=list)
    related_tag_refs: list[str] = Field(default_factory=list)


class NodeDisplayTag(BaseModel):
    id: int
    ref: str
    name: str


class NodeDisplayRead(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    status: str
    visibility: str
    updated_at: datetime
    tags: list[NodeDisplayTag] = Field(default_factory=list)


class NodeCreate(BaseModel):
    title: str
    description: str
    tag_ids: list[int] = []
    visibility: str = "public"


class NodeUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    tag_ids: Optional[list[int]] = None
    status: Optional[str] = None
    visibility: Optional[str] = None


class NodeStatusUpdate(BaseModel):
    status: str = Field(..., description="draft | pending_review | published | archived")

    @field_validator("status")
    @classmethod
    def _validate_status(cls, value: str) -> str:
        allowed = {"draft", "pending_review", "published", "archived"}
        if value not in allowed:
            raise ValueError(f"status must be one of: {', '.join(sorted(allowed))}")
        return value
