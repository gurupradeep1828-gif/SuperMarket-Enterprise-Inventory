"""Optional advisory inventory intelligence: ABC analysis, reorder guidance, and anomaly alerts."""

from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.billing import SalesTransaction, SalesTransactionItem
from app.models.catalog import BranchProduct
from app.models.inventory import BranchInventory, InventoryMovement
from app.schemas.reports import (
    ABCItemOut,
    BranchIntelligenceOut,
    ReorderRecommendationOut,
    UnusualAdjustmentAlertOut,
)

TWO_DP = Decimal("0.01")


class IntelligenceService:
    """Computes advisory-only recommendations from actual historical records (never auto-mutates stock)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_branch_intelligence(self, branch_id: uuid.UUID) -> BranchIntelligenceOut:
        since_30d = utc_now() - timedelta(days=30)

        rows = self.db.execute(
            select(BranchInventory, BranchProduct)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .where(BranchInventory.branch_id == branch_id, BranchProduct.deleted_at.is_(None), BranchProduct.is_active.is_(True))
        ).all()

        sold_rows = self.db.execute(
            select(
                SalesTransactionItem.branch_product_id,
                func.coalesce(func.sum(SalesTransactionItem.quantity - SalesTransactionItem.returned_quantity), 0),
                func.coalesce(func.sum(SalesTransactionItem.final_amount), 0),
            )
            .join(SalesTransaction, SalesTransaction.id == SalesTransactionItem.sales_transaction_id)
            .where(
                SalesTransaction.branch_id == branch_id,
                SalesTransaction.original_sales_transaction_id.is_(None),
                SalesTransaction.status.in_(("COMPLETED", "PARTIALLY_RETURNED")),
                SalesTransaction.transaction_date >= since_30d,
            )
            .group_by(SalesTransactionItem.branch_product_id)
        ).all()
        sold_map = {r[0]: (Decimal(r[1]), Decimal(r[2])) for r in sold_rows}

        # ABC Analysis by 30-day revenue contribution
        total_rev = sum((v[1] for v in sold_map.values()), Decimal("0.00"))
        prod_rev_list = sorted(
            [(prod, sold_map.get(prod.id, (Decimal("0"), Decimal("0.00")))[1]) for _, prod in rows],
            key=lambda x: x[1],
            reverse=True,
        )
        abc_items: list[ABCItemOut] = []
        cum_pct = Decimal("0")
        for prod, rev in prod_rev_list:
            share = ((rev / total_rev) * Decimal("100")).quantize(TWO_DP, rounding=ROUND_HALF_UP) if total_rev > 0 else Decimal("0.00")
            prev_cum = cum_pct
            cum_pct += share
            if rev == 0 or total_rev == 0:
                cls = "C"
            elif prev_cum < Decimal("80"):
                cls = "A"
            elif prev_cum < Decimal("95"):
                cls = "B"
            else:
                cls = "C"
            abc_items.append(
                ABCItemOut(
                    branch_product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.product_name,
                    revenue_30d=rev.quantize(TWO_DP),
                    revenue_share_pct=share,
                    abc_class=cls,  # type: ignore[arg-type]
                )
            )

        # Reorder recommendations (advisory only)
        reorders: list[ReorderRecommendationOut] = []
        for inv, prod in rows:
            units_30d = sold_map.get(prod.id, (Decimal("0"), Decimal("0")))[0]
            avg_daily = (units_30d / Decimal("30")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            proj_7d = (avg_daily * Decimal("7")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            need_reorder = inv.available_quantity <= prod.minimum_stock_level or (
                proj_7d > Decimal("0") and inv.available_quantity < proj_7d
            )
            if need_reorder:
                suggested = max(prod.reorder_quantity, proj_7d - inv.available_quantity, Decimal("1"))
                reason = (
                    f"Available ({inv.available_quantity}) below minimum ({prod.minimum_stock_level})"
                    if inv.available_quantity <= prod.minimum_stock_level
                    else f"Projected 7-day demand ({proj_7d}) exceeds available stock ({inv.available_quantity})"
                )
                reorders.append(
                    ReorderRecommendationOut(
                        branch_product_id=prod.id,
                        sku=prod.sku,
                        product_name=prod.product_name,
                        available_quantity=inv.available_quantity,
                        minimum_stock_level=prod.minimum_stock_level,
                        avg_daily_sales=avg_daily,
                        projected_7d_demand=proj_7d,
                        recommended_order_qty=suggested.quantize(TWO_DP),
                        reason=reason,
                    )
                )

        # Unusual adjustment alerts (large manual deductions/damages >= 10 units or >= 30% of prior stock)
        adj_mvs = list(
            self.db.scalars(
                select(InventoryMovement)
                .where(
                    InventoryMovement.branch_id == branch_id,
                    InventoryMovement.movement_type.in_(("STOCK_ADJUSTMENT", "DAMAGE", "EXPIRY")),
                    InventoryMovement.created_at >= since_30d,
                )
                .order_by(desc(InventoryMovement.created_at))
                .limit(100)
            ).all()
        )
        unusual: list[UnusualAdjustmentAlertOut] = []
        for mv in adj_mvs:
            mag = abs(mv.quantity_change)
            pct_threshold = mv.previous_quantity > 0 and (mag / mv.previous_quantity) >= Decimal("0.30")
            if mag >= Decimal("10") or pct_threshold:
                unusual.append(
                    UnusualAdjustmentAlertOut(
                        movement_id=mv.id,
                        branch_product_id=mv.branch_product_id,
                        movement_type=mv.movement_type,
                        quantity_change=mv.quantity_change,
                        reason=mv.reason,
                        created_at=mv.created_at,
                    )
                )

        return BranchIntelligenceOut(
            branch_id=branch_id,
            methodology_note="Calculated strictly from recorded 30-day sales transactions, inventory levels, and movement ledger entries. Advisory only.",
            abc_analysis=abc_items,
            reorder_recommendations=reorders,
            unusual_adjustments=unusual,
        )
