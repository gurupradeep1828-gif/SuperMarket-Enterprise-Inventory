"""Independent branch product catalog, identifier, and equivalence service."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from app.database.base import utc_now
from app.models.catalog import (
    BranchPrice,
    BranchProduct,
    Category,
    PriceHistory,
    ProductEquivalence,
    ProductIdentifier,
)
from app.models.inventory import BranchInventory
from app.repositories.audit_repo import AuditRepository
from app.schemas.catalog import (
    BranchProductCreate,
    BranchProductUpdate,
    CategoryCreate,
    ProductEquivalenceCreate,
    ProductIdentifierCreate,
)

UNIT_FAMILIES: dict[str, str] = {
    "PCS": "COUNT",
    "PACK": "COUNT",
    "BOX": "COUNT",
    "DOZEN": "COUNT",
    "KG": "MASS",
    "GRAM": "MASS",
    "LITER": "VOLUME",
    "ML": "VOLUME",
}


class CatalogService:
    """Manages strictly branch-scoped product catalogs and cross-branch equivalence mappings."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)

    # ---- Categories ----
    def list_categories(self, branch_id: uuid.UUID) -> list[Category]:
        stmt = (
            select(Category)
            .where(
                or_(Category.branch_id == branch_id, Category.branch_id.is_(None)),
                Category.is_active.is_(True),
            )
            .order_by(Category.name.asc())
        )
        return list(self.db.scalars(stmt).all())

    def create_category(
        self, branch_id: uuid.UUID, data: CategoryCreate, *, actor_id: uuid.UUID
    ) -> Category:
        existing = self.db.scalar(
            select(Category).where(Category.branch_id == branch_id, func.lower(Category.name) == data.name.lower())
        )
        if existing:
            raise ConflictError(f"Category '{data.name}' already exists in this branch.")
        category = Category(
            branch_id=branch_id,
            parent_id=data.parent_id,
            name=data.name.strip(),
            description=data.description,
        )
        self.db.add(category)
        self.db.flush()
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="CATEGORY_CREATED",
            entity_type="category",
            entity_id=str(category.id),
            new_values={"name": category.name},
        )
        self.db.commit()
        self.db.refresh(category)
        return category

    # ---- Branch Products ----
    def get_product(self, branch_id: uuid.UUID, product_id: uuid.UUID) -> BranchProduct:
        product = self.db.scalar(
            select(BranchProduct).where(
                BranchProduct.id == product_id,
                BranchProduct.branch_id == branch_id,
                BranchProduct.deleted_at.is_(None),
            )
        )
        if product is None:
            raise NotFoundError("Product not found in this branch.")
        return product

    def list_products(
        self,
        branch_id: uuid.UUID,
        *,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[BranchProduct], int]:
        stmt = select(BranchProduct).where(
            BranchProduct.branch_id == branch_id,
            BranchProduct.deleted_at.is_(None),
        )
        count_stmt = select(func.count(BranchProduct.id)).where(
            BranchProduct.branch_id == branch_id,
            BranchProduct.deleted_at.is_(None),
        )

        if search:
            pattern = f"%{search.strip()}%"
            cond = or_(
                BranchProduct.product_name.ilike(pattern),
                BranchProduct.sku.ilike(pattern),
                BranchProduct.barcode.ilike(pattern),
                BranchProduct.brand.ilike(pattern),
            )
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        if category_id is not None:
            stmt = stmt.where(BranchProduct.category_id == category_id)
            count_stmt = count_stmt.where(BranchProduct.category_id == category_id)

        if is_active is not None:
            stmt = stmt.where(BranchProduct.is_active.is_(is_active))
            count_stmt = count_stmt.where(BranchProduct.is_active.is_(is_active))

        total = self.db.scalar(count_stmt) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(BranchProduct.product_name.asc()).offset((page - 1) * page_size).limit(page_size)
            ).all()
        )
        return items, total

    def _validate_unique_identifiers(
        self,
        *,
        branch_id: uuid.UUID,
        sku: str,
        barcode: str | None,
        exclude_product_id: uuid.UUID | None = None,
    ) -> None:
        sku_stmt = select(BranchProduct).where(
            BranchProduct.branch_id == branch_id,
            BranchProduct.sku == sku,
        )
        if exclude_product_id:
            sku_stmt = sku_stmt.where(BranchProduct.id != exclude_product_id)
        if self.db.scalar(sku_stmt):
            raise ConflictError(f"SKU '{sku}' already exists in this branch.")

        if barcode:
            bc_stmt = select(BranchProduct).where(
                BranchProduct.branch_id == branch_id,
                BranchProduct.barcode == barcode,
                BranchProduct.deleted_at.is_(None),
            )
            if exclude_product_id:
                bc_stmt = bc_stmt.where(BranchProduct.id != exclude_product_id)
            if self.db.scalar(bc_stmt):
                raise ConflictError(f"Barcode '{barcode}' already exists in this branch.")

    def create_product(
        self,
        branch_id: uuid.UUID,
        data: BranchProductCreate,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> BranchProduct:
        sku = data.sku.strip()
        barcode = data.barcode.strip() if data.barcode else None
        self._validate_unique_identifiers(branch_id=branch_id, sku=sku, barcode=barcode)

        if data.category_id is not None:
            cat = self.db.get(Category, data.category_id)
            if cat is None or (cat.branch_id is not None and cat.branch_id != branch_id):
                raise NotFoundError("Category not found for this branch.")

        product = BranchProduct(
            branch_id=branch_id,
            category_id=data.category_id,
            product_name=data.product_name.strip(),
            sku=sku,
            barcode=barcode,
            brand=data.brand,
            description=data.description,
            unit_of_measure=data.unit_of_measure,
            purchase_price=data.purchase_price,
            selling_price=data.selling_price,
            tax_rate=data.tax_rate,
            is_tax_inclusive=data.is_tax_inclusive,
            hsn_code=data.hsn_code,
            minimum_stock_level=data.minimum_stock_level,
            reorder_quantity=data.reorder_quantity,
            product_image=data.product_image,
            is_expiry_tracked=data.is_expiry_tracked,
            is_active=data.is_active,
        )
        self.db.add(product)
        self.db.flush()

        # Initialize zeroed branch inventory record for the new branch product
        self.db.add(
            BranchInventory(
                branch_id=branch_id,
                branch_product_id=product.id,
            )
        )

        # Record initial baseline branch price and price history
        now = utc_now()
        self.db.add(
            BranchPrice(
                branch_id=branch_id,
                branch_product_id=product.id,
                purchase_price=data.purchase_price,
                selling_price=data.selling_price,
                tax_rate=data.tax_rate,
                is_tax_inclusive=data.is_tax_inclusive,
                is_promotional=False,
                effective_from=now,
                updated_by=actor_id,
            )
        )
        self.db.add(
            PriceHistory(
                branch_id=branch_id,
                branch_product_id=product.id,
                old_purchase_price=None,
                new_purchase_price=data.purchase_price,
                old_selling_price=None,
                new_selling_price=data.selling_price,
                old_tax_rate=None,
                new_tax_rate=data.tax_rate,
                is_tax_inclusive=data.is_tax_inclusive,
                change_reason="INITIAL_PRODUCT_PRICE",
                changed_by=actor_id,
            )
        )
        if barcode:
            self.db.add(
                ProductIdentifier(
                    branch_id=branch_id,
                    branch_product_id=product.id,
                    identifier_type="BARCODE",
                    identifier_value=barcode,
                    is_primary=True,
                )
            )

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PRODUCT_CREATED",
            entity_type="branch_product",
            entity_id=str(product.id),
            new_values={
                "sku": product.sku,
                "product_name": product.product_name,
                "selling_price": str(product.selling_price),
            },
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(product)
        return product

    def update_product(
        self,
        branch_id: uuid.UUID,
        product_id: uuid.UUID,
        data: BranchProductUpdate,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> BranchProduct:
        product = self.get_product(branch_id, product_id)
        changes = data.model_dump(exclude_unset=True)

        target_sku = changes.get("sku", product.sku).strip()
        target_barcode = changes["barcode"].strip() if changes.get("barcode") else (
            None if "barcode" in changes else product.barcode
        )
        self._validate_unique_identifiers(
            branch_id=branch_id,
            sku=target_sku,
            barcode=target_barcode,
            exclude_product_id=product.id,
        )

        old_values = {k: str(getattr(product, k)) for k in changes}
        for key, value in changes.items():
            if key in ("sku", "product_name") and isinstance(value, str):
                value = value.strip()
            if key == "barcode":
                value = value.strip() if isinstance(value, str) and value.strip() else None
            setattr(product, key, value)

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PRODUCT_UPDATED",
            entity_type="branch_product",
            entity_id=str(product.id),
            old_values=old_values,
            new_values={k: str(v) for k, v in changes.items()},
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(product)
        return product

    def archive_product(
        self,
        branch_id: uuid.UUID,
        product_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> BranchProduct:
        product = self.get_product(branch_id, product_id)
        product.is_active = False
        product.deleted_at = utc_now()
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PRODUCT_ARCHIVED",
            entity_type="branch_product",
            entity_id=str(product.id),
            old_values={"is_active": True},
            new_values={"is_active": False},
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(product)
        return product

    def add_identifier(
        self, branch_id: uuid.UUID, product_id: uuid.UUID, data: ProductIdentifierCreate
    ) -> ProductIdentifier:
        product = self.get_product(branch_id, product_id)
        val = data.identifier_value.strip()
        dup = self.db.scalar(
            select(ProductIdentifier).where(
                ProductIdentifier.branch_id == branch_id,
                ProductIdentifier.identifier_type == data.identifier_type,
                ProductIdentifier.identifier_value == val,
            )
        )
        if dup:
            raise ConflictError(f"Identifier '{data.identifier_type}:{val}' already exists in this branch.")

        ident = ProductIdentifier(
            branch_id=branch_id,
            branch_product_id=product.id,
            identifier_type=data.identifier_type,
            identifier_value=val,
            is_primary=data.is_primary,
        )
        self.db.add(ident)
        self.db.commit()
        self.db.refresh(ident)
        return ident

    # ---- Cross-branch Product Equivalences ----
    def create_equivalence(
        self,
        data: ProductEquivalenceCreate,
        *,
        actor_id: uuid.UUID,
        actor_is_super_admin: bool,
        actor_branch_ids: tuple[uuid.UUID, ...],
    ) -> ProductEquivalence:
        src = self.db.get(BranchProduct, data.source_branch_product_id)
        dst = self.db.get(BranchProduct, data.target_branch_product_id)
        if src is None or src.deleted_at is not None or dst is None or dst.deleted_at is not None:
            raise NotFoundError("Source or target branch product not found.")

        if src.branch_id == dst.branch_id:
            raise BusinessRuleError("Product equivalence must link products across different branches.")

        if not actor_is_super_admin and src.branch_id not in actor_branch_ids and dst.branch_id not in actor_branch_ids:
            raise ForbiddenError("You must belong to at least one branch involved in the equivalence mapping.")

        src_family = UNIT_FAMILIES.get(src.unit_of_measure)
        dst_family = UNIT_FAMILIES.get(dst.unit_of_measure)
        if src_family != dst_family:
            raise BusinessRuleError(
                f"Incompatible units for equivalence: '{src.unit_of_measure}' ({src_family}) vs '{dst.unit_of_measure}' ({dst_family})."
            )

        existing = self.db.scalar(
            select(ProductEquivalence).where(
                ProductEquivalence.source_branch_product_id == src.id,
                ProductEquivalence.target_branch_product_id == dst.id,
            )
        )
        if existing:
            raise ConflictError("Equivalence mapping between these branch products already exists.")

        eq = ProductEquivalence(
            common_product_code=data.common_product_code,
            source_branch_product_id=src.id,
            target_branch_product_id=dst.id,
            conversion_factor=data.conversion_factor,
            is_bidirectional=data.is_bidirectional,
            created_by=actor_id,
        )
        self.db.add(eq)
        self.db.flush()
        self.audit.create(
            user_id=actor_id,
            action="EQUIVALENCE_CREATED",
            entity_type="product_equivalence",
            entity_id=str(eq.id),
            new_values={
                "source_branch_product_id": str(src.id),
                "target_branch_product_id": str(dst.id),
                "conversion_factor": str(data.conversion_factor),
            },
        )
        self.db.commit()
        self.db.refresh(eq)
        return eq

    def list_equivalences(
        self,
        *,
        allowed_branch_ids: tuple[uuid.UUID, ...] | None,
    ) -> list[ProductEquivalence]:
        stmt = select(ProductEquivalence).where(ProductEquivalence.is_active.is_(True))
        all_items = list(self.db.scalars(stmt).all())
        if allowed_branch_ids is None:
            return all_items

        allowed_set = set(allowed_branch_ids)
        filtered: list[ProductEquivalence] = []
        for eq in all_items:
            src = self.db.get(BranchProduct, eq.source_branch_product_id)
            dst = self.db.get(BranchProduct, eq.target_branch_product_id)
            if (src and src.branch_id in allowed_set) or (dst and dst.branch_id in allowed_set):
                filtered.append(eq)
        return filtered
