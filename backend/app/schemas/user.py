"""User management Pydantic schemas."""

from datetime import datetime
import uuid

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=10, max_length=128)
    role_name: str = Field(pattern=r"^(SUPER_ADMIN|BRANCH_MANAGER)$")
    branch_ids: list[uuid.UUID] = Field(default_factory=list)
    must_reset_password: bool = False


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    role_name: str | None = Field(default=None, pattern=r"^(SUPER_ADMIN|BRANCH_MANAGER)$")
    branch_ids: list[uuid.UUID] | None = None
    is_active: bool | None = None


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None
    role_name: str
    branch_ids: list[uuid.UUID]
    is_active: bool
    must_reset_password: bool
    created_at: datetime
    updated_at: datetime
