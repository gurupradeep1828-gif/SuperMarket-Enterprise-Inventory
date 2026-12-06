"""Branch Pydantic schemas."""

from datetime import datetime
import uuid

from pydantic import BaseModel, EmailStr, Field


class BranchCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=150)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    gstin: str | None = Field(default=None, max_length=32)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    currency_code: str = Field(default="INR", min_length=3, max_length=8)
    allow_negative_stock: bool = False


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    gstin: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, max_length=64)
    currency_code: str | None = Field(default=None, min_length=3, max_length=8)
    allow_negative_stock: bool | None = None
    is_active: bool | None = None


class BranchOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    address: str | None
    city: str | None
    state: str | None
    phone: str | None
    email: str | None
    gstin: str | None
    timezone: str
    currency_code: str
    allow_negative_stock: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
