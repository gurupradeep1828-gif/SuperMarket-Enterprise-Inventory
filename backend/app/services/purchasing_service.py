"""Supplier, purchase order, goods receipt, and purchase return service."""

from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.batch import InventoryBatch
from app.models.catalog import BranchProduct
from app.models.purchasing import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseReturn,
    PurchaseReturnItem,
    Supplier,
    SupplierProduct,
)
from app.repositories.audit_repo import AuditRepository
from app.schemas.purchasing import (
    GoodsReceiptCreate,
    PurchaseOrderCreate,
    PurchaseReturnCreate,
    SupplierCreate,
    SupplierProductUpsert,
    SupplierUpdate,
)
from app.services.inventory_service import InventoryService

TWO_DP = Decimal("0.01")
HUNDRED = Decimal("100")


class PurchasingService:
    """Manages strictly branch-scoped suppliers, purchase orders, receipts, and returns."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)
        self.inventory = InventoryService(db)

    # ---- Suppliers ----
    def list_suppliers(self, branch_id: uuid.UUID) -> list[Supplier]:
        return list(
            self.db.scalars(
                select(Supplier).where(Supplier.branch_id == branch_id).order_by(Supplier.name.asc())
            ).all()
        )

    def get_supplier(self, branch_id: uuid.UUID, supplier_id: uuid.UUID) -> Supplier:
        sup = self.db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.branch_id == branch_id))
        if sup is None:
            raise NotFoundError("Supplier not found in this branch.")
        return sup

    def create_supplier(self, branch_id: uuid.UUID, data: SupplierCreate, *, actor_id: uuid.UUID) -> Supplier:
        code = data.supplier_code.strip().upper()
        if self.db.scalar(select(Supplier).where(Supplier.branch_id == branch_id, Supplier.supplier_code == code)):
            raise ConflictError(f"Supplier code '{code}' already exists in this branch.")
        sup = Supplier(
            branch_id=branch_id,
            supplier_code=code,
            name=data.name.strip(),
            contact_person=data.contact_person,
            phone=data.phone,
            email=str(data.email) if data.email else None,
            gstin=data.gstin,
            address=data.address,
            payment_terms=data.payment_terms,
        )
        self.db.add(sup)
        self.db.flush()
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="SUPPLIER_CREATED",
            entity_type="supplier",
            entity_id=str(sup.id),
            new_values={"supplier_code": code, "name": sup.name},
        )
        self.db.commit()
        self.db.refresh(sup)
        return sup

    def update_supplier(
        self, branch_id: uuid.UUID, supplier_id: uuid.UUID, data: SupplierUpdate, *, actor_id: uuid.UUID
    ) -> Supplier:
        sup = self.get_supplier(branch_id, supplier_id)
        changes = data.model_dump(exclude_unset=True)
        for k, v in changes.items():
            if k == "email" and v is not None:
                v = str(v)
            setattr(sup, k, v)
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="SUPPLIER_UPDATED",
            entity_type="supplier",
            entity_id=str(sup.id),
            new_values=changes,
        )
        self.db.commit()
        self.db.refresh(sup)
        return sup

    def link_supplier_product(
        self, branch_id: uuid.UUID, supplier_id: uuid.UUID, data: SupplierProductUpsert
    ) -> SupplierProduct:
        self.get_supplier(branch_id, supplier_id)
        prod = self.db.scalar(
            select(BranchProduct).where(
                BranchProduct.id == data.branch_product_id,
                BranchProduct.branch_id == branch_id,
                BranchProduct.deleted_at.is_(None),
            )
        )
        if prod is None:
            raise NotFoundError("Branch product not found in this branch.")

        existing = self.db.scalar(
            select(SupplierProduct).where(
                SupplierProduct.supplier_id == supplier_id,
                SupplierProduct.branch_product_id == data.branch_product_id,
            )
        )
        if existing:
            existing.supplier_sku = data.supplier_sku
            existing.last_purchase_price = data.last_purchase_price
            existing.lead_time_days = data.lead_time_days
            existing.is_preferred = data.is_preferred
            self.db.commit()
            self.db.refresh(existing)
            return existing

        sp = SupplierProduct(
            branch_id=branch_id,
            supplier_id=supplier_id,
            branch_product_id=data.branch_product_id,
            supplier_sku=data.supplier_sku,
            last_purchase_price=data.last_purchase_price,
            lead_time_days=data.lead_time_days,
            is_preferred=data.is_preferred,
        )
        self.db.add(sp)
        self.db.commit()
        self.db.refresh(sp)
        return sp

    # ---- Purchase Orders ----
    def list_purchase_orders(self, branch_id: uuid.UUID) -> list[PurchaseOrder]:
        return list(
            self.db.scalars(
                select(PurchaseOrder).where(PurchaseOrder.branch_id == branch_id).order_by(desc(PurchaseOrder.created_at))
            ).all()
        )

    def get_purchase_order(self, branch_id: uuid.UUID, po_id: uuid.UUID) -> PurchaseOrder:
        po = self.db.scalar(
            select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.branch_id == branch_id)
        )
        if po is None:
            raise NotFoundError("Purchase order not found in this branch.")
        return po

    def create_purchase_order(
        self, branch_id: uuid.UUID, data: PurchaseOrderCreate, *, actor_id: uuid.UUID
    ) -> PurchaseOrder:
        supplier = self.get_supplier(branch_id, data.supplier_id)
        if not supplier.is_active:
            raise BusinessRuleError("Cannot create purchase order for an inactive supplier.")

        po_num = f"PO-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        po = PurchaseOrder(
            branch_id=branch_id,
            po_number=po_num,
            supplier_id=supplier.id,
            status="DRAFT",
            order_date=data.order_date or utc_now().date(),
            expected_delivery_date=data.expected_delivery_date,
            payment_reference=data.payment_reference,
            created_by=actor_id,
            notes=data.notes,
        )
        self.db.add(po)
        self.db.flush()

        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")
        for line in data.items:
            prod = self.db.scalar(
                select(BranchProduct).where(
                    BranchProduct.id == line.branch_product_id,
                    BranchProduct.branch_id == branch_id,
                    BranchProduct.deleted_at.is_(None),
                )
            )
            if prod is None:
                raise NotFoundError(f"Product '{line.branch_product_id}' does not belong to this branch.")

            line_sub = (line.ordered_quantity * line.unit_purchase_price).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            line_tax = (line_sub * line.tax_rate / HUNDRED).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            line_tot = (line_sub + line_tax).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            subtotal += line_sub
            tax_total += line_tax

            self.db.add(
                PurchaseOrderItem(
                    purchase_order_id=po.id,
                    branch_product_id=prod.id,
                    ordered_quantity=line.ordered_quantity,
                    unit_purchase_price=line.unit_purchase_price,
                    tax_rate=line.tax_rate,
                    line_total=line_tot,
                )
            )

        po.subtotal = subtotal.quantize(TWO_DP, rounding=ROUND_HALF_UP)
        po.tax_amount = tax_total.quantize(TWO_DP, rounding=ROUND_HALF_UP)
        po.total_amount = (subtotal + tax_total).quantize(TWO_DP, rounding=ROUND_HALF_UP)

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PO_CREATED",
            entity_type="purchase_order",
            entity_id=str(po.id),
            new_values={"po_number": po_num, "total_amount": str(po.total_amount)},
        )
        self.db.commit()
        self.db.refresh(po)
        return po

    def approve_purchase_order(self, branch_id: uuid.UUID, po_id: uuid.UUID, *, actor_id: uuid.UUID) -> PurchaseOrder:
        po = self.get_purchase_order(branch_id, po_id)
        if po.status != "DRAFT":
            raise BusinessRuleError(f"Only DRAFT purchase orders can be approved (current: {po.status}).")
        po.status = "APPROVED"
        po.approved_by = actor_id
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PO_APPROVED",
            entity_type="purchase_order",
            entity_id=str(po.id),
            new_values={"status": "APPROVED"},
        )
        self.db.commit()
        self.db.refresh(po)
        return po

    def receive_goods(
        self, branch_id: uuid.UUID, po_id: uuid.UUID, data: GoodsReceiptCreate, *, actor_id: uuid.UUID
    ) -> GoodsReceipt:
        po = self.get_purchase_order(branch_id, po_id)
        if po.status not in ("APPROVED", "PARTIALLY_RECEIVED"):
            raise BusinessRuleError(f"Purchase order must be APPROVED or PARTIALLY_RECEIVED (current: {po.status}).")

        po_items_by_id = {item.id: item for item in po.items}
        receipt_num = f"GRN-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        grn = GoodsReceipt(
            branch_id=branch_id,
            purchase_order_id=po.id,
            receipt_number=receipt_num,
            received_by=actor_id,
            notes=data.notes,
        )
        self.db.add(grn)
        self.db.flush()

        for line in data.items:
            po_item = po_items_by_id.get(line.purchase_order_item_id)
            if po_item is None:
                raise NotFoundError(f"PO item '{line.purchase_order_item_id}' does not belong to this purchase order.")

            if line.accepted_quantity == Decimal("0") and line.rejected_quantity == Decimal("0"):
                raise BusinessRuleError("Accepted or rejected quantity must be greater than zero.")

            remaining_open = po_item.ordered_quantity - po_item.received_quantity
            if line.accepted_quantity > remaining_open:
                raise BusinessRuleError(
                    f"Accepted quantity ({line.accepted_quantity}) exceeds remaining ordered quantity ({remaining_open})."
                )

            prod = self.db.get(BranchProduct, po_item.branch_product_id)
            assert prod is not None
            if prod.is_expiry_tracked and line.accepted_quantity > Decimal("0") and not line.expiry_date:
                raise BusinessRuleError(f"Expiry date is required when receiving expiry-tracked product '{prod.sku}'.")

            grn_item = GoodsReceiptItem(
                goods_receipt_id=grn.id,
                purchase_order_item_id=po_item.id,
                branch_product_id=prod.id,
                accepted_quantity=line.accepted_quantity,
                rejected_quantity=line.rejected_quantity,
                rejection_reason=line.rejection_reason,
                batch_number=line.batch_number,
                manufacturing_date=line.manufacturing_date,
                expiry_date=line.expiry_date,
                unit_cost=po_item.unit_purchase_price,
            )
            self.db.add(grn_item)
            self.db.flush()

            batch_id: uuid.UUID | None = None
            if line.accepted_quantity > Decimal("0") and (line.batch_number or prod.is_expiry_tracked or line.expiry_date):
                b_num = line.batch_number or f"BATCH-{receipt_num}-{prod.sku}"
                existing_batch = self.db.scalar(
                    select(InventoryBatch).where(
                        InventoryBatch.branch_id == branch_id,
                        InventoryBatch.branch_product_id == prod.id,
                        InventoryBatch.batch_number == b_num,
                    )
                )
                if existing_batch:
                    existing_batch.received_quantity += line.accepted_quantity
                    existing_batch.remaining_quantity += line.accepted_quantity
                    batch_id = existing_batch.id
                else:
                    batch = InventoryBatch(
                        branch_id=branch_id,
                        branch_product_id=prod.id,
                        supplier_id=po.supplier_id,
                        goods_receipt_item_id=grn_item.id,
                        batch_number=b_num,
                        manufacturing_date=line.manufacturing_date,
                        expiry_date=line.expiry_date,
                        received_quantity=line.accepted_quantity,
                        remaining_quantity=line.accepted_quantity,
                        unit_cost=po_item.unit_purchase_price,
                        status="ACTIVE",
                    )
                    self.db.add(batch)
                    self.db.flush()
                    batch_id = batch.id

            if line.accepted_quantity > Decimal("0"):
                po_item.received_quantity += line.accepted_quantity
                self.inventory.apply_movement(
                    branch_id=branch_id,
                    branch_product_id=prod.id,
                    movement_type="PURCHASE_RECEIPT",
                    quantity_change=line.accepted_quantity,
                    reference_type="GOODS_RECEIPT",
                    reference_id=receipt_num,
                    user_id=actor_id,
                    unit_cost=po_item.unit_purchase_price,
                    batch_id=batch_id,
                    reason=f"Received via {receipt_num} for PO {po.po_number}",
                    commit=False,
                )

                # Update branch-specific supplier product last purchase price
                sp = self.db.scalar(
                    select(SupplierProduct).where(
                        SupplierProduct.supplier_id == po.supplier_id,
                        SupplierProduct.branch_product_id == prod.id,
                    )
                )
                if sp:
                    sp.last_purchase_price = po_item.unit_purchase_price
                else:
                    self.db.add(
                        SupplierProduct(
                            branch_id=branch_id,
                            supplier_id=po.supplier_id,
                            branch_product_id=prod.id,
                            last_purchase_price=po_item.unit_purchase_price,
                        )
                    )

        # Update PO completion status
        all_received = all(item.received_quantity >= item.ordered_quantity for item in po.items)
        po.status = "RECEIVED" if all_received else "PARTIALLY_RECEIVED"

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="GOODS_RECEIVED",
            entity_type="goods_receipt",
            entity_id=str(grn.id),
            new_values={"receipt_number": receipt_num, "po_number": po.po_number, "po_status": po.status},
        )
        self.db.commit()
        self.db.refresh(grn)
        return grn

    def create_purchase_return(
        self, branch_id: uuid.UUID, data: PurchaseReturnCreate, *, actor_id: uuid.UUID
    ) -> PurchaseReturn:
        supplier = self.get_supplier(branch_id, data.supplier_id)
        ret_num = f"PR-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        pr = PurchaseReturn(
            branch_id=branch_id,
            supplier_id=supplier.id,
            purchase_order_id=data.purchase_order_id,
            return_number=ret_num,
            reason=data.reason,
            created_by=actor_id,
        )
        self.db.add(pr)
        self.db.flush()

        total = Decimal("0.00")
        for line in data.items:
            line_tot = (line.quantity * line.unit_cost).quantize(TWO_DP, rounding=ROUND_HALF_UP)
            total += line_tot
            self.db.add(
                PurchaseReturnItem(
                    purchase_return_id=pr.id,
                    branch_product_id=line.branch_product_id,
                    quantity=line.quantity,
                    unit_cost=line.unit_cost,
                    line_total=line_tot,
                )
            )
            self.inventory.apply_movement(
                branch_id=branch_id,
                branch_product_id=line.branch_product_id,
                movement_type="PURCHASE_RETURN",
                quantity_change=line.quantity,
                reference_type="PURCHASE_RETURN",
                reference_id=ret_num,
                user_id=actor_id,
                unit_cost=line.unit_cost,
                reason=data.reason,
                commit=False,
            )

        pr.total_amount = total.quantize(TWO_DP, rounding=ROUND_HALF_UP)
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PURCHASE_RETURN_CREATED",
            entity_type="purchase_return",
            entity_id=str(pr.id),
            new_values={"return_number": ret_num, "total_amount": str(pr.total_amount)},
        )
        self.db.commit()
        self.db.refresh(pr)
        return pr
