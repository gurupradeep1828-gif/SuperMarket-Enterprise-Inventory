"""Independent branch catalog, identifiers, equivalences, and pricing ORM models."""

from datetime import datetime
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Category(Base, UUIDPrimaryKeyMixin):
    """Product category (global template when branch_id is NULL, or branch-specific)."""

    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("branch_id", "name", name="uq_categories_branch_name"),)

    branch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="CASCADE"), nullable=True, index=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class BranchProduct(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Strictly branch-scoped product catalog entry."""

    __tablename__ = "branch_products"
    __table_args__ = (
        UniqueConstraint("branch_id", "sku", name="uq_branch_products_branch_sku"),
        Index(
            "uq_branch_products_branch_barcode",
            "branch_id",
            "barcode",
            unique=True,
            sqlite_where=text("barcode IS NOT NULL AND deleted_at IS NULL"),
            postgresql_where=text("barcode IS NOT NULL AND deleted_at IS NULL"),
        ),
        CheckConstraint("purchase_price >= 0", name="purchase_price_non_neg"),
        CheckConstraint("selling_price >= 0", name="selling_price_non_neg"),
        CheckConstraint("tax_rate >= 0 AND tax_rate <= 100", name="tax_rate_range"),
        CheckConstraint("minimum_stock_level >= 0", name="min_stock_non_neg"),
        CheckConstraint("reorder_quantity >= 0", name="reorder_qty_non_neg"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_of_measure: Mapped[str] = mapped_column(String(32), default="PCS", nullable=False)
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    is_tax_inclusive: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    hsn_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    minimum_stock_level: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    reorder_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=Decimal("0"), nullable=False)
    product_image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_expiry_tracked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    identifiers = relationship("ProductIdentifier", back_populates="branch_product", cascade="all, delete-orphan")
    prices = relationship("BranchPrice", back_populates="branch_product", cascade="all, delete-orphan")


class ProductIdentifier(Base, UUIDPrimaryKeyMixin):
    """Additional branch-scoped barcodes/EANs/alternate SKUs per branch product."""

    __tablename__ = "product_identifiers"
    __table_args__ = (
        UniqueConstraint("branch_id", "identifier_type", "identifier_value", name="uq_product_identifiers_branch_val"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    identifier_type: Mapped[str] = mapped_column(String(32), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    branch_product = relationship("BranchProduct", back_populates="identifiers")


class ProductEquivalence(Base, UUIDPrimaryKeyMixin):
    """Maps equivalent products across different branches for inter-branch transfers."""

    __tablename__ = "product_equivalences"
    __table_args__ = (
        UniqueConstraint(
            "source_branch_product_id",
            "target_branch_product_id",
            name="uq_product_equivalences_pair",
        ),
        CheckConstraint("conversion_factor > 0", name="conversion_factor_pos"),
    )

    common_product_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source_branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    target_branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    conversion_factor: Mapped[Decimal] = mapped_column(Numeric(14, 6), default=Decimal("1.000000"), nullable=False)
    is_bidirectional: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class BranchPrice(Base, UUIDPrimaryKeyMixin):
    """Scheduled, promotional, and effective pricing rules per branch product."""

    __tablename__ = "branch_prices"
    __table_args__ = (
        CheckConstraint("purchase_price >= 0", name="bp_purchase_price_non_neg"),
        CheckConstraint("selling_price >= 0", name="bp_selling_price_non_neg"),
        CheckConstraint("tax_rate >= 0 AND tax_rate <= 100", name="bp_tax_rate_range"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"), nullable=False)
    is_tax_inclusive: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_promotional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    branch_product = relationship("BranchProduct", back_populates="prices")


class PriceHistory(Base, UUIDPrimaryKeyMixin):
    """Immutable audit history of every branch price change."""

    __tablename__ = "price_history"

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branch_products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    old_purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    new_purchase_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    old_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    new_selling_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    old_tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    new_tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), nullable=False)
    is_tax_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
