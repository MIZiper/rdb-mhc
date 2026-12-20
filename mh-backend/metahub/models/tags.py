from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    exposed: bool = False
    parent_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class TagUpdate(BaseModel):
    name: Optional[str] = None
    exposed: Optional[bool] = None
    parent_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class TagRead(BaseModel):
    id: int
    ref: str
    name: str
    category_id: int
    parent_id: Optional[int]
    exposed: bool
    binding_count: int = 0
    created_at: datetime
    updated_at: datetime


class TagDescendant(BaseModel):
    id: int
    name: str
    parent_id: Optional[int] = None


class TagSnapshotItem(BaseModel):
    ref: str
    name: str
    category_ref: str
    parent_ref: Optional[str]
    exposed: bool


class CategorySnapshotItem(BaseModel):
    ref: str
    name: str


class ClientSnapshotInfo(BaseModel):
    key: str
    name: str


class CatalogSnapshot(BaseModel):
    schema_version: int = 2
    provider_id: str = "metahub"
    revision: int
    generated_at: datetime
    client: Optional[ClientSnapshotInfo] = None
    categories: list[CategorySnapshotItem]
    tags: list[TagSnapshotItem]
