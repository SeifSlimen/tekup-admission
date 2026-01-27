"""
Authentication endpoints.

Provides user info and token validation.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.security import TokenUser, get_current_user, require_viewer

router = APIRouter()


@router.get("/me")
async def get_current_user_info(
    user: Annotated[TokenUser, Depends(get_current_user)],
) -> dict:
    """
    Get current user information from JWT token.

    Returns user profile data extracted from Keycloak token.
    """
    return {
        "id": user.sub,
        "email": user.email,
        "name": user.name,
        "preferred_username": user.preferred_username,
        "roles": user.roles,
        "is_admin": "administrator" in user.roles,
        "is_officer": "admission_officer" in user.roles or "administrator" in user.roles,
        "can_view": len(user.roles) > 0,
    }


@router.get("/permissions")
async def get_user_permissions(
    user: Annotated[TokenUser, Depends(require_viewer)],
) -> dict:
    """
    Get detailed permissions for current user.

    Returns granular permissions based on roles.
    """
    is_admin = "administrator" in user.roles
    is_officer = "admission_officer" in user.roles or is_admin
    is_viewer = "viewer" in user.roles or is_officer

    return {
        "user_id": user.sub,
        "roles": user.roles,
        "permissions": {
            # Document permissions
            "documents.upload": is_officer,
            "documents.view": is_viewer,
            "documents.delete": is_officer,
            "documents.process": is_officer,
            "documents.validate": is_officer,
            # Match permissions
            "matches.view": is_viewer,
            "matches.correct": is_officer,
            # Admin permissions
            "system.config": is_admin,
            "system.users": is_admin,
            "audit.view": is_officer,
            "reports.generate": is_officer,
            "reports.export": is_admin,
        },
    }
