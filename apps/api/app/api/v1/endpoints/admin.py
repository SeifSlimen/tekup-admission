"""
Admin endpoints.

Administrator-only system configuration and monitoring.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import TokenUser, require_admin
from app.db.models import SystemConfig
from app.db.session import get_db
from app.services.queue import QueueService, get_queue_service

router = APIRouter()


# ----------------------
# Pydantic Schemas
# ----------------------


class ConfigUpdate(BaseModel):
    """Request model for config update."""

    value: str
    description: str | None = None


class ConfigResponse(BaseModel):
    """Response model for config entry."""

    key: str
    value: str
    value_type: str
    description: str | None
    modified_by: str | None
    updated_at: str


# ----------------------
# Endpoints
# ----------------------


@router.get("/config")
async def list_config(
    user: Annotated[TokenUser, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """
    List all system configuration values.

    Requires: administrator role
    """
    result = await db.execute(
        select(SystemConfig).order_by(SystemConfig.config_key)
    )
    configs = result.scalars().all()

    return {
        "configs": [
            ConfigResponse(
                key=c.config_key,
                value=c.config_value,
                value_type=c.value_type,
                description=c.description,
                modified_by=c.modified_by,
                updated_at=c.updated_at.isoformat(),
            ).model_dump()
            for c in configs
        ],
        "total": len(configs),
    }


@router.get("/config/{key}")
async def get_config(
    key: str,
    user: Annotated[TokenUser, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConfigResponse:
    """
    Get a specific configuration value.

    Requires: administrator role
    """
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.config_key == key)
    )
    config = result.scalar_one_or_none()

    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration key '{key}' not found",
        )

    return ConfigResponse(
        key=config.config_key,
        value=config.config_value,
        value_type=config.value_type,
        description=config.description,
        modified_by=config.modified_by,
        updated_at=config.updated_at.isoformat(),
    )


@router.put("/config/{key}")
async def update_config(
    key: str,
    update: ConfigUpdate,
    user: Annotated[TokenUser, Depends(require_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConfigResponse:
    """
    Update a configuration value.

    Requires: administrator role
    """
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.config_key == key)
    )
    config = result.scalar_one_or_none()

    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Configuration key '{key}' not found",
        )

    config.config_value = update.value
    if update.description:
        config.description = update.description
    config.modified_by = user.sub

    await db.commit()
    await db.refresh(config)

    return ConfigResponse(
        key=config.config_key,
        value=config.config_value,
        value_type=config.value_type,
        description=config.description,
        modified_by=config.modified_by,
        updated_at=config.updated_at.isoformat(),
    )


@router.get("/queue/stats")
async def get_queue_stats(
    user: Annotated[TokenUser, Depends(require_admin)],
    queue: Annotated[QueueService, Depends(get_queue_service)],
) -> dict:
    """
    Get job queue statistics.

    Requires: administrator role
    """
    stats = queue.get_queue_stats()
    return {
        "queue": stats,
        "settings": {
            "job_timeout": settings.JOB_TIMEOUT,
            "max_retries": settings.JOB_MAX_RETRIES,
            "visibility_timeout": settings.JOB_VISIBILITY_TIMEOUT,
        },
    }


@router.post("/queue/recover")
async def recover_stale_jobs(
    user: Annotated[TokenUser, Depends(require_admin)],
    queue: Annotated[QueueService, Depends(get_queue_service)],
) -> dict:
    """
    Recover stale jobs that exceeded visibility timeout.

    Requires: administrator role
    """
    recovered = queue.recover_stale_jobs()
    return {
        "message": f"Recovered {recovered} stale jobs",
        "recovered": recovered,
    }


@router.get("/settings")
async def get_system_settings(
    user: Annotated[TokenUser, Depends(require_admin)],
) -> dict:
    """
    Get current system settings.

    Requires: administrator role
    """
    return {
        "environment": settings.ENVIRONMENT.value,
        "app_name": settings.APP_NAME,
        "confidence_thresholds": {
            "high": settings.HIGH_CONFIDENCE_THRESHOLD,
            "medium": settings.MEDIUM_CONFIDENCE_THRESHOLD,
        },
        "upload": {
            "max_size_bytes": settings.MAX_UPLOAD_SIZE,
            "allowed_types": list(settings.ALLOWED_CONTENT_TYPES),
        },
        "jobs": {
            "timeout": settings.JOB_TIMEOUT,
            "max_retries": settings.JOB_MAX_RETRIES,
            "visibility_timeout": settings.JOB_VISIBILITY_TIMEOUT,
            "result_ttl": settings.JOB_RESULT_TTL,
        },
        "audit_sample_rate": settings.AUDIT_SAMPLE_RATE,
    }
