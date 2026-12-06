"""Inventory, immutable movement ledger, and stock reconciliation ORM models."""

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UUIDPrimaryKeyMixin, utc_now

MOVEMENT_TYPES = (
    "OPENING_STOCK",
    "PURCHASE_RECEIPT",
    "SALE",
    "SALES_RETURN",
    "PURCHASE_RETURN",
    "TRANSFER_OUT",
    "TRANSFER_IN",
    "DAMAGE",
    "EXPIRY",
    "STOCK_ADJUSTMENT",
    "STOCK_RESERVATION",
    "STOCK_RELEASE",
)


class BranchInventory(Base, UUIDPrimaryKeyMixin):
    """Current stock levels for a single branch product."""

    __tablename__ = "branch_inventory"
    __table_args__ = (
        UniqueConstraint("branch_product_id", name="uq_branch_inventory_product"),
        CheckConstraint("reserved_quantity >= 0", name="inv_reserved_non_neg"),
        CheckConstraint("damaged_quantity >= 0", name="inv_damaged_non_neg"),
        CheckConstraint("expired_quantity >= 0", name="inv_expired_non_neg"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    available_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    reserved_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    damaged_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    expired_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    last_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    branch_product = relationship("BranchProduct")


class InventoryMovement(Base, UUIDPrimaryKeyMixin):
    """Immutable inventory movement ledger."""

    __tablename__ = "inventory_movements"

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    previous_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    resulting_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    reference_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reference_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class InventoryReconciliation(Base, UUIDPrimaryKeyMixin):
    """Physical stock count & reconciliation session for a branch."""

    __tablename__ = "inventory_reconciliations"
    __table_args__ = (UniqueConstraint("branch_id", "reconciliation_number", name="uq_recon_branch_number"),)

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reconciliation_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False, index=True)
    initiated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items = relationship("InventoryReconciliationItem", back_populates="reconciliation", cascade="all, delete-orphan")


class InventoryReconciliationItem(Base, UUIDPrimaryKeyMixin):
    """Line item in a physical stock reconciliation."""

    __tablename__ = "inventory_reconciliation_items"

    reconciliation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory_reconciliations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False
    )
    system_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    counted_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    variance_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    reconciliation = relationship("InventoryReconciliation", back_populates="items")
