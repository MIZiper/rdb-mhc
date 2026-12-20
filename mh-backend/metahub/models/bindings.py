from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class BindingCreate(BaseModel):
    tag_id: int
    client_id: int
    client_node_id: UUID


class BindingUpdate(BaseModel):
    tag_id: Optional[int] = None
    client_id: Optional[int] = None
    client_node_id: Optional[UUID] = None


class BindingRead(BaseModel):
    id: int
    tag_id: int
    tag_ref: str
    client_id: int
    client_key: str
    client_name: str
    client_node_id: UUID
    node_url: Optional[str] = None
    # Cached from the client instance (may be stale until manually refreshed).
    node_title: Optional[str] = None
    description: Optional[str] = None
    node_tag_ids: list[int] = Field(default_factory=list)
    node_tag_refs: list[str] = Field(default_factory=list)
    info_updated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class BindingList(BaseModel):
    items: list[BindingRead]
    total: int
