from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

_CLIENT_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _normalize_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if "://" not in value:
        value = f"http://{value}"
    return value.rstrip("/")


class ClientCreate(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    host: Optional[str] = None
    ui_url: Optional[str] = None

    @field_validator("key")
    @classmethod
    def validate_key(cls, value: str) -> str:
        value = value.strip().lower()
        if not _CLIENT_KEY_RE.fullmatch(value):
            raise ValueError("key must match [a-z0-9][a-z0-9_-]*")
        return value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_url(value)

    @field_validator("ui_url")
    @classmethod
    def validate_ui_url(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_url(value)


class ClientUpdate(BaseModel):
    key: Optional[str] = None
    name: Optional[str] = None
    host: Optional[str] = None
    ui_url: Optional[str] = None

    @field_validator("key")
    @classmethod
    def validate_key(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip().lower()
        if not _CLIENT_KEY_RE.fullmatch(value):
            raise ValueError("key must match [a-z0-9][a-z0-9_-]*")
        return value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_url(value)

    @field_validator("ui_url")
    @classmethod
    def validate_ui_url(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_url(value)


class ClientRead(BaseModel):
    id: int
    key: str
    name: str
    host: Optional[str]
    ui_url: Optional[str]
    category_count: int = 0
    tag_count: int = 0
    binding_count: int = 0
    created_at: datetime
    updated_at: datetime


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be empty")
        return value


class CategoryRead(BaseModel):
    id: int
    ref: str
    client_id: int
    name: str
    tag_count: int = 0
    created_at: datetime
    updated_at: datetime
