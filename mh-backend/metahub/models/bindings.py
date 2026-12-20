from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class BindingCreate(BaseModel):
    tag_id: int
    client_id: int
    client_node_id: UUID
    node_tag_ids: list[int] = Field(default_factory=list)
    description: Optional[str] = None
    link: Optional[str] = None


class BindingUpdate(BaseModel):
    tag_id: Optional[int] = None
    client_id: Optional[int] = None
    client_node_id: Optional[UUID] = None
    node_tag_ids: Optional[list[int]] = None
    description: Optional[str] = None
    link: Optional[str] = None


class BindingRead(BaseModel):
    id: int
    tag_id: int
    client_id: int
    client_node_id: UUID
    node_tag_ids: list[int]
    description: Optional[str]
    link: Optional[str]
    created_at: datetime
    updated_at: datetime


class BindingList(BaseModel):
    items: list[BindingRead]
    total: int
