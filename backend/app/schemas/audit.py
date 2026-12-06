"""Audit log Pydantic schemas."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel


class AuditLogOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None
    user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    ip_address: str | None
    request_id: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
