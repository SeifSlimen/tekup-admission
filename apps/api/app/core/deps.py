"""
FastAPI dependency injection utilities.

Re-exports common dependencies for cleaner imports in endpoint modules.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    TokenUser,
    get_current_user,
    get_optional_user,
    RequireRole,
    require_admin,
    require_officer,
    require_viewer,
    Roles,
)
from app.db.session import get_db


# Type aliases for cleaner dependency injection
CurrentUser = Annotated[TokenUser, Depends(get_current_user)]
OptionalUser = Annotated[TokenUser | None, Depends(get_optional_user)]
DbSession = Annotated[AsyncSession, Depends(get_db)]

# For backwards compatibility, alias TokenUser as User
User = TokenUser

__all__ = [
    # Database
    "get_db",
    "DbSession",
    # Auth
    "get_current_user",
    "get_optional_user",
    "TokenUser",
    "User",  # Alias for TokenUser
    "CurrentUser",
    "OptionalUser",
    # Roles
    "RequireRole",
    "require_admin",
    "require_officer",
    "require_viewer",
    "Roles",
]
