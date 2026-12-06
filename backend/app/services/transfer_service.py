"""Inter-branch stock transfer workflow across independent branch catalogs."""

from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.core.exceptions import BranchAccessDeniedError, BusinessRuleError, NotFoundError
from app.database.base import utc_now
from app.models.branch import Branch
from app.models.catalog import BranchProduct, ProductEquivalence
from app.models.notification import Notification
from app.models.transfer import StockTransfer, StockTransferItem
from app.repositories.audit_repo import AuditRepository
from app.schemas.transfer import (
    StockTransferCreate,
    StockTransferReceiveRequest,
    StockTransferRejectRequest,
)
from app.services.catalog_service import UNIT_FAMILIES
from app.services.inventory_service import InventoryService

FOUR_DP = Decimal("0.0001")


class TransferService:
    """Manages inter-branch transfer requests, approvals, reservations, dispatches, and receipts."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)
        self.inventory = InventoryService(db)

    def _require_branch_role(self, auth: AuthContext, branch_id: uuid.UUID, action_label: str) -> None:
        if not auth.is_super_admin and branch_id not in auth.branch_ids:
            raise BranchAccessDeniedError(f"Not authorized to {action_label} for branch '{branch_id}'.")

    def _resolve_equivalence(
        self, src_prod_id: uuid.UUID, dst_prod_id: uuid.UUID
    ) -> tuple[ProductEquivalence, Decimal]:
        eq = self.db.scalar(
            select(ProductEquivalence).where(
                ProductEquivalence.source_branch_product_id == src_prod_id,
                ProductEquivalence.target_branch_product_id == dst_prod_id,
                ProductEquivalence.is_active.is_(True),
            )
        )
        if eq is not None:
            return eq, eq.conversion_factor

        rev_eq = self.db.scalar(
            select(ProductEquivalence).where(
                ProductEquivalence.source_branch_product_id == dst_prod_id,
                ProductEquivalence.target_branch_product_id == src_prod_id,
                ProductEquivalence.is_bidirectional.is_(True),
                ProductEquivalence.is_active.is_(True),
            )
        )
        if rev_eq is not None:
            inv_factor = (Decimal("1") / rev_eq.conversion_factor).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
            return rev_eq, inv_factor

        raise BusinessRuleError(
            "No active product equivalence mapping exists between source and destination branch products."
        )

    def list_transfers(self, auth: AuthContext) -> list[StockTransfer]:
        stmt = select(StockTransfer).order_by(desc(StockTransfer.created_at))
        if not auth.is_super_admin:
            stmt = stmt.where(
                or_(
                    StockTransfer.source_branch_id.in_(auth.branch_ids),
                    StockTransfer.destination_branch_id.in_(auth.branch_ids),
                )
            )
        return list(self.db.scalars(stmt).all())

    def get_transfer(self, transfer_id: uuid.UUID, auth: AuthContext) -> StockTransfer:
        tr = self.db.get(StockTransfer, transfer_id)
        if tr is None:
            raise NotFoundError("Stock transfer not found.")
        if not auth.is_super_admin and tr.source_branch_id not in auth.branch_ids and tr.destination_branch_id not in auth.branch_ids:
            raise BranchAccessDeniedError("Access denied to this stock transfer.")
        return tr

    def create_transfer(self, data: StockTransferCreate, *, auth: AuthContext) -> StockTransfer:
        if data.source_branch_id == data.destination_branch_id:
            raise BusinessRuleError("Source and destination branches must be different.")

        self._require_branch_role(auth, data.destination_branch_id, "request stock transfer")
        if self.db.get(Branch, data.source_branch_id) is None or self.db.get(Branch, data.destination_branch_id) is None:
            raise NotFoundError("Source or destination branch not found.")

        tr_num = f"TRF-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        now = utc_now()
        status = "REQUESTED" if data.submit_immediately else "DRAFT"
        tr = StockTransfer(
            transfer_number=tr_num,
            source_branch_id=data.source_branch_id,
            destination_branch_id=data.destination_branch_id,
            status=status,
            requested_by=auth.user_id,
            requested_at=now if data.submit_immediately else None,
            notes=data.notes,
        )
        self.db.add(tr)
        self.db.flush()

        for line in data.items:
            src_prod = self.db.get(BranchProduct, line.source_branch_product_id)
            dst_prod = self.db.get(BranchProduct, line.destination_branch_product_id)
            if src_prod is None or src_prod.branch_id != data.source_branch_id or src_prod.deleted_at is not None:
                raise NotFoundError("Source branch product not found in source branch.")
            if dst_prod is None or dst_prod.branch_id != data.destination_branch_id or dst_prod.deleted_at is not None:
                raise NotFoundError("Destination branch product not found in destination branch.")

            if UNIT_FAMILIES.get(src_prod.unit_of_measure) != UNIT_FAMILIES.get(dst_prod.unit_of_measure):
                raise BusinessRuleError("Incompatible unit families between source and destination products.")

            eq, conv_factor = self._resolve_equivalence(src_prod.id, dst_prod.id)
            self.db.add(
                StockTransferItem(
                    transfer_id=tr.id,
                    source_branch_product_id=src_prod.id,
                    destination_branch_product_id=dst_prod.id,
                    equivalence_id=eq.id,
                    requested_quantity=line.requested_quantity,
                    unit_conversion_factor=conv_factor,
                )
            )

        self.db.add(
            Notification(
                branch_id=data.source_branch_id,
                category="TRANSFER",
                severity="INFO",
                title=f"Incoming transfer request {tr_num}",
                message=f"Branch {data.destination_branch_id} requested stock ({len(data.items)} items).",
                reference_type="stock_transfer",
                reference_id=str(tr.id),
            )
        )
        self.audit.create(
            branch_id=data.destination_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_CREATED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"transfer_number": tr_num, "status": status},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr

    def approve_transfer(self, transfer_id: uuid.UUID, *, auth: AuthContext) -> StockTransfer:
        tr = self.get_transfer(transfer_id, auth)
        self._require_branch_role(auth, tr.source_branch_id, "approve stock transfer")
        if tr.status not in ("DRAFT", "REQUESTED"):
            raise BusinessRuleError(f"Only DRAFT or REQUESTED transfers can be approved (current: {tr.status}).")

        for item in tr.items:
            item.approved_quantity = item.requested_quantity
            self.inventory.apply_movement(
                branch_id=tr.source_branch_id,
                branch_product_id=item.source_branch_product_id,
                movement_type="STOCK_RESERVATION",
                quantity_change=item.approved_quantity,
                reference_type="STOCK_TRANSFER",
                reference_id=tr.transfer_number,
                user_id=auth.user_id,
                reason=f"Reserved for transfer {tr.transfer_number}",
                commit=False,
            )

        tr.status = "APPROVED"
        tr.approved_by = auth.user_id
        tr.approved_at = utc_now()
        self.audit.create(
            branch_id=tr.source_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_APPROVED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"status": "APPROVED"},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr

    def reject_transfer(
        self, transfer_id: uuid.UUID, req: StockTransferRejectRequest, *, auth: AuthContext
    ) -> StockTransfer:
        tr = self.get_transfer(transfer_id, auth)
        self._require_branch_role(auth, tr.source_branch_id, "reject stock transfer")
        if tr.status not in ("DRAFT", "REQUESTED"):
            raise BusinessRuleError(f"Cannot reject transfer in status '{tr.status}'.")
        tr.status = "REJECTED"
        tr.notes = f"{tr.notes or ''}\nRejected: {req.reason}".strip()
        self.audit.create(
            branch_id=tr.source_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_REJECTED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"reason": req.reason},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr

    def dispatch_transfer(self, transfer_id: uuid.UUID, *, auth: AuthContext) -> StockTransfer:
        tr = self.get_transfer(transfer_id, auth)
        self._require_branch_role(auth, tr.source_branch_id, "dispatch stock transfer")
        if tr.status != "APPROVED":
            raise BusinessRuleError(f"Only APPROVED transfers can be dispatched (current: {tr.status}).")

        for item in tr.items:
            item.dispatched_quantity = item.approved_quantity
            self.inventory.apply_movement(
                branch_id=tr.source_branch_id,
                branch_product_id=item.source_branch_product_id,
                movement_type="TRANSFER_OUT",
                quantity_change=item.dispatched_quantity,
                reference_type="STOCK_TRANSFER",
                reference_id=tr.transfer_number,
                user_id=auth.user_id,
                reason=f"Dispatched via {tr.transfer_number}",
                consume_reserved=True,
                commit=False,
            )

        tr.status = "IN_TRANSIT"
        tr.dispatched_by = auth.user_id
        tr.dispatched_at = utc_now()
        self.audit.create(
            branch_id=tr.source_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_DISPATCHED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"status": "IN_TRANSIT"},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr

    def receive_transfer(
        self, transfer_id: uuid.UUID, req: StockTransferReceiveRequest, *, auth: AuthContext
    ) -> StockTransfer:
        tr = self.get_transfer(transfer_id, auth)
        self._require_branch_role(auth, tr.destination_branch_id, "receive stock transfer")
        if tr.status not in ("DISPATCHED", "IN_TRANSIT", "PARTIALLY_RECEIVED"):
            raise BusinessRuleError(f"Transfer cannot be received in status '{tr.status}'.")

        items_by_id = {item.id: item for item in tr.items}
        for line in req.items:
            item = items_by_id.get(line.transfer_item_id)
            if item is None:
                raise NotFoundError(f"Transfer item '{line.transfer_item_id}' not found.")

            total_received_so_far = item.received_quantity + line.received_quantity
            if total_received_so_far > item.dispatched_quantity:
                raise BusinessRuleError(
                    f"Received quantity ({total_received_so_far}) exceeds dispatched ({item.dispatched_quantity})."
                )

            item.received_quantity = total_received_so_far
            item.discrepancy_quantity = item.dispatched_quantity - item.received_quantity
            if line.discrepancy_reason:
                item.discrepancy_reason = line.discrepancy_reason

            if line.received_quantity > Decimal("0"):
                dest_qty = (line.received_quantity * item.unit_conversion_factor).quantize(
                    FOUR_DP, rounding=ROUND_HALF_UP
                )
                self.inventory.apply_movement(
                    branch_id=tr.destination_branch_id,
                    branch_product_id=item.destination_branch_product_id,
                    movement_type="TRANSFER_IN",
                    quantity_change=dest_qty,
                    reference_type="STOCK_TRANSFER",
                    reference_id=tr.transfer_number,
                    user_id=auth.user_id,
                    reason=f"Received from branch {tr.source_branch_id} via {tr.transfer_number}",
                    commit=False,
                )

        all_full = all(i.received_quantity >= i.dispatched_quantity for i in tr.items)
        tr.status = "COMPLETED" if all_full else "PARTIALLY_RECEIVED"
        tr.received_by = auth.user_id
        tr.received_at = utc_now()
        if req.notes:
            tr.notes = f"{tr.notes or ''}\nReceipt: {req.notes}".strip()

        self.audit.create(
            branch_id=tr.destination_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_RECEIVED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"status": tr.status},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr

    def cancel_transfer(self, transfer_id: uuid.UUID, *, auth: AuthContext) -> StockTransfer:
        tr = self.get_transfer(transfer_id, auth)
        if tr.status not in ("DRAFT", "REQUESTED", "APPROVED"):
            raise BusinessRuleError(f"Cannot cancel transfer in status '{tr.status}'.")

        if tr.status == "APPROVED":
            for item in tr.items:
                if item.approved_quantity > Decimal("0"):
                    self.inventory.apply_movement(
                        branch_id=tr.source_branch_id,
                        branch_product_id=item.source_branch_product_id,
                        movement_type="STOCK_RELEASE",
                        quantity_change=item.approved_quantity,
                        reference_type="STOCK_TRANSFER_CANCEL",
                        reference_id=tr.transfer_number,
                        user_id=auth.user_id,
                        reason=f"Released reservation on cancelled transfer {tr.transfer_number}",
                        commit=False,
                    )

        tr.status = "CANCELLED"
        self.audit.create(
            branch_id=tr.source_branch_id,
            user_id=auth.user_id,
            action="TRANSFER_CANCELLED",
            entity_type="stock_transfer",
            entity_id=str(tr.id),
            new_values={"status": "CANCELLED"},
        )
        self.db.commit()
        self.db.refresh(tr)
        return tr
