"""Billing integration, external product mapping, transactional inbox/outbox, and sales ORM models."""

from datetime import datetime
from decimal import Decimal
from typing import Any
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class BillingIntegration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-branch external billing software API configuration."""

    __tablename__ = "billing_integrations"

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    provider_name: Mapped[str] = mapped_column(String(80), nullable=False)
    api_base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    authentication_type: Mapped[str] = mapped_column(String(32), default="HMAC_SHA256", nullable=False)
    encrypted_credentials_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_reference: Mapped[str] = mapped_column(Text, nullable=False)
    polling_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    polling_interval_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False)
    retry_policy: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, index=True)
    last_successful_sync: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_failed_sync: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    mappings = relationship("ExternalProductMapping", back_populates="integration", cascade="all, delete-orphan")


class ExternalProductMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Maps external billing software product IDs to branch-specific products."""

    __tablename__ = "external_product_mappings"
    __table_args__ = (
        UniqueConstraint("integration_id", "external_product_id", name="uq_ext_map_integration_ext_prod"),
    )

    integration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("billing_integrations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_barcode: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    integration = relationship("BillingIntegration", back_populates="mappings")


class BillingEvent(Base, UUIDPrimaryKeyMixin):
    """Transactional inbox for idempotent billing webhook / polled events."""

    __tablename__ = "billing_events"
    __table_args__ = (
        UniqueConstraint("integration_id", "idempotency_key", name="uq_billing_events_idempotency"),
    )

    integration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("billing_integrations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_event_id: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(150), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    payload_reference: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class OutboxEvent(Base, UUIDPrimaryKeyMixin):
    """Transactional outbox for reliable downstream event dispatch."""

    __tablename__ = "outbox_events"

    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SalesTransaction(Base, UUIDPrimaryKeyMixin):
    """Recorded sales transaction imported from an external branch billing system."""

    __tablename__ = "sales_transactions"
    __table_args__ = (
        UniqueConstraint("integration_id", "external_transaction_id", name="uq_sales_tx_integration_ext_id"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    integration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("billing_integrations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_transaction_id: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    original_sales_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_transactions.id", ondelete="SET NULL"), nullable=True
    )
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    items = relationship("SalesTransactionItem", back_populates="sales_transaction", cascade="all, delete-orphan")


class SalesTransactionItem(Base, UUIDPrimaryKeyMixin):
    """Line item of a billing sales transaction preserving historical sale price."""

    __tablename__ = "sales_transaction_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="sales_item_qty_pos"),
        CheckConstraint("returned_quantity >= 0", name="sales_item_ret_non_neg"),
    )

    sales_transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    external_product_id: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    returned_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    discount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    final_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    sales_transaction = relationship("SalesTransaction", back_populates="items")
