"""Billing integration configuration, webhook ingestion, retry, and reconciliation routes."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, enforce_branch_access, require_permission
from app.database.session import get_db
from app.schemas.billing import (
    BillingEventOut,
    BillingIntegrationCreate,
    BillingIntegrationOut,
    BillingReconciliationReportOut,
    BillingWebhookAck,
    ExternalProductMappingCreate,
    ExternalProductMappingOut,
    SalesTransactionOut,
)
from app.services.billing_service import BillingService

router = APIRouter(tags=["Billing Integrations"])


@router.get("/branches/{branch_id}/integrations", response_model=list[BillingIntegrationOut])
def list_branch_integrations(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> list[BillingIntegrationOut]:
    enforce_branch_access(auth, branch_id, db)
    return [BillingIntegrationOut.model_validate(i) for i in BillingService(db).list_integrations(branch_id)]


@router.post(
    "/branches/{branch_id}/integrations",
    response_model=BillingIntegrationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_branch_integration(
    branch_id: uuid.UUID,
    body: BillingIntegrationCreate,
    auth: AuthContext = Depends(require_permission("billing:configure")),
    db: Session = Depends(get_db),
) -> BillingIntegrationOut:
    enforce_branch_access(auth, branch_id, db)
    integ = BillingService(db).create_integration(branch_id, body, actor_id=auth.user_id)
    return BillingIntegrationOut.model_validate(integ)


@router.get("/branches/{branch_id}/sales", response_model=list[SalesTransactionOut])
def list_branch_sales(
    branch_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> list[SalesTransactionOut]:
    enforce_branch_access(auth, branch_id, db)
    return [SalesTransactionOut.model_validate(s) for s in BillingService(db).list_sales(branch_id)]


@router.post(
    "/integrations/{integration_id}/mappings",
    response_model=ExternalProductMappingOut,
    status_code=status.HTTP_201_CREATED,
)
def create_external_mapping(
    integration_id: uuid.UUID,
    body: ExternalProductMappingCreate,
    auth: AuthContext = Depends(require_permission("billing:configure")),
    db: Session = Depends(get_db),
) -> ExternalProductMappingOut:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return ExternalProductMappingOut.model_validate(svc.create_product_mapping(integration_id, body, actor_id=auth.user_id))


@router.get("/integrations/{integration_id}/mappings", response_model=list[ExternalProductMappingOut])
def list_external_mappings(
    integration_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> list[ExternalProductMappingOut]:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return [ExternalProductMappingOut.model_validate(m) for m in svc.list_mappings(integration_id)]


@router.post("/integrations/{integration_id}/webhooks/sales", response_model=BillingWebhookAck)
async def ingest_billing_webhook(
    integration_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
) -> BillingWebhookAck:
    """Public signed webhook endpoint authenticated by HMAC-SHA256 + timestamp replay protection."""
    raw_body = await request.body()
    return BillingService(db).receive_webhook(
        integration_id=integration_id,
        raw_body=raw_body,
        headers=request.headers,
    )


@router.get("/integrations/{integration_id}/health", response_model=BillingIntegrationOut)
def get_integration_health(
    integration_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> BillingIntegrationOut:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return BillingIntegrationOut.model_validate(integ)


@router.get("/integrations/{integration_id}/events", response_model=list[BillingEventOut])
def list_integration_events(
    integration_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> list[BillingEventOut]:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return [BillingEventOut.model_validate(e) for e in svc.list_events(integration_id)]


@router.post("/integrations/{integration_id}/events/{event_id}/retry", response_model=BillingWebhookAck)
def retry_integration_event(
    integration_id: uuid.UUID,
    event_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:configure")),
    db: Session = Depends(get_db),
) -> BillingWebhookAck:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return svc.retry_failed_event(integration_id, event_id)


@router.get("/integrations/{integration_id}/reconciliation", response_model=BillingReconciliationReportOut)
def get_billing_reconciliation(
    integration_id: uuid.UUID,
    auth: AuthContext = Depends(require_permission("billing:read")),
    db: Session = Depends(get_db),
) -> BillingReconciliationReportOut:
    svc = BillingService(db)
    integ = svc.get_integration(integration_id)
    enforce_branch_access(auth, integ.branch_id, db)
    return svc.reconcile_sales_vs_inventory(integration_id)
