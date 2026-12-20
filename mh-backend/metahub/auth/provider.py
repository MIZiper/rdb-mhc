"""Keycloak JWT authentication for MetaHub.

Uses the repository-wide realm/client convention and supports a local
development identity when ``MH_AUTH_DISABLED=true``.
"""

from __future__ import annotations

import hmac
import time
from typing import Any, Optional

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from metahub.settings import settings

_CERTS_TTL = 3600.0
_certs_cache: list[dict] = []
_certs_expiry: float = 0.0

security = HTTPBearer(auto_error=False)


def is_configured() -> bool:
    return bool(
        settings.keycloak_url
        and settings.keycloak_realm
        and settings.keycloak_client_id
    )


def _certs_url() -> str:
    server = settings.keycloak_url.rstrip("/")
    return f"{server}/realms/{settings.keycloak_realm}/protocol/openid-connect/certs"


async def _fetch_jwks() -> list[dict]:
    global _certs_cache, _certs_expiry
    now = time.time()
    if _certs_cache and now < _certs_expiry:
        return _certs_cache
    async with httpx.AsyncClient() as client:
        resp = await client.get(_certs_url())
        resp.raise_for_status()
        data = resp.json()
    _certs_cache = data.get("keys", [])
    _certs_expiry = now + _CERTS_TTL
    return _certs_cache


async def _decode_token(token: str) -> dict[str, Any]:
    if not is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Keycloak is not configured",
        )
    jwks = await _fetch_jwks()
    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token header",
        )

    kid = header.get("kid")
    if not kid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing kid",
        )

    key = next((k for k in jwks if k.get("kid") == kid), None)
    if key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Signing key not found",
        )

    try:
        return jwt.decode(
            token,
            key,
            algorithms=[header.get("alg", "RS256")],
            issuer=settings.keycloak_issuer,
            options={"verify_exp": True, "verify_aud": False, "verify_iss": True},
        )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


def _dev_user() -> dict:
    return {
        "sub": settings.dev_user_sub,
        "name": settings.dev_user_name,
        "roles": sorted(settings.dev_role_set),
    }


def _anonymous_user() -> dict:
    return {"sub": "", "name": "Anonymous", "roles": []}


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> dict:
    if settings.auth_disabled:
        return _dev_user()
    if not is_configured():
        return _anonymous_user()
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    payload = await _decode_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing sub claim",
        )

    client_roles = (
        payload.get("resource_access", {})
        .get(settings.keycloak_client_id, {})
        .get("roles", [])
    )
    realm_roles = payload.get("realm_access", {}).get("roles", [])
    roles = list({*client_roles, *realm_roles})
    name = payload.get("name") or payload.get("preferred_username") or sub
    return {"sub": sub, "name": name, "roles": roles}


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[dict]:
    if settings.auth_disabled:
        return _dev_user()
    if credentials is None:
        return None
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None


def _matches_sync_token(token: Optional[str]) -> bool:
    if not settings.sync_token or not token:
        return False
    return hmac.compare_digest(token, settings.sync_token)


async def require_snapshot_access(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[dict]:
    """Allow catalog snapshot reads for TC sync or an authenticated user.

    In development auth-disabled mode the snapshot remains open. When a shared
    sync token is configured it is accepted as a machine credential; otherwise
    the caller must present a valid Keycloak token (or auth must be unconfigured
    for compatibility with local setups).
    """
    if settings.auth_disabled:
        return _dev_user()
    if credentials and _matches_sync_token(credentials.credentials):
        return {"sub": "tc-sync", "name": "TC Sync", "roles": []}
    if not is_configured():
        return _anonymous_user()
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    return await get_current_user(credentials)
