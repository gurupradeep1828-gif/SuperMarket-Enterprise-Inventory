"""Branch-scoped supplier, purchase order, goods receipt, and purchase return API routes."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission
from app.database.session import get_db
from app.schemas.purchasing import (
    GoodsReceiptCreate,
    GoodsReceiptOut,
    PurchaseOrderCreate,
    PurchaseOrderOut,
    PurchaseReturnCreate,
    PurchaseReturnOut,
    SupplierCreate,
    SupplierOut,
    SupplierProductOut,
    SupplierProductUpsert,
    SupplierUpdate,
)
from app.services.purchasing_service import PurchasingService

router = APIRouter(prefix="/branches/{branch_id}", tags=["Suppliers & Purchasing"])


@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("supplier:read")),
    db: Session = Depends(get_db),
) -> list[SupplierOut]:
    enforce_branch_access(auth, branch_id, db)
    return [SupplierOut.model_validate(s) for s in PurchasingService(db).list_suppliers(branch_id)]


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    branch_id: uuid.UUID,
    body: SupplierCreate,
    auth: AuthContext = Depends(require_permission("supplier:write")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    enforce_branch_access(auth, branch_id, db)
    return SupplierOut.model_validate(PurchasingService(db).create_supplier(branch_id, body, actor_id=auth.user_id))


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    branch_id: uuid.UUID,
    supplier_id: uuid.UUID,
    body: SupplierUpdate,
    auth: AuthContext = Depends(require_permission("supplier:write")),
    db: Session = Depends(get_db),
) -> SupplierOut:
    enforce_branch_access(auth, branch_id, db)
    return SupplierOut.model_validate(
        PurchasingService(db).update_supplier(branch_id, supplier_id, body, actor_id=auth.user_id)
    )


@router.post("/suppliers/{supplier_id}/products", response_model=SupplierProductOut)
def link_supplier_product(
    branch_id: uuid.UUID,
    supplier_id: uuid.UUID,
    body: SupplierProductUpsert,
    auth: AuthContext = Depends(require_permission("supplier:write")),
    db: Session = Depends(get_db),
) -> SupplierProductOut:
    enforce_branch_access(auth, branch_id, db)
    return SupplierProductOut.model_validate(PurchasingService(db).link_supplier_product(branch_id, supplier_id, body))


@router.get("/purchase-orders", response_model=list[PurchaseOrderOut])
def list_purchase_orders(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("purchase:read")),
    db: Session = Depends(get_db),
) -> list[PurchaseOrderOut]:
    enforce_branch_access(auth, branch_id, db)
    return [PurchaseOrderOut.model_validate(po) for po in PurchasingService(db).list_purchase_orders(branch_id)]


@router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    branch_id: uuid.UUID,
    body: PurchaseOrderCreate,
    auth: AuthContext = Depends(require_permission("purchase:write")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    enforce_branch_access(auth, branch_id, db)
    return PurchaseOrderOut.model_validate(
        PurchasingService(db).create_purchase_order(branch_id, body, actor_id=auth.user_id)
    )


@router.post("/purchase-orders/{po_id}/approve", response_model=PurchaseOrderOut)
def approve_purchase_order(
    branch_id: uuid.UUID,
    po_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("purchase:approve")),
    db: Session = Depends(get_db),
) -> PurchaseOrderOut:
    enforce_branch_access(auth, branch_id, db)
    return PurchaseOrderOut.model_validate(
        PurchasingService(db).approve_purchase_order(branch_id, po_id, actor_id=auth.user_id)
    )


@router.post(
    "/purchase-orders/{po_id}/receive",
    response_model=GoodsReceiptOut,
    status_code=status.HTTP_201_CREATED,
)
def receive_purchase_order_goods(
    branch_id: uuid.UUID,
    po_id: uuid.UUID,
    body: GoodsReceiptCreate,
    auth: AuthContext = Depends(require_permission("purchase:write")),
    db: Session = Depends(get_db),
) -> GoodsReceiptOut:
    enforce_branch_access(auth, branch_id, db)
    return GoodsReceiptOut.model_validate(
        PurchasingService(db).receive_goods(branch_id, po_id, body, actor_id=auth.user_id)
    )


@router.post("/purchase-returns", response_model=PurchaseReturnOut, status_code=status.HTTP_201_CREATED)
def create_purchase_return(
    branch_id: uuid.UUID,
    body: PurchaseReturnCreate,
    auth: AuthContext = Depends(require_permission("purchase:write")),
    db: Session = Depends(get_db),
) -> PurchaseReturnOut:
    enforce_branch_access(auth, branch_id, db)
    return PurchaseReturnOut.model_validate(
        PurchasingService(db).create_purchase_return(branch_id, body, actor_id=auth.user_id)
    )
