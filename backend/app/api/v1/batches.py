"""Batch tracking, FEFO suggestions, and expiry management API routes."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission
from app.database.session import get_db
from app.schemas.transfer import ExpiryProcessingSummaryOut, InventoryBatchOut
from app.services.batch_service import BatchService

router = APIRouter(prefix="/branches/{branch_id}/batches", tags=["Batches & Expiry"])


@router.get("", response_model=list[InventoryBatchOut])
def list_branch_batches(
    branch_id: uuid.UUID,
    product_id: uuid.UUID | None = None,
    expiring_within_days: int | None = Query(default=None, ge=0, le=365),
    status: str | None = None,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> list[InventoryBatchOut]:
    enforce_branch_access(auth, branch_id, db)
    return BatchService(db).list_batches(
        branch_id,
        product_id=product_id,
        expiring_within_days=expiring_within_days,
        status_filter=status,
    )


@router.get("/fefo/{product_id}", response_model=list[InventoryBatchOut])
def get_fefo_batches(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> list[InventoryBatchOut]:
    enforce_branch_access(auth, branch_id, db)
    return BatchService(db).get_fefo_suggestions(branch_id, product_id)


@router.post("/process-expiries", response_model=ExpiryProcessingSummaryOut)
def process_branch_expiries(
    branch_id: uuid.UUID,
    near_expiry_days: int = Query(default=15, ge=1, le=180),
    auth: AuthContext = Depends(require_permission("inventory:adjust")),
    db: Session = Depends(get_db),
) -> ExpiryProcessingSummaryOut:
    enforce_branch_access(auth, branch_id, db)
    return BatchService(db).process_expiries(
        branch_id, near_expiry_days=near_expiry_days, actor_id=auth.user_id
    )
