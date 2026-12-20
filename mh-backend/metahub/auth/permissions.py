"""Role-based permissions for MetaHub."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status

from metahub.auth.provider import get_current_user

ROLE_EDIT = "metahub:edit"
ROLE_ADMIN = "tap:admin"


def has_role(user: dict, role: str) -> bool:
    return role in user.get("roles", [])


def can_edit(user: dict) -> bool:
    return has_role(user, ROLE_EDIT) or has_role(user, ROLE_ADMIN)


def can_admin(user: dict) -> bool:
    return has_role(user, ROLE_ADMIN)


def require_edit(user: dict = Depends(get_current_user)) -> dict:
    if not can_edit(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{ROLE_EDIT}' or '{ROLE_ADMIN}' required",
        )
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if not can_admin(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{ROLE_ADMIN}' required",
        )
    return user
