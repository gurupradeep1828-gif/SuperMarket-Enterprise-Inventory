"""Dashboards, reports, and advisory intelligence API routes."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission, require_super_admin
from app.database.session import get_db
from app.models.branch import Branch
from app.repositories.branch_repo import BranchRepository
from app.schemas.inventory import InventoryValuationSummary
from app.schemas.reports import (
    BranchDashboardOut,
    BranchIntelligenceOut,
    BranchSummaryOut,
    SalesSeriesPoint,
    SuperAdminDashboardOut,
)
from app.services.intelligence_service import IntelligenceService
from app.services.inventory_service import InventoryService
from app.services.reports_service import ReportsService

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/super-admin-dashboard", response_model=SuperAdminDashboardOut)
def get_super_admin_dashboard(
    _auth: AuthContext = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> SuperAdminDashboardOut:
    return ReportsService(db).get_super_admin_dashboard()


@router.get("/branch-summary", response_model=list[BranchSummaryOut])
def get_branch_summary(
    auth: AuthContext = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
) -> list[BranchSummaryOut]:
    allowed = None if auth.is_super_admin else list(auth.branch_ids)
    branches: list[Branch] = BranchRepository(db).list_all(allowed_branch_ids=allowed)
    svc = ReportsService(db)
    return [svc.get_branch_summary(b) for b in branches]


@router.get("/branches/{branch_id}/dashboard", response_model=BranchDashboardOut)
def get_branch_dashboard(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
) -> BranchDashboardOut:
    branch = enforce_branch_access(auth, branch_id, db)
    return ReportsService(db).get_branch_dashboard(branch)


@router.get("/inventory", response_model=InventoryValuationSummary)
def get_inventory_report(
    branch_id: uuid.UUID | None = None,
    auth: AuthContext = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
) -> InventoryValuationSummary:
    if branch_id is not None:
        enforce_branch_access(auth, branch_id, db)
        return InventoryService(db).get_valuation_summary(branch_id=branch_id)
    if not auth.is_super_admin:
        # Scope to manager's primary branch if no branch_id specified
        return InventoryService(db).get_valuation_summary(branch_id=auth.branch_ids[0])
    return InventoryService(db).get_valuation_summary(branch_id=None)


@router.get("/sales", response_model=list[SalesSeriesPoint])
def get_sales_report(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
) -> list[SalesSeriesPoint]:
    branch = enforce_branch_access(auth, branch_id, db)
    return ReportsService(db).get_branch_dashboard(branch).daily_sales


@router.get("/branches/{branch_id}/intelligence", response_model=BranchIntelligenceOut)
def get_branch_intelligence(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
) -> BranchIntelligenceOut:
    enforce_branch_access(auth, branch_id, db)
    return IntelligenceService(db).get_branch_intelligence(branch_id)
