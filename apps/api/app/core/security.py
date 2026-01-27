"""
Security module for Keycloak JWT validation and RBAC.

Implements authentication and authorization per Section 5.3 and 15.2.
"""

import httpx
from dataclasses import dataclass
from typing import List, Optional
from functools import lru_cache

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError, jwk
from jose.exceptions import JWKError

from app.core.config import settings


# HTTP Bearer token extractor
oauth2_scheme = HTTPBearer(auto_error=False)


@dataclass
class TokenUser:
    """Represents an authenticated user from JWT token."""

    sub: str  # Keycloak user ID
    email: Optional[str] = None
    name: Optional[str] = None
    preferred_username: Optional[str] = None
    roles: List[str] = None
    raw_token: str = None

    def __post_init__(self):
        if self.roles is None:
            self.roles = []

    def has_role(self, role: str) -> bool:
        """Check if user has a specific role."""
        return role in self.roles

    def has_any_role(self, roles: List[str]) -> bool:
        """Check if user has any of the specified roles."""
        return any(role in self.roles for role in roles)


class KeycloakJWKS:
    """Fetches and caches JWKS from Keycloak."""

    _keys: Optional[dict] = None
    _fetched: bool = False

    @classmethod
    async def get_keys(cls) -> dict:
        """Fetch JWKS from Keycloak (cached)."""
        if cls._fetched and cls._keys:
            return cls._keys

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(settings.KEYCLOAK_JWKS_URL)
                response.raise_for_status()
                cls._keys = response.json()
                cls._fetched = True
                return cls._keys
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to fetch JWKS from Keycloak: {str(e)}",
            )

    @classmethod
    def clear_cache(cls):
        """Clear cached JWKS (useful for testing or key rotation)."""
        cls._keys = None
        cls._fetched = False


async def decode_token(token: str) -> dict:
    """
    Decode and validate a JWT token from Keycloak.

    Validates:
    - Signature using JWKS
    - Issuer matches configured realm
    - Token is not expired
    """
    try:
        # Get unverified header to find key ID
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")

        if not kid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token missing key ID (kid)",
            )

        # Fetch JWKS and find matching key
        jwks = await KeycloakJWKS.get_keys()
        key_data = None

        for key in jwks.get("keys", []):
            if key.get("kid") == kid:
                key_data = key
                break

        if not key_data:
            # Key not found, might be rotated - clear cache and retry once
            KeycloakJWKS.clear_cache()
            jwks = await KeycloakJWKS.get_keys()
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    key_data = key
                    break

        if not key_data:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token signing key not found",
            )

        # Construct public key and verify
        public_key = jwk.construct(key_data)

        # Decode with verification
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            issuer=settings.KEYCLOAK_ISSUER,
            options={
                "verify_aud": False,  # Keycloak doesn't always set aud correctly
                "verify_iss": True,
                "verify_exp": True,
            },
        )

        return payload

    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
        )
    except JWKError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token key: {str(e)}",
        )


def extract_roles(payload: dict) -> List[str]:
    """
    Extract roles from Keycloak token payload.

    Keycloak stores roles in different locations depending on config:
    - realm_access.roles: Realm-level roles
    - resource_access.<client>.roles: Client-specific roles
    """
    roles = []

    # Extract realm roles
    realm_access = payload.get("realm_access", {})
    roles.extend(realm_access.get("roles", []))

    # Extract client roles (if needed)
    resource_access = payload.get("resource_access", {})
    client_access = resource_access.get(settings.KEYCLOAK_CLIENT_ID, {})
    roles.extend(client_access.get("roles", []))

    # Also check top-level 'roles' claim (custom mapper)
    if "roles" in payload and isinstance(payload["roles"], list):
        roles.extend(payload["roles"])

    return list(set(roles))  # Remove duplicates


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(oauth2_scheme),
) -> TokenUser:
    """
    Dependency to get the current authenticated user.

    Extracts and validates JWT from Authorization header.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    payload = await decode_token(token)

    roles = extract_roles(payload)

    return TokenUser(
        sub=payload.get("sub"),
        email=payload.get("email"),
        name=payload.get("name"),
        preferred_username=payload.get("preferred_username"),
        roles=roles,
        raw_token=token,
    )


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(oauth2_scheme),
) -> Optional[TokenUser]:
    """
    Dependency for optional authentication.

    Returns None if no token provided, TokenUser if valid token.
    """
    if not credentials:
        return None

    try:
        token = credentials.credentials
        payload = await decode_token(token)
        roles = extract_roles(payload)

        return TokenUser(
            sub=payload.get("sub"),
            email=payload.get("email"),
            name=payload.get("name"),
            preferred_username=payload.get("preferred_username"),
            roles=roles,
            raw_token=token,
        )
    except HTTPException:
        return None


class RequireRole:
    """
    Dependency class to require specific role(s).

    Usage:
        @router.get("/admin-only")
        async def admin_endpoint(user: TokenUser = Depends(RequireRole("administrator"))):
            ...
    """

    def __init__(self, *roles: str):
        self.required_roles = list(roles)

    async def __call__(
        self,
        user: TokenUser = Depends(get_current_user),
    ) -> TokenUser:
        if not user.has_any_role(self.required_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {self.required_roles}",
            )
        return user


# Pre-configured role dependencies for convenience
require_admin = RequireRole("administrator")
require_officer = RequireRole("administrator", "admission_officer")
require_viewer = RequireRole("administrator", "admission_officer", "viewer")


# Role constants (Section 5.2)
class Roles:
    """Role constants matching Keycloak configuration."""

    ADMINISTRATOR = "administrator"
    ADMISSION_OFFICER = "admission_officer"
    VIEWER = "viewer"

    ALL = [ADMINISTRATOR, ADMISSION_OFFICER, VIEWER]
    CAN_WRITE = [ADMINISTRATOR, ADMISSION_OFFICER]
    CAN_VALIDATE = [ADMINISTRATOR, ADMISSION_OFFICER]
    CAN_CONFIGURE = [ADMINISTRATOR]
