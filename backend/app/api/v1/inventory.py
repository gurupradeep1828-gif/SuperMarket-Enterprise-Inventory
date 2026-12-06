"""Branch inventory, stock movements, valuation, ageing, and reconciliation API routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission, require_super_admin
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.schemas.common import PaginatedResponse
from app.schemas.inventory import (
    BranchInventoryOut,
    InventoryMovementOut,
    InventoryValuationSummary,
    ReconciliationCreateRequest,
    ReconciliationOut,
    StockAdjustmentRequest,
    StockAgeingBucketOut,
)
from app.services.inventory_service import InventoryService

router = APIRouter(tags=["Inventory"])


@router.get("/inventory/consolidated-valuation", response_model=InventoryValuationSummary)
def get_consolidated_valuation(
    _auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> InventoryValuationSummary:
    return InventoryService(db).get_valuation_summary(branch_id=None)


@router.get("/branches/{branch_id}/inventory", response_model=list[BranchInventoryOut])
def list_branch_inventory(
    branch_id: uuid.UUID,
    low_stock_only: bool = False,
    out_of_stock_only: bool = False,
    search: str | None = None,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> list[BranchInventoryOut]:
    enforce_branch_access(auth, branch_id, db)
    return InventoryService(db).list_branch_inventory(
        branch_id,
        low_stock_only=low_stock_only,
        out_of_stock_only=out_of_stock_only,
        search=search,
    )


@router.get("/branches/{branch_id}/inventory/valuation", response_model=InventoryValuationSummary)
def get_branch_valuation(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> InventoryValuationSummary:
    enforce_branch_access(auth, branch_id, db)
    return InventoryService(db).get_valuation_summary(branch_id=branch_id)


@router.get("/branches/{branch_id}/inventory/ageing", response_model=list[StockAgeingBucketOut])
def get_branch_stock_ageing(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> list[StockAgeingBucketOut]:
    enforce_branch_access(auth, branch_id, db)
    return InventoryService(db).get_stock_ageing(branch_id)


@router.get("/branches/{branch_id}/inventory/movements", response_model=PaginatedResponse[InventoryMovementOut])
def list_inventory_movements(
    branch_id: uuid.UUID,
    product_id: uuid.UUID | None = None,
    movement_type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryMovementOut]:
    enforce_branch_access(auth, branch_id, db)
    items, total = InventoryService(db).list_movements(
        branch_id, product_id=product_id, movement_type=movement_type, page=page, page_size=page_size
    )
    return PaginatedResponse(
        items=[InventoryMovementOut.model_validate(m) for m in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/branches/{branch_id}/inventory/{product_id}", response_model=BranchInventoryOut)
def get_product_inventory(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("inventory:read")),
    db: Session = Depends(get_db),
) -> BranchInventoryOut:
    enforce_branch_access(auth, branch_id, db)
    return InventoryService(db).get_product_inventory(branch_id, product_id)


@router.post(
    "/branches/{branch_id}/inventory/adjustments",
    response_model=InventoryMovementOut,
    status_code=status.HTTP_201_CREATED,
)
def adjust_branch_inventory(
    branch_id: uuid.UUID,
    body: StockAdjustmentRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("inventory:adjust")),
    db: Session = Depends(get_db),
) -> InventoryMovementOut:
    enforce_branch_access(auth, branch_id, db)
    movement = InventoryService(db).adjust_stock(
        branch_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return InventoryMovementOut.model_validate(movement)


@router.post(
    "/branches/{branch_id}/inventory/reconciliations",
    response_model=ReconciliationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_reconciliation(
    branch_id: uuid.UUID,
    body: ReconciliationCreateRequest,
    auth: AuthContext = Depends(require_permission("inventory:reconcile")),
    db: Session = Depends(get_db),
) -> ReconciliationOut:
    enforce_branch_access(auth, branch_id, db)
    recon = InventoryService(db).create_reconciliation(branch_id, body, actor_id=auth.user_id)
    return ReconciliationOut.model_validate(recon)


@router.post(
    "/branches/{branch_id}/inventory/reconciliations/{reconciliation_id}/approve",
    response_model=ReconciliationOut,
)
def approve_reconciliation(
    branch_id: uuid.UUID,
    reconciliation_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("inventory:reconcile")),
    db: Session = Depends(get_db),
) -> ReconciliationOut:
    enforce_branch_access(auth, branch_id, db)
    recon = InventoryService(db).approve_reconciliation(branch_id, reconciliation_id, actor_id=auth.user_id)
    return ReconciliationOut.model_validate(recon)
