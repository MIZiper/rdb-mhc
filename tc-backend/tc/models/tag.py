"""Tag catalog API schemas."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class TagCategoryRead(BaseModel):
    id: int
    name: str
    ref: Optional[str] = None


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    category_id: Optional[int] = None
    parent_id: Optional[int] = None
    exposed: bool = False


class TagUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    exposed: Optional[bool] = None
    parent_id: Optional[int] = None


class TagCategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class TagCategoryUpdate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)


class TagRead(BaseModel):
    id: int
    name: str
    parent_id: Optional[int] = None
    category_id: Optional[int] = None
    exposed: bool = False
    ref: Optional[str] = None
    state: str = "active"


class TagResolved(BaseModel):
    id: int
    name: str
    parent_id: Optional[int] = None
    ref: Optional[str] = None
