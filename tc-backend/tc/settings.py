"""Application settings.

All environment lookups live here so the rest of the code depends on a single,
importable configuration object instead of scattered ``os.getenv`` calls.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # PostgreSQL
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str
    postgres_port: int

    # Keycloak
    keycloak_url: str
    keycloak_url_public: str
    keycloak_realm: str
    keycloak_client_id: str

    # Local development auth (bypass Keycloak when enabled).
    auth_disabled: bool
    dev_user_sub: str
    dev_user_name: str
    dev_roles: str

    # Tag catalog provider: ``local`` or ``metahub``.
    tag_provider: str
    # MetaHub host (used only when tag_provider == "metahub")
    metahub_host: str
    # Optional MetaHub client key, shared sync token and frontend URL.
    metahub_client: Optional[str]
    metahub_token: Optional[str]
    metahub_ui_url: str

    # Frontend (served as a static SPA when set)
    frontend_dist: Optional[str]

    @property
    def keycloak_issuer(self) -> str:
        if self.keycloak_url_public and self.keycloak_realm:
            return f"{self.keycloak_url_public.rstrip('/')}/realms/{self.keycloak_realm}"
        return ""

    @property
    def dev_role_set(self) -> set[str]:
        return {
            item.strip()
            for item in self.dev_roles.split(",")
            if item.strip()
        }


def load_settings() -> Settings:
    keycloak_url = os.getenv("KEYCLOAK_URL", "")
    return Settings(
        postgres_user=os.getenv("POSTGRES_USER", "postgres"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", "password"),
        postgres_db=os.getenv("POSTGRES_DB", "tc"),
        postgres_host=os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=_int_env("POSTGRES_PORT", 5432),
        keycloak_url=keycloak_url,
        keycloak_url_public=os.getenv("KEYCLOAK_URL_PUBLIC", "") or keycloak_url,
        keycloak_realm=os.getenv("KEYCLOAK_REALM", ""),
        keycloak_client_id=os.getenv("KEYCLOAK_CLIENT_ID", ""),
        auth_disabled=_bool_env("TC_AUTH_DISABLED", False),
        dev_user_sub=os.getenv("TC_DEV_USER_SUB", "dev"),
        dev_user_name=os.getenv("TC_DEV_USER_NAME", "Developer"),
        dev_roles=os.getenv(
            "TC_DEV_ROLES",
            "nodes:create,nodes:read_all,nodes:edit_any,nodes:review",
        ),
        tag_provider=os.getenv("TC_TAG_PROVIDER", "local").strip().lower(),
        metahub_host=os.getenv("TC_METAHUB", "localhost:8033"),
        metahub_client=os.getenv("TC_METAHUB_CLIENT") or None,
        metahub_token=os.getenv("TC_METAHUB_TOKEN") or None,
        metahub_ui_url=os.getenv("TC_METAHUB_UI", "http://localhost:5133").rstrip("/"),
        frontend_dist=os.getenv("FRONTEND_DIST") or None,
    )


settings = load_settings()
