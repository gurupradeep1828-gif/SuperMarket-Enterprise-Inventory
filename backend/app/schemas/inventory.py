"""Pydantic schemas for branch inventory, movements, valuation, and reconciliations."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field

AdjustmentType = Literal["OPENING_STOCK", "STOCK_ADJUSTMENT", "DAMAGE", "EXPIRY"]


class BranchInventoryOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    unit_of_measure: str
    available_quantity: Decimal
    reserved_quantity: Decimal
    damaged_quantity: Decimal
    expired_quantity: Decimal
    minimum_stock_level: Decimal
    purchase_price: Decimal
    selling_price: Decimal
    stock_cost_value: Decimal
    stock_retail_value: Decimal
    is_low_stock: bool
    is_out_of_stock: bool
    last_updated_at: datetime


class StockAdjustmentRequest(BaseModel):
    branch_product_id: uuid.UUID
    adjustment_type: AdjustmentType
    quantity_delta: Decimal = Field(..., description="Positive to add, negative to deduct (for DAMAGE/EXPIRY pass positive qty to move from available to damaged/expired or negative delta)")
    reason: str = Field(min_length=3, max_length=500)
    reference_id: str | None = Field(default=None, max_length=100)


class InventoryMovementOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    batch_id: uuid.UUID | None
    movement_type: str
    quantity_change: Decimal
    previous_quantity: Decimal
    resulting_quantity: Decimal
    unit_cost: Decimal | None
    reference_type: str
    reference_id: str
    user_id: uuid.UUID | None
    reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class InventoryValuationSummary(BaseModel):
    branch_id: uuid.UUID | None
    total_skus: int
    total_available_units: Decimal
    total_cost_value: Decimal
    total_retail_value: Decimal
    low_stock_count: int
    out_of_stock_count: int


class StockAgeingBucketOut(BaseModel):
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    available_quantity: Decimal
    days_since_last_movement: int
    ageing_bucket: Literal["0-30_DAYS", "31-60_DAYS", "61-90_DAYS", "90+_DAYS"]
    cost_value: Decimal


class ReconciliationItemInput(BaseModel):
    branch_product_id: uuid.UUID
    counted_quantity: Decimal = Field(ge=Decimal("0"))
    reason: str | None = Field(default=None, max_length=255)


class ReconciliationCreateRequest(BaseModel):
    notes: str | None = None
    items: list[ReconciliationItemInput] = Field(min_length=1)


class ReconciliationItemOut(BaseModel):
    id: uuid.UUID
    branch_product_id: uuid.UUID
    system_quantity: Decimal
    counted_quantity: Decimal
    variance_quantity: Decimal
    reason: str | None

    model_config = {"from_attributes": True}


class ReconciliationOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    reconciliation_number: str
    status: str
    initiated_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    notes: str | None
    created_at: datetime
    completed_at: datetime | None
    items: list[ReconciliationItemOut]

    model_config = {"from_attributes": True}
