"""Pydantic schemas for inter-branch stock transfers and batch/expiry management."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, Field


class TransferItemCreate(BaseModel):
    source_branch_product_id: uuid.UUID
    destination_branch_product_id: uuid.UUID
    requested_quantity: Decimal = Field(gt=Decimal("0"))


class StockTransferCreate(BaseModel):
    source_branch_id: uuid.UUID
    destination_branch_id: uuid.UUID
    submit_immediately: bool = True
    notes: str | None = None
    items: list[TransferItemCreate] = Field(min_length=1)


class TransferItemReceiveInput(BaseModel):
    transfer_item_id: uuid.UUID
    received_quantity: Decimal = Field(ge=Decimal("0"))
    discrepancy_reason: str | None = Field(default=None, max_length=255)


class StockTransferReceiveRequest(BaseModel):
    notes: str | None = None
    items: list[TransferItemReceiveInput] = Field(min_length=1)


class StockTransferRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class StockTransferItemOut(BaseModel):
    id: uuid.UUID
    source_branch_product_id: uuid.UUID
    destination_branch_product_id: uuid.UUID
    equivalence_id: uuid.UUID
    requested_quantity: Decimal
    approved_quantity: Decimal
    dispatched_quantity: Decimal
    received_quantity: Decimal
    discrepancy_quantity: Decimal
    discrepancy_reason: str | None
    unit_conversion_factor: Decimal

    model_config = {"from_attributes": True}


class StockTransferOut(BaseModel):
    id: uuid.UUID
    transfer_number: str
    source_branch_id: uuid.UUID
    destination_branch_id: uuid.UUID
    status: str
    requested_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    dispatched_by: uuid.UUID | None
    received_by: uuid.UUID | None
    requested_at: datetime | None
    approved_at: datetime | None
    dispatched_at: datetime | None
    received_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[StockTransferItemOut]

    model_config = {"from_attributes": True}


class InventoryBatchOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    supplier_id: uuid.UUID | None
    batch_number: str
    manufacturing_date: date | None
    expiry_date: date | None
    received_quantity: Decimal
    remaining_quantity: Decimal
    unit_cost: Decimal
    status: str
    days_to_expiry: int | None = None
    created_at: datetime


class ExpiryProcessingSummaryOut(BaseModel):
    branch_id: uuid.UUID
    expired_batches_isolated: int
    total_units_isolated: Decimal
    near_expiry_batches_flagged: int
