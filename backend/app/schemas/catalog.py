"""Pydantic schemas for branch-independent product catalogs and decimal pricing."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field

UnitOfMeasure = Literal["PCS", "KG", "GRAM", "LITER", "ML", "PACK", "BOX", "DOZEN"]
IdentifierType = Literal["BARCODE", "EAN13", "UPC", "ALT_SKU"]


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    parent_id: uuid.UUID | None = None


class CategoryOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    name: str
    description: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class BranchProductCreate(BaseModel):
    product_name: str = Field(min_length=1, max_length=200)
    sku: str = Field(min_length=1, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    category_id: uuid.UUID | None = None
    brand: str | None = Field(default=None, max_length=120)
    description: str | None = None
    unit_of_measure: UnitOfMeasure = "PCS"
    purchase_price: Decimal = Field(ge=Decimal("0"))
    selling_price: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    is_tax_inclusive: bool = True
    hsn_code: str | None = Field(default=None, max_length=32)
    minimum_stock_level: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    reorder_quantity: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    product_image: str | None = Field(default=None, max_length=500)
    is_expiry_tracked: bool = False
    is_active: bool = True


class BranchProductUpdate(BaseModel):
    product_name: str | None = Field(default=None, min_length=1, max_length=200)
    sku: str | None = Field(default=None, min_length=1, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    category_id: uuid.UUID | None = None
    brand: str | None = Field(default=None, max_length=120)
    description: str | None = None
    unit_of_measure: UnitOfMeasure | None = None
    hsn_code: str | None = Field(default=None, max_length=32)
    minimum_stock_level: Decimal | None = Field(default=None, ge=Decimal("0"))
    reorder_quantity: Decimal | None = Field(default=None, ge=Decimal("0"))
    product_image: str | None = Field(default=None, max_length=500)
    is_expiry_tracked: bool | None = None
    is_active: bool | None = None


class BranchProductOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    category_id: uuid.UUID | None
    product_name: str
    sku: str
    barcode: str | None
    brand: str | None
    description: str | None
    unit_of_measure: str
    purchase_price: Decimal
    selling_price: Decimal
    tax_rate: Decimal
    is_tax_inclusive: bool
    hsn_code: str | None
    minimum_stock_level: Decimal
    reorder_quantity: Decimal
    product_image: str | None
    is_expiry_tracked: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductIdentifierCreate(BaseModel):
    identifier_type: IdentifierType
    identifier_value: str = Field(min_length=1, max_length=120)
    is_primary: bool = False


class ProductIdentifierOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    identifier_type: str
    identifier_value: str
    is_primary: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductEquivalenceCreate(BaseModel):
    common_product_code: str | None = Field(default=None, max_length=64)
    source_branch_product_id: uuid.UUID
    target_branch_product_id: uuid.UUID
    conversion_factor: Decimal = Field(default=Decimal("1"), gt=Decimal("0"))
    is_bidirectional: bool = True


class ProductEquivalenceOut(BaseModel):
    id: uuid.UUID
    common_product_code: str | None
    source_branch_product_id: uuid.UUID
    target_branch_product_id: uuid.UUID
    conversion_factor: Decimal
    is_bidirectional: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class BranchPriceUpdateRequest(BaseModel):
    purchase_price: Decimal = Field(ge=Decimal("0"))
    selling_price: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    is_tax_inclusive: bool = True
    is_promotional: bool = False
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    change_reason: str | None = Field(default=None, max_length=255)


class BranchPriceOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    purchase_price: Decimal
    selling_price: Decimal
    tax_rate: Decimal
    is_tax_inclusive: bool
    is_promotional: bool
    effective_from: datetime
    effective_until: datetime | None
    updated_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class EffectivePriceOut(BaseModel):
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    purchase_price: Decimal
    selling_price: Decimal
    tax_rate: Decimal
    is_tax_inclusive: bool
    is_promotional: bool
    base_price_ex_tax: Decimal
    tax_amount: Decimal
    final_price_inc_tax: Decimal


class PriceHistoryOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    branch_product_id: uuid.UUID
    old_purchase_price: Decimal | None
    new_purchase_price: Decimal
    old_selling_price: Decimal | None
    new_selling_price: Decimal
    old_tax_rate: Decimal | None
    new_tax_rate: Decimal
    is_tax_inclusive: bool
    change_reason: str | None
    changed_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}
