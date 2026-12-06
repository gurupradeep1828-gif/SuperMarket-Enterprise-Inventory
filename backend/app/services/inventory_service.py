"""Transactional inventory management, immutable movement ledger, valuation, ageing, and reconciliation."""

from datetime import UTC
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.branch import Branch
from app.models.catalog import BranchProduct
from app.models.inventory import (
    BranchInventory,
    InventoryMovement,
    InventoryReconciliation,
    InventoryReconciliationItem,
)
from app.models.notification import Notification
from app.repositories.audit_repo import AuditRepository
from app.schemas.inventory import (
    BranchInventoryOut,
    InventoryValuationSummary,
    ReconciliationCreateRequest,
    StockAdjustmentRequest,
    StockAgeingBucketOut,
)

TWO_DP = Decimal("0.01")


class InventoryService:
    """Single authoritative engine for atomic stock mutations and inventory analytics."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)

    def _get_or_create_inventory_for_update(
        self, branch_id: uuid.UUID, branch_product_id: uuid.UUID
    ) -> tuple[Branch, BranchProduct, BranchInventory]:
        branch = self.db.get(Branch, branch_id)
        if branch is None:
            raise NotFoundError("Branch not found.")

        product = self.db.scalar(
            select(BranchProduct).where(
                BranchProduct.id == branch_product_id,
                BranchProduct.branch_id == branch_id,
                BranchProduct.deleted_at.is_(None),
            )
        )
        if product is None:
            raise NotFoundError("Product not found in this branch.")

        inv = self.db.scalar(
            select(BranchInventory)
            .where(
                BranchInventory.branch_id == branch_id,
                BranchInventory.branch_product_id == branch_product_id,
            )
            .with_for_update()
        )
        if inv is None:
            inv = BranchInventory(branch_id=branch_id, branch_product_id=branch_product_id)
            self.db.add(inv)
            self.db.flush()
        return branch, product, inv

    def _maybe_create_stock_alert(self, branch_id: uuid.UUID, product: BranchProduct, inv: BranchInventory) -> None:
        if inv.available_quantity <= Decimal("0"):
            self.db.add(
                Notification(
                    branch_id=branch_id,
                    category="OUT_OF_STOCK",
                    severity="CRITICAL",
                    title=f"Out of stock: {product.product_name}",
                    message=f"SKU {product.sku} has reached {inv.available_quantity} {product.unit_of_measure}.",
                    reference_type="branch_product",
                    reference_id=str(product.id),
                )
            )
        elif product.minimum_stock_level > Decimal("0") and inv.available_quantity <= product.minimum_stock_level:
            self.db.add(
                Notification(
                    branch_id=branch_id,
                    category="LOW_STOCK",
                    severity="WARNING",
                    title=f"Low stock alert: {product.product_name}",
                    message=(
                        f"SKU {product.sku} available ({inv.available_quantity}) is at/below "
                        f"minimum level ({product.minimum_stock_level})."
                    ),
                    reference_type="branch_product",
                    reference_id=str(product.id),
                )
            )

    def apply_movement(
        self,
        *,
        branch_id: uuid.UUID,
        branch_product_id: uuid.UUID,
        movement_type: str,
        quantity_change: Decimal,
        reference_type: str,
        reference_id: str,
        user_id: uuid.UUID | None,
        reason: str | None = None,
        unit_cost: Decimal | None = None,
        batch_id: uuid.UUID | None = None,
        consume_reserved: bool = False,
        commit: bool = True,
    ) -> InventoryMovement:
        """Apply an atomic inventory update with row locking and immutable ledger logging."""
        if quantity_change == Decimal("0"):
            raise BusinessRuleError("quantity_change must be non-zero.")

        branch, product, inv = self._get_or_create_inventory_for_update(branch_id, branch_product_id)
        now = utc_now()

        if movement_type in ("OPENING_STOCK", "PURCHASE_RECEIPT", "SALES_RETURN", "TRANSFER_IN"):
            signed_delta = abs(quantity_change)
            prev_qty = inv.available_quantity
            new_qty = prev_qty + signed_delta
            inv.available_quantity = new_qty

        elif movement_type in ("SALE", "PURCHASE_RETURN", "TRANSFER_OUT"):
            qty_mag = abs(quantity_change)
            signed_delta = -qty_mag
            if consume_reserved:
                if inv.reserved_quantity < qty_mag:
                    raise BusinessRuleError(
                        f"Insufficient reserved quantity for {product.sku}: reserved={inv.reserved_quantity}, needed={qty_mag}."
                    )
                prev_qty = inv.available_quantity
                inv.reserved_quantity -= qty_mag
                new_qty = inv.available_quantity
            else:
                prev_qty = inv.available_quantity
                new_qty = prev_qty + signed_delta
                if new_qty < Decimal("0") and not branch.allow_negative_stock:
                    raise BusinessRuleError(
                        f"Insufficient stock for '{product.sku}': available={prev_qty}, requested={qty_mag}."
                    )
                inv.available_quantity = new_qty

        elif movement_type == "DAMAGE":
            qty_mag = abs(quantity_change)
            signed_delta = -qty_mag
            prev_qty = inv.available_quantity
            new_qty = prev_qty + signed_delta
            if new_qty < Decimal("0") and not branch.allow_negative_stock:
                raise BusinessRuleError(f"Insufficient available stock to mark damaged for '{product.sku}'.")
            inv.available_quantity = new_qty
            inv.damaged_quantity += qty_mag

        elif movement_type == "EXPIRY":
            qty_mag = abs(quantity_change)
            signed_delta = -qty_mag
            prev_qty = inv.available_quantity
            new_qty = prev_qty + signed_delta
            if new_qty < Decimal("0") and not branch.allow_negative_stock:
                raise BusinessRuleError(f"Insufficient available stock to mark expired for '{product.sku}'.")
            inv.available_quantity = new_qty
            inv.expired_quantity += qty_mag

        elif movement_type == "STOCK_ADJUSTMENT":
            signed_delta = quantity_change
            prev_qty = inv.available_quantity
            new_qty = prev_qty + signed_delta
            if new_qty < Decimal("0") and not branch.allow_negative_stock:
                raise BusinessRuleError(
                    f"Stock adjustment would make '{product.sku}' negative (available={prev_qty}, delta={signed_delta})."
                )
            inv.available_quantity = new_qty

        elif movement_type == "STOCK_RESERVATION":
            qty_mag = abs(quantity_change)
            signed_delta = -qty_mag
            prev_qty = inv.available_quantity
            new_qty = prev_qty - qty_mag
            if new_qty < Decimal("0"):
                raise BusinessRuleError(
                    f"Insufficient available stock to reserve '{product.sku}': available={prev_qty}, requested={qty_mag}."
                )
            inv.available_quantity = new_qty
            inv.reserved_quantity += qty_mag

        elif movement_type == "STOCK_RELEASE":
            qty_mag = abs(quantity_change)
            signed_delta = qty_mag
            if inv.reserved_quantity < qty_mag:
                raise BusinessRuleError(
                    f"Cannot release {qty_mag} for '{product.sku}'; reserved={inv.reserved_quantity}."
                )
            prev_qty = inv.available_quantity
            inv.reserved_quantity -= qty_mag
            new_qty = prev_qty + qty_mag
            inv.available_quantity = new_qty

        else:
            raise BusinessRuleError(f"Unsupported movement_type '{movement_type}'.")

        inv.last_updated_at = now
        movement = InventoryMovement(
            branch_id=branch_id,
            branch_product_id=branch_product_id,
            batch_id=batch_id,
            movement_type=movement_type,
            quantity_change=signed_delta,
            previous_quantity=prev_qty,
            resulting_quantity=new_qty,
            unit_cost=unit_cost if unit_cost is not None else product.purchase_price,
            reference_type=reference_type,
            reference_id=reference_id,
            user_id=user_id,
            reason=reason,
        )
        self.db.add(movement)
        self.db.flush()

        if signed_delta < Decimal("0"):
            self._maybe_create_stock_alert(branch_id, product, inv)

        if commit:
            self.db.commit()
            self.db.refresh(movement)
        return movement

    def adjust_stock(
        self,
        branch_id: uuid.UUID,
        req: StockAdjustmentRequest,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> InventoryMovement:
        ref_id = req.reference_id or f"ADJ-{uuid.uuid4().hex[:10].upper()}"
        movement = self.apply_movement(
            branch_id=branch_id,
            branch_product_id=req.branch_product_id,
            movement_type=req.adjustment_type,
            quantity_change=req.quantity_delta,
            reference_type="MANUAL_ADJUSTMENT",
            reference_id=ref_id,
            user_id=actor_id,
            reason=req.reason,
            commit=False,
        )
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action=f"INVENTORY_{req.adjustment_type}",
            entity_type="branch_inventory",
            entity_id=str(req.branch_product_id),
            new_values={
                "movement_type": req.adjustment_type,
                "quantity_change": str(movement.quantity_change),
                "resulting_quantity": str(movement.resulting_quantity),
                "reason": req.reason,
            },
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(movement)
        return movement

    def list_branch_inventory(
        self,
        branch_id: uuid.UUID,
        *,
        low_stock_only: bool = False,
        out_of_stock_only: bool = False,
        search: str | None = None,
    ) -> list[BranchInventoryOut]:
        stmt = (
            select(BranchInventory, BranchProduct)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .where(BranchInventory.branch_id == branch_id, BranchProduct.deleted_at.is_(None))
            .order_by(BranchProduct.product_name.asc())
        )
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                BranchProduct.product_name.ilike(pattern)
                | BranchProduct.sku.ilike(pattern)
                | BranchProduct.barcode.ilike(pattern)
            )

        rows = self.db.execute(stmt).all()
        result: list[BranchInventoryOut] = []
        for inv, prod in rows:
            is_oos = inv.available_quantity <= Decimal("0")
            is_low = is_oos or (
                prod.minimum_stock_level > Decimal("0") and inv.available_quantity <= prod.minimum_stock_level
            )
            if out_of_stock_only and not is_oos:
                continue
            if low_stock_only and not is_low:
                continue
            cost_val = (inv.available_quantity * prod.purchase_price).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            retail_val = (inv.available_quantity * prod.selling_price).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            result.append(
                BranchInventoryOut(
                    id=inv.id,
                    branch_id=inv.branch_id,
                    branch_product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.product_name,
                    unit_of_measure=prod.unit_of_measure,
                    available_quantity=inv.available_quantity,
                    reserved_quantity=inv.reserved_quantity,
                    damaged_quantity=inv.damaged_quantity,
                    expired_quantity=inv.expired_quantity,
                    minimum_stock_level=prod.minimum_stock_level,
                    purchase_price=prod.purchase_price,
                    selling_price=prod.selling_price,
                    stock_cost_value=cost_val,
                    stock_retail_value=retail_val,
                    is_low_stock=is_low,
                    is_out_of_stock=is_oos,
                    last_updated_at=inv.last_updated_at,
                )
            )
        return result

    def get_product_inventory(self, branch_id: uuid.UUID, product_id: uuid.UUID) -> BranchInventoryOut:
        items = self.list_branch_inventory(branch_id)
        for item in items:
            if item.branch_product_id == product_id:
                return item
        raise NotFoundError("Inventory record not found for product in this branch.")

    def get_valuation_summary(self, *, branch_id: uuid.UUID | None) -> InventoryValuationSummary:
        stmt = (
            select(BranchInventory, BranchProduct)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .where(BranchProduct.deleted_at.is_(None))
        )
        if branch_id is not None:
            stmt = stmt.where(BranchInventory.branch_id == branch_id)

        rows = self.db.execute(stmt).all()
        total_units = Decimal("0")
        total_cost = Decimal("0")
        total_retail = Decimal("0")
        low_count = 0
        oos_count = 0

        for inv, prod in rows:
            total_units += inv.available_quantity
            total_cost += inv.available_quantity * prod.purchase_price
            total_retail += inv.available_quantity * prod.selling_price
            if inv.available_quantity <= Decimal("0"):
                oos_count += 1
                low_count += 1
            elif prod.minimum_stock_level > Decimal("0") and inv.available_quantity <= prod.minimum_stock_level:
                low_count += 1

        return InventoryValuationSummary(
            branch_id=branch_id,
            total_skus=len(rows),
            total_available_units=total_units.quantize(Decimal("0.0001")),
            total_cost_value=total_cost.quantize(TWO_DP, rounding=ROUND_HALF_UP),
            total_retail_value=total_retail.quantize(TWO_DP, rounding=ROUND_HALF_UP),
            low_stock_count=low_count,
            out_of_stock_count=oos_count,
        )

    def get_stock_ageing(self, branch_id: uuid.UUID) -> list[StockAgeingBucketOut]:
        now = utc_now()
        stmt = (
            select(BranchInventory, BranchProduct)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .where(
                BranchInventory.branch_id == branch_id,
                BranchProduct.deleted_at.is_(None),
                BranchInventory.available_quantity > 0,
            )
        )
        rows = self.db.execute(stmt).all()
        buckets: list[StockAgeingBucketOut] = []
        for inv, prod in rows:
            last_mv = self.db.scalar(
                select(func.max(InventoryMovement.created_at)).where(
                    InventoryMovement.branch_id == branch_id,
                    InventoryMovement.branch_product_id == prod.id,
                )
            )
            ref_ts = last_mv or inv.last_updated_at
            if ref_ts.tzinfo is None:
                ref_ts = ref_ts.replace(tzinfo=UTC)
            days = max(0, (now - ref_ts).days)
            if days <= 30:
                bucket = "0-30_DAYS"
            elif days <= 60:
                bucket = "31-60_DAYS"
            elif days <= 90:
                bucket = "61-90_DAYS"
            else:
                bucket = "90+_DAYS"
            buckets.append(
                StockAgeingBucketOut(
                    branch_product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.product_name,
                    available_quantity=inv.available_quantity,
                    days_since_last_movement=days,
                    ageing_bucket=bucket,  # type: ignore[arg-type]
                    cost_value=(inv.available_quantity * prod.purchase_price).quantize(TWO_DP, rounding=ROUND_HALF_UP),
                )
            )
        return buckets

    def list_movements(
        self,
        branch_id: uuid.UUID,
        *,
        product_id: uuid.UUID | None = None,
        movement_type: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[InventoryMovement], int]:
        stmt = select(InventoryMovement).where(InventoryMovement.branch_id == branch_id)
        count_stmt = select(func.count(InventoryMovement.id)).where(InventoryMovement.branch_id == branch_id)

        if product_id is not None:
            stmt = stmt.where(InventoryMovement.branch_product_id == product_id)
            count_stmt = count_stmt.where(InventoryMovement.branch_product_id == product_id)
        if movement_type is not None:
            stmt = stmt.where(InventoryMovement.movement_type == movement_type)
            count_stmt = count_stmt.where(InventoryMovement.movement_type == movement_type)

        total = self.db.scalar(count_stmt) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(desc(InventoryMovement.created_at)).offset((page - 1) * page_size).limit(page_size)
            ).all()
        )
        return items, total

    # ---- Physical Stock Reconciliations ----
    def create_reconciliation(
        self, branch_id: uuid.UUID, req: ReconciliationCreateRequest, *, actor_id: uuid.UUID
    ) -> InventoryReconciliation:
        recon_num = f"REC-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        recon = InventoryReconciliation(
            branch_id=branch_id,
            reconciliation_number=recon_num,
            status="SUBMITTED",
            initiated_by=actor_id,
            notes=req.notes,
        )
        self.db.add(recon)
        self.db.flush()

        for item in req.items:
            _, _, inv = self._get_or_create_inventory_for_update(branch_id, item.branch_product_id)
            variance = item.counted_quantity - inv.available_quantity
            self.db.add(
                InventoryReconciliationItem(
                    reconciliation_id=recon.id,
                    branch_product_id=item.branch_product_id,
                    system_quantity=inv.available_quantity,
                    counted_quantity=item.counted_quantity,
                    variance_quantity=variance,
                    reason=item.reason,
                )
            )

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="RECONCILIATION_CREATED",
            entity_type="inventory_reconciliation",
            entity_id=str(recon.id),
            new_values={"reconciliation_number": recon_num, "item_count": len(req.items)},
        )
        self.db.commit()
        self.db.refresh(recon)
        return recon

    def approve_reconciliation(
        self, branch_id: uuid.UUID, reconciliation_id: uuid.UUID, *, actor_id: uuid.UUID
    ) -> InventoryReconciliation:
        recon = self.db.scalar(
            select(InventoryReconciliation).where(
                InventoryReconciliation.id == reconciliation_id,
                InventoryReconciliation.branch_id == branch_id,
            )
        )
        if recon is None:
            raise NotFoundError("Inventory reconciliation not found in this branch.")
        if recon.status == "APPROVED":
            raise ConflictError("Reconciliation is already approved.")

        for line in recon.items:
            _, _, inv = self._get_or_create_inventory_for_update(branch_id, line.branch_product_id)
            delta = line.counted_quantity - inv.available_quantity
            if delta != Decimal("0"):
                self.apply_movement(
                    branch_id=branch_id,
                    branch_product_id=line.branch_product_id,
                    movement_type="STOCK_ADJUSTMENT",
                    quantity_change=delta,
                    reference_type="RECONCILIATION",
                    reference_id=recon.reconciliation_number,
                    user_id=actor_id,
                    reason=line.reason or f"Physical count reconciliation {recon.reconciliation_number}",
                    commit=False,
                )

        recon.status = "APPROVED"
        recon.approved_by = actor_id
        recon.completed_at = utc_now()
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="RECONCILIATION_APPROVED",
            entity_type="inventory_reconciliation",
            entity_id=str(recon.id),
            new_values={"status": "APPROVED"},
        )
        self.db.commit()
        self.db.refresh(recon)
        return recon
