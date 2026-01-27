"""Immutable audit logging service for compliance and traceability.

Provides structured audit trail for:
- Document lifecycle events
- Validation actions (approve, reject, correct, escalate)
- User actions with full context
- System events
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models import ValidationEvent, ValidationAction
from app.core.security import TokenUser

logger = logging.getLogger(__name__)


@dataclass
class AuditContext:
    """Context for audit log entries."""

    user: TokenUser
    ip_address: str | None = None
    user_agent: str | None = None
    trace_id: str | None = None
    metadata: dict = field(default_factory=dict)


class AuditService:
    """Service for creating immutable audit logs."""

    def __init__(self, db: AsyncSession) -> None:
        """Initialize audit service with database session.

        Args:
            db: Async database session
        """
        self.db = db

    async def log_validation(
        self,
        document_id: UUID,
        action: ValidationAction,
        context: AuditContext,
        match_id: UUID | None = None,
        field_name: str | None = None,
        before_value: str | None = None,
        after_value: str | None = None,
        notes: str | None = None,
    ) -> ValidationEvent:
        """Log a validation event.

        Args:
            document_id: Document being validated
            action: Validation action taken
            context: Audit context with user info
            match_id: Optional related match ID
            field_name: Field being validated
            before_value: Value before change
            after_value: Value after change
            notes: Additional notes

        Returns:
            Created ValidationEvent
        """
        event = ValidationEvent(
            document_id=document_id,
            match_id=match_id,
            user_id=context.user.sub,
            user_email=context.user.email,
            user_roles=context.user.roles,
            action=action,
            field_name=field_name,
            before_value=before_value,
            after_value=after_value,
            notes=notes,
            metadata=context.metadata,
            ip_address=context.ip_address,
            user_agent=context.user_agent,
            trace_id=context.trace_id,
        )
        self.db.add(event)
        await self.db.flush()

        logger.info(
            f"Audit: {action.value} on document {document_id} by {context.user.email}",
            extra={
                "event_id": str(event.id),
                "document_id": str(document_id),
                "action": action.value,
                "user_id": context.user.sub,
                "trace_id": context.trace_id,
            },
        )

        return event

    async def log_approval(
        self,
        document_id: UUID,
        context: AuditContext,
        notes: str | None = None,
    ) -> ValidationEvent:
        """Log document approval.

        Args:
            document_id: Approved document ID
            context: Audit context
            notes: Optional notes

        Returns:
            Created ValidationEvent
        """
        return await self.log_validation(
            document_id=document_id,
            action=ValidationAction.APPROVE,
            context=context,
            notes=notes,
        )

    async def log_rejection(
        self,
        document_id: UUID,
        context: AuditContext,
        reason: str,
    ) -> ValidationEvent:
        """Log document rejection.

        Args:
            document_id: Rejected document ID
            context: Audit context
            reason: Rejection reason (required)

        Returns:
            Created ValidationEvent
        """
        return await self.log_validation(
            document_id=document_id,
            action=ValidationAction.REJECT,
            context=context,
            notes=reason,
        )

    async def log_correction(
        self,
        document_id: UUID,
        match_id: UUID,
        field_name: str,
        before_value: str,
        after_value: str,
        context: AuditContext,
        notes: str | None = None,
    ) -> ValidationEvent:
        """Log field correction.

        Args:
            document_id: Document ID
            match_id: Match being corrected
            field_name: Field being corrected
            before_value: Original value
            after_value: Corrected value
            context: Audit context
            notes: Optional notes

        Returns:
            Created ValidationEvent
        """
        return await self.log_validation(
            document_id=document_id,
            match_id=match_id,
            action=ValidationAction.CORRECT,
            context=context,
            field_name=field_name,
            before_value=before_value,
            after_value=after_value,
            notes=notes,
        )

    async def log_escalation(
        self,
        document_id: UUID,
        context: AuditContext,
        reason: str,
        assigned_to: str | None = None,
    ) -> ValidationEvent:
        """Log document escalation.

        Args:
            document_id: Escalated document ID
            context: Audit context
            reason: Escalation reason
            assigned_to: Optional assignee

        Returns:
            Created ValidationEvent
        """
        metadata = context.metadata.copy()
        if assigned_to:
            metadata["assigned_to"] = assigned_to

        return await self.log_validation(
            document_id=document_id,
            action=ValidationAction.ESCALATE,
            context=AuditContext(
                user=context.user,
                ip_address=context.ip_address,
                user_agent=context.user_agent,
                trace_id=context.trace_id,
                metadata=metadata,
            ),
            notes=reason,
        )

    async def log_comment(
        self,
        document_id: UUID,
        context: AuditContext,
        comment: str,
        match_id: UUID | None = None,
    ) -> ValidationEvent:
        """Log a comment on a document or match.

        Args:
            document_id: Document ID
            context: Audit context
            comment: Comment text
            match_id: Optional match ID

        Returns:
            Created ValidationEvent
        """
        return await self.log_validation(
            document_id=document_id,
            match_id=match_id,
            action=ValidationAction.COMMENT,
            context=context,
            notes=comment,
        )

    async def get_document_history(
        self,
        document_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ValidationEvent]:
        """Get audit history for a document.

        Args:
            document_id: Document ID
            limit: Maximum records to return
            offset: Records to skip

        Returns:
            List of ValidationEvents ordered by creation date desc
        """
        result = await self.db.execute(
            select(ValidationEvent)
            .where(ValidationEvent.document_id == document_id)
            .order_by(ValidationEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_user_activity(
        self,
        user_id: str,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ValidationEvent]:
        """Get audit history for a user.

        Args:
            user_id: User ID
            limit: Maximum records to return
            offset: Records to skip

        Returns:
            List of ValidationEvents ordered by creation date desc
        """
        result = await self.db.execute(
            select(ValidationEvent)
            .where(ValidationEvent.user_id == user_id)
            .order_by(ValidationEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_recent_activity(
        self,
        limit: int = 50,
        actions: list[ValidationAction] | None = None,
    ) -> list[ValidationEvent]:
        """Get recent audit activity across all documents.

        Args:
            limit: Maximum records to return
            actions: Optional filter by action types

        Returns:
            List of recent ValidationEvents
        """
        query = select(ValidationEvent).order_by(ValidationEvent.created_at.desc())

        if actions:
            query = query.where(ValidationEvent.action.in_(actions))

        result = await self.db.execute(query.limit(limit))
        return list(result.scalars().all())


def get_audit_service(db: AsyncSession) -> AuditService:
    """Get audit service instance for a database session.

    Args:
        db: Async database session

    Returns:
        AuditService instance
    """
    return AuditService(db)
