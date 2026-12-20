"""Application settings for MetaHub."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str
    postgres_port: int

    keycloak_url: str
    keycloak_url_public: str
    keycloak_realm: str
    keycloak_client_id: str

    auth_disabled: bool
    dev_user_sub: str
    dev_user_name: str
    dev_roles: str

    # Optional shared token used by TC to read catalog snapshots.
    sync_token: str

    @property
    def keycloak_issuer(self) -> str:
        if self.keycloak_url_public and self.keycloak_realm:
            return (
                f"{self.keycloak_url_public.rstrip('/')}"
                f"/realms/{self.keycloak_realm}"
            )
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
        postgres_db=os.getenv("POSTGRES_DB", "metahub"),
        postgres_host=os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=int(os.getenv("POSTGRES_PORT", "5432")),
        keycloak_url=keycloak_url,
        keycloak_url_public=os.getenv("KEYCLOAK_URL_PUBLIC", "") or keycloak_url,
        keycloak_realm=os.getenv("KEYCLOAK_REALM", ""),
        keycloak_client_id=os.getenv("KEYCLOAK_CLIENT_ID", ""),
        auth_disabled=_bool_env("MH_AUTH_DISABLED", False),
        dev_user_sub=os.getenv("MH_DEV_USER_SUB", "dev"),
        dev_user_name=os.getenv("MH_DEV_USER_NAME", "Developer"),
        dev_roles=os.getenv(
            "MH_DEV_ROLES",
            "metahub:edit,tap:admin",
        ),
        sync_token=os.getenv("METAHUB_SYNC_TOKEN", ""),
    )


settings = load_settings()
