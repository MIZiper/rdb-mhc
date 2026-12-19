"""RDB-specific application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class RdbSettings:
    storage_root: str
    max_upload_mb: int
    frozen_statuses: str

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def frozen_status_set(self) -> set[str]:
        return {
            item.strip()
            for item in self.frozen_statuses.split(",")
            if item.strip()
        }


rdb_settings = RdbSettings(
    storage_root=os.getenv("RDB_STORAGE_ROOT", os.getenv("TC_STORAGE_ROOT", "./storage")),
    max_upload_mb=_int_env("RDB_MAX_UPLOAD_MB", _int_env("TC_MAX_UPLOAD_MB", 25)),
    frozen_statuses=os.getenv(
        "RDB_FROZEN_STATUSES",
        os.getenv("TC_FROZEN_STATUSES", "pending_review,published,archived"),
    ),
)
