"""Batch tracking, FEFO suggestions, near-expiry alerts, and expired stock isolation service."""

from datetime import date, timedelta
from decimal import Decimal
import uuid

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.batch import InventoryBatch
from app.models.catalog import BranchProduct
from app.models.notification import Notification
from app.repositories.audit_repo import AuditRepository
from app.schemas.transfer import ExpiryProcessingSummaryOut, InventoryBatchOut
from app.services.inventory_service import InventoryService


class BatchService:
    """Manages batch-wise stock, FEFO picking suggestions, and expiry isolation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.inventory = InventoryService(db)
        self.audit = AuditRepository(db)

    @staticmethod
    def _to_out(batch: InventoryBatch, today: date) -> InventoryBatchOut:
        days_left = (batch.expiry_date - today).days if batch.expiry_date is not None else None
        return InventoryBatchOut(
            id=batch.id,
            branch_id=batch.branch_id,
            branch_product_id=batch.branch_product_id,
            supplier_id=batch.supplier_id,
            batch_number=batch.batch_number,
            manufacturing_date=batch.manufacturing_date,
            expiry_date=batch.expiry_date,
            received_quantity=batch.received_quantity,
            remaining_quantity=batch.remaining_quantity,
            unit_cost=batch.unit_cost,
            status=batch.status,
            days_to_expiry=days_left,
            created_at=batch.created_at,
        )

    def list_batches(
        self,
        branch_id: uuid.UUID,
        *,
        product_id: uuid.UUID | None = None,
        expiring_within_days: int | None = None,
        status_filter: str | None = None,
    ) -> list[InventoryBatchOut]:
        today = utc_now().date()
        stmt = select(InventoryBatch).where(InventoryBatch.branch_id == branch_id)
        if product_id is not None:
            stmt = stmt.where(InventoryBatch.branch_product_id == product_id)
        if status_filter is not None:
            stmt = stmt.where(InventoryBatch.status == status_filter)
        if expiring_within_days is not None:
            cutoff = today + timedelta(days=expiring_within_days)
            stmt = stmt.where(
                InventoryBatch.expiry_date.is_not(None),
                InventoryBatch.expiry_date <= cutoff,
                InventoryBatch.remaining_quantity > 0,
            )
        batches = list(
            self.db.scalars(stmt.order_by(asc(InventoryBatch.expiry_date), asc(InventoryBatch.created_at))).all()
        )
        return [self._to_out(b, today) for b in batches]

    def get_fefo_suggestions(self, branch_id: uuid.UUID, product_id: uuid.UUID) -> list[InventoryBatchOut]:
        """Return active, non-expired batches sorted First-Expired-First-Out (FEFO)."""
        today = utc_now().date()
        stmt = (
            select(InventoryBatch)
            .where(
                InventoryBatch.branch_id == branch_id,
                InventoryBatch.branch_product_id == product_id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.status.in_(("ACTIVE", "NEAR_EXPIRY")),
            )
            .order_by(asc(InventoryBatch.expiry_date), asc(InventoryBatch.created_at))
        )
        batches = [
            b for b in self.db.scalars(stmt).all() if b.expiry_date is None or b.expiry_date >= today
        ]
        return [self._to_out(b, today) for b in batches]

    def process_expiries(
        self, branch_id: uuid.UUID, *, near_expiry_days: int = 15, actor_id: uuid.UUID | None = None
    ) -> ExpiryProcessingSummaryOut:
        """Isolate expired batches into expired_quantity and flag near-expiry batches."""
        today = utc_now().date()
        near_cutoff = today + timedelta(days=near_expiry_days)

        batches = list(
            self.db.scalars(
                select(InventoryBatch).where(
                    InventoryBatch.branch_id == branch_id,
                    InventoryBatch.remaining_quantity > 0,
                    InventoryBatch.expiry_date.is_not(None),
                    InventoryBatch.status != "EXPIRED",
                )
            ).all()
        )

        isolated_count = 0
        isolated_units = Decimal("0")
        near_count = 0

        for batch in batches:
            assert batch.expiry_date is not None
            prod = self.db.get(BranchProduct, batch.branch_product_id)
            prod_name = prod.product_name if prod else str(batch.branch_product_id)

            if batch.expiry_date < today:
                qty = batch.remaining_quantity
                self.inventory.apply_movement(
                    branch_id=branch_id,
                    branch_product_id=batch.branch_product_id,
                    movement_type="EXPIRY",
                    quantity_change=qty,
                    reference_type="BATCH_EXPIRY",
                    reference_id=batch.batch_number,
                    user_id=actor_id,
                    unit_cost=batch.unit_cost,
                    batch_id=batch.id,
                    reason=f"Auto-isolated expired batch {batch.batch_number} (expired {batch.expiry_date})",
                    commit=False,
                )
                batch.remaining_quantity = Decimal("0")
                batch.status = "EXPIRED"
                isolated_count += 1
                isolated_units += qty
                self.db.add(
                    Notification(
                        branch_id=branch_id,
                        category="EXPIRY",
                        severity="CRITICAL",
                        title=f"Expired batch isolated: {prod_name}",
                        message=f"Batch {batch.batch_number} ({qty} units) expired on {batch.expiry_date} and was isolated.",
                        reference_type="inventory_batch",
                        reference_id=str(batch.id),
                    )
                )
            elif batch.expiry_date <= near_cutoff and batch.status != "NEAR_EXPIRY":
                batch.status = "NEAR_EXPIRY"
                near_count += 1
                self.db.add(
                    Notification(
                        branch_id=branch_id,
                        category="EXPIRY",
                        severity="WARNING",
                        title=f"Near-expiry alert: {prod_name}",
                        message=f"Batch {batch.batch_number} ({batch.remaining_quantity} units) expires on {batch.expiry_date}.",
                        reference_type="inventory_batch",
                        reference_id=str(batch.id),
                    )
                )

        if isolated_count > 0 or near_count > 0:
            self.audit.create(
                branch_id=branch_id,
                user_id=actor_id,
                action="BATCH_EXPIRY_PROCESSED",
                entity_type="inventory_batch",
                new_values={
                    "expired_batches_isolated": isolated_count,
                    "total_units_isolated": str(isolated_units),
                    "near_expiry_batches_flagged": near_count,
                },
            )
        self.db.commit()
        return ExpiryProcessingSummaryOut(
            branch_id=branch_id,
            expired_batches_isolated=isolated_count,
            total_units_isolated=isolated_units,
            near_expiry_batches_flagged=near_count,
        )
