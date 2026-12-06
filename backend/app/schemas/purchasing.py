"""Pydantic schemas for branch suppliers, purchase orders, goods receipts, and purchase returns."""

from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, EmailStr, Field


class SupplierCreate(BaseModel):
    supplier_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    contact_person: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    gstin: str | None = Field(default=None, max_length=32)
    address: str | None = None
    payment_terms: str | None = Field(default=None, max_length=120)


class SupplierUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    contact_person: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    gstin: str | None = Field(default=None, max_length=32)
    address: str | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class SupplierOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_code: str
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    gstin: str | None
    address: str | None
    payment_terms: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SupplierProductUpsert(BaseModel):
    branch_product_id: uuid.UUID
    supplier_sku: str | None = Field(default=None, max_length=64)
    last_purchase_price: Decimal = Field(ge=Decimal("0"))
    lead_time_days: int = Field(default=3, ge=0, le=365)
    is_preferred: bool = False


class SupplierProductOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    branch_product_id: uuid.UUID
    supplier_sku: str | None
    last_purchase_price: Decimal
    lead_time_days: int
    is_preferred: bool

    model_config = {"from_attributes": True}


class PurchaseOrderItemCreate(BaseModel):
    branch_product_id: uuid.UUID
    ordered_quantity: Decimal = Field(gt=Decimal("0"))
    unit_purchase_price: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))


class PurchaseOrderCreate(BaseModel):
    supplier_id: uuid.UUID
    order_date: date | None = None
    expected_delivery_date: date | None = None
    payment_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    items: list[PurchaseOrderItemCreate] = Field(min_length=1)


class PurchaseOrderItemOut(BaseModel):
    id: uuid.UUID
    branch_product_id: uuid.UUID
    ordered_quantity: Decimal
    received_quantity: Decimal
    unit_purchase_price: Decimal
    tax_rate: Decimal
    line_total: Decimal

    model_config = {"from_attributes": True}


class PurchaseOrderOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    po_number: str
    supplier_id: uuid.UUID
    status: str
    order_date: date
    expected_delivery_date: date | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    payment_reference: str | None
    created_by: uuid.UUID | None
    approved_by: uuid.UUID | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    items: list[PurchaseOrderItemOut]

    model_config = {"from_attributes": True}


class GoodsReceiptItemInput(BaseModel):
    purchase_order_item_id: uuid.UUID
    accepted_quantity: Decimal = Field(ge=Decimal("0"))
    rejected_quantity: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    rejection_reason: str | None = Field(default=None, max_length=255)
    batch_number: str | None = Field(default=None, max_length=80)
    manufacturing_date: date | None = None
    expiry_date: date | None = None


class GoodsReceiptCreate(BaseModel):
    notes: str | None = None
    items: list[GoodsReceiptItemInput] = Field(min_length=1)


class GoodsReceiptItemOut(BaseModel):
    id: uuid.UUID
    purchase_order_item_id: uuid.UUID
    branch_product_id: uuid.UUID
    accepted_quantity: Decimal
    rejected_quantity: Decimal
    rejection_reason: str | None
    batch_number: str | None
    manufacturing_date: date | None
    expiry_date: date | None
    unit_cost: Decimal

    model_config = {"from_attributes": True}


class GoodsReceiptOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    purchase_order_id: uuid.UUID
    receipt_number: str
    received_by: uuid.UUID | None
    received_at: datetime
    notes: str | None
    items: list[GoodsReceiptItemOut]

    model_config = {"from_attributes": True}


class PurchaseReturnItemInput(BaseModel):
    branch_product_id: uuid.UUID
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_cost: Decimal = Field(ge=Decimal("0"))


class PurchaseReturnCreate(BaseModel):
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None = None
    reason: str = Field(min_length=3, max_length=500)
    items: list[PurchaseReturnItemInput] = Field(min_length=1)


class PurchaseReturnOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: uuid.UUID | None
    return_number: str
    reason: str
    total_amount: Decimal
    created_at: datetime

    model_config = {"from_attributes": True}
