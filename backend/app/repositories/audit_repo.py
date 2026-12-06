"""Repository for immutable audit logs."""

from typing import Any
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.logging import redact_dict
from app.models.audit import AuditLog


class AuditRepository:
    """Data access layer for audit logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        branch_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            branch_id=branch_id,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=redact_dict(old_values) if old_values is not None else None,
            new_values=redact_dict(new_values) if new_values is not None else None,
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def list_logs(
        self,
        *,
        branch_ids: list[uuid.UUID] | None = None,
        entity_type: str | None = None,
        action: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog)
        count_stmt = select(func.count(AuditLog.id))

        if branch_ids is not None:
            stmt = stmt.where(AuditLog.branch_id.in_(branch_ids))
            count_stmt = count_stmt.where(AuditLog.branch_id.in_(branch_ids))
        if entity_type:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
            count_stmt = count_stmt.where(AuditLog.entity_type == entity_type)
        if action:
            stmt = stmt.where(AuditLog.action == action)
            count_stmt = count_stmt.where(AuditLog.action == action)

        total = self.db.scalar(count_stmt) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(desc(AuditLog.created_at)).offset((page - 1) * page_size).limit(page_size)
            ).all()
        )
        return items, total
