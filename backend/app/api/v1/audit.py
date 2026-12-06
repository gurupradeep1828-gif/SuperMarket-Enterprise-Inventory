"""Audit log routes (Super Admin only)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.database.session import get_db
from app.repositories.audit_repo import AuditRepository
from app.schemas.audit import AuditLogOut
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=PaginatedResponse[AuditLogOut])
def list_audit_logs(
    branch_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    action: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _auth: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogOut]:
    branch_ids = [branch_id] if branch_id else None
    items, total = AuditRepository(db).list_logs(
        branch_ids=branch_ids, entity_type=entity_type, action=action, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=[AuditLogOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )
