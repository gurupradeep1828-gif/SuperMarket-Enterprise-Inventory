"""Branch-scoped pricing and price history API routes."""

from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission
from app.database.session import get_db
from app.middleware.request_context import get_client_ip
from app.schemas.catalog import (
    BranchPriceOut,
    BranchPriceUpdateRequest,
    EffectivePriceOut,
    PriceHistoryOut,
)
from app.services.pricing_service import PricingService

router = APIRouter(prefix="/branches/{branch_id}/prices", tags=["Pricing"])


@router.get("", response_model=list[EffectivePriceOut])
def list_branch_prices(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("price:read")),
    db: Session = Depends(get_db),
) -> list[EffectivePriceOut]:
    enforce_branch_access(auth, branch_id, db)
    return PricingService(db).list_branch_prices(branch_id)


@router.get("/{product_id}", response_model=EffectivePriceOut)
def get_effective_price(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    at_time: datetime | None = None,
    auth: AuthContext = Depends(require_permission("price:read")),
    db: Session = Depends(get_db),
) -> EffectivePriceOut:
    enforce_branch_access(auth, branch_id, db)
    return PricingService(db).get_effective_price(branch_id, product_id, at_time=at_time)


@router.put("/{product_id}", response_model=BranchPriceOut)
def update_branch_price(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    body: BranchPriceUpdateRequest,
    request: Request,
    auth: AuthContext = Depends(require_permission("price:write")),
    db: Session = Depends(get_db),
) -> BranchPriceOut:
    enforce_branch_access(auth, branch_id, db)
    rule = PricingService(db).update_price(
        branch_id,
        product_id,
        body,
        actor_id=auth.user_id,
        ip_address=get_client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return BranchPriceOut.model_validate(rule)


@router.get("/{product_id}/history", response_model=list[PriceHistoryOut])
def get_price_history(
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("price:read")),
    db: Session = Depends(get_db),
) -> list[PriceHistoryOut]:
    enforce_branch_access(auth, branch_id, db)
    return [PriceHistoryOut.model_validate(h) for h in PricingService(db).list_price_history(branch_id, product_id)]
