"""Pydantic schemas for billing integrations, product mappings, webhook events, and sales."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field

AuthType = Literal["HMAC_SHA256", "API_KEY", "OAUTH2", "BASIC"]
BillingEventType = Literal["SALE", "SALE_FAILED", "SALE_CANCELLED", "PARTIAL_RETURN", "COMPLETE_RETURN"]


class BillingIntegrationCreate(BaseModel):
    provider_name: str = Field(min_length=2, max_length=80)
    api_base_url: str = Field(min_length=8, max_length=500)
    authentication_type: AuthType = "HMAC_SHA256"
    api_credentials: str | None = Field(default=None, description="Secret API key/token; encrypted at rest and never returned")
    webhook_secret: str = Field(min_length=16, description="Shared secret for webhook HMAC signature verification")
    polling_enabled: bool = False
    polling_interval_seconds: int = Field(default=300, ge=30, le=86400)
    retry_policy: dict[str, Any] | None = None


class BillingIntegrationOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    provider_name: str
    api_base_url: str
    authentication_type: str
    polling_enabled: bool
    polling_interval_seconds: int
    retry_policy: dict[str, Any] | None
    status: str
    last_successful_sync: datetime | None
    last_failed_sync: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ExternalProductMappingCreate(BaseModel):
    external_product_id: str = Field(min_length=1, max_length=120)
    branch_product_id: uuid.UUID
    external_sku: str | None = Field(default=None, max_length=120)
    external_barcode: str | None = Field(default=None, max_length=120)


class ExternalProductMappingOut(BaseModel):
    id: uuid.UUID
    integration_id: uuid.UUID
    external_product_id: str
    branch_product_id: uuid.UUID
    external_sku: str | None
    external_barcode: str | None
    is_active: bool

    model_config = {"from_attributes": True}


class BillingLineItemPayload(BaseModel):
    external_product_id: str = Field(min_length=1, max_length=120)
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_price: Decimal = Field(ge=Decimal("0"))
    discount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    tax: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    final_amount: Decimal = Field(ge=Decimal("0"))


class BillingWebhookPayload(BaseModel):
    external_event_id: str = Field(min_length=1, max_length=150)
    idempotency_key: str = Field(min_length=1, max_length=150)
    event_type: BillingEventType
    external_transaction_id: str = Field(min_length=1, max_length=150)
    original_external_transaction_id: str | None = Field(default=None, max_length=150)
    transaction_date: datetime
    bill_status: Literal["PAID", "COMPLETED", "FAILED", "CANCELLED", "RETURNED"] = "COMPLETED"
    subtotal: Decimal = Field(ge=Decimal("0"))
    discount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    tax: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    total: Decimal = Field(ge=Decimal("0"))
    items: list[BillingLineItemPayload] = Field(default_factory=list)


class BillingWebhookAck(BaseModel):
    event_id: uuid.UUID
    processing_status: str
    sales_transaction_id: uuid.UUID | None = None
    message: str


class BillingEventOut(BaseModel):
    id: uuid.UUID
    integration_id: uuid.UUID
    external_event_id: str
    idempotency_key: str
    event_type: str
    signature_verified: bool
    processing_status: str
    retry_count: int
    received_at: datetime
    processed_at: datetime | None
    error_message: str | None

    model_config = {"from_attributes": True}


class SalesTransactionItemOut(BaseModel):
    id: uuid.UUID
    branch_product_id: uuid.UUID
    external_product_id: str
    quantity: Decimal
    returned_quantity: Decimal
    unit_price: Decimal
    discount: Decimal
    tax: Decimal
    final_amount: Decimal

    model_config = {"from_attributes": True}


class SalesTransactionOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    integration_id: uuid.UUID
    external_transaction_id: str
    original_sales_transaction_id: uuid.UUID | None
    transaction_date: datetime
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    status: str
    processed_at: datetime
    items: list[SalesTransactionItemOut]

    model_config = {"from_attributes": True}


class BillingReconciliationReportOut(BaseModel):
    integration_id: uuid.UUID
    branch_id: uuid.UUID
    total_completed_sales_units: Decimal
    total_returned_units: Decimal
    net_billed_units: Decimal
    net_ledger_deducted_units: Decimal
    discrepancy_units: Decimal
    is_reconciled: bool
    failed_events_count: int
