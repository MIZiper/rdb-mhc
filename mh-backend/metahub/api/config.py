"""Runtime configuration exposed to the MetaHub frontend."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from metahub.auth.permissions import can_admin, can_edit
from metahub.auth.provider import get_optional_user
from metahub.settings import settings

router = APIRouter(prefix="/config")


@router.get("")
async def get_config(user=Depends(get_optional_user)):
    roles = list(user.get("roles", [])) if user else []
    config = {
        "kc_url": settings.keycloak_url_public,
        "kc_realm": settings.keycloak_realm,
        "kc_client_id": settings.keycloak_client_id,
        "auth_disabled": settings.auth_disabled,
        "permissions": {
            "can_edit": bool(user) and can_edit(user),
            "can_admin": bool(user) and can_admin(user),
        },
    }
    if user is not None:
        config["user_sub"] = user.get("sub", "")
        config["user_name"] = user.get("name", "")
        config["user_roles"] = roles
    return config
