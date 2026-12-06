"""Real-time database reporting and dashboard analytics service (zero fabricated metrics)."""

from collections import defaultdict
from datetime import UTC, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.base import utc_now
from app.models.batch import InventoryBatch
from app.models.billing import BillingIntegration, SalesTransaction, SalesTransactionItem
from app.models.branch import Branch
from app.models.catalog import BranchProduct, Category
from app.models.inventory import BranchInventory
from app.models.purchasing import PurchaseOrder
from app.models.transfer import StockTransfer
from app.schemas.reports import (
    BranchDashboardOut,
    BranchSummaryOut,
    CategoryStockPoint,
    ProductVelocityPoint,
    SalesSeriesPoint,
    SuperAdminDashboardOut,
)

TWO_DP = Decimal("0.01")


class ReportsService:
    """Computes branch and consolidated dashboards strictly from actual PostgreSQL/DB records."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_branch_summary(self, branch: Branch) -> BranchSummaryOut:
        now = utc_now()
        since_30d = now - timedelta(days=30)
        expiry_cutoff = now.date() + timedelta(days=15)

        rows = self.db.execute(
            select(BranchInventory, BranchProduct)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .where(BranchInventory.branch_id == branch.id, BranchProduct.deleted_at.is_(None))
        ).all()

        active_products = sum(1 for _, p in rows if p.is_active)
        cost_val = Decimal("0")
        retail_val = Decimal("0")
        low_count = 0
        oos_count = 0
        for inv, p in rows:
            cost_val += inv.available_quantity * p.purchase_price
            retail_val += inv.available_quantity * p.selling_price
            if inv.available_quantity <= Decimal("0"):
                oos_count += 1
                low_count += 1
            elif p.minimum_stock_level > Decimal("0") and inv.available_quantity <= p.minimum_stock_level:
                low_count += 1

        expiring_count = self.db.scalar(
            select(func.count(InventoryBatch.id)).where(
                InventoryBatch.branch_id == branch.id,
                InventoryBatch.remaining_quantity > 0,
                InventoryBatch.expiry_date.is_not(None),
                InventoryBatch.expiry_date <= expiry_cutoff,
            )
        ) or 0

        pending_in = self.db.scalar(
            select(func.count(StockTransfer.id)).where(
                StockTransfer.destination_branch_id == branch.id,
                StockTransfer.status.in_(("REQUESTED", "APPROVED", "DISPATCHED", "IN_TRANSIT")),
            )
        ) or 0
        pending_out = self.db.scalar(
            select(func.count(StockTransfer.id)).where(
                StockTransfer.source_branch_id == branch.id,
                StockTransfer.status.in_(("REQUESTED", "APPROVED", "DISPATCHED", "IN_TRANSIT")),
            )
        ) or 0
        open_pos = self.db.scalar(
            select(func.count(PurchaseOrder.id)).where(
                PurchaseOrder.branch_id == branch.id,
                PurchaseOrder.status.in_(("DRAFT", "APPROVED", "PARTIALLY_RECEIVED")),
            )
        ) or 0

        sales_30d = self.db.scalar(
            select(func.coalesce(func.sum(SalesTransaction.total), 0)).where(
                SalesTransaction.branch_id == branch.id,
                SalesTransaction.status.in_(("COMPLETED", "PARTIALLY_RETURNED")),
                SalesTransaction.transaction_date >= since_30d,
            )
        ) or Decimal("0.00")

        purchases_30d = self.db.scalar(
            select(func.coalesce(func.sum(PurchaseOrder.total_amount), 0)).where(
                PurchaseOrder.branch_id == branch.id,
                PurchaseOrder.status.in_(("APPROVED", "PARTIALLY_RECEIVED", "RECEIVED")),
                PurchaseOrder.order_date >= since_30d.date(),
            )
        ) or Decimal("0.00")

        integ = self.db.scalar(
            select(BillingIntegration).where(BillingIntegration.branch_id == branch.id)
        )
        integ_status = integ.status if integ else "NOT_CONFIGURED"
        last_sync = integ.last_successful_sync if integ else None
        sync_delayed = False
        if integ is None or integ.status == "ERROR":
            sync_delayed = True
        elif last_sync is not None:
            sync_utc = last_sync if last_sync.tzinfo else last_sync.replace(tzinfo=UTC)
            if (now - sync_utc).total_seconds() > max(integ.polling_interval_seconds * 2, 3600):
                sync_delayed = True

        return BranchSummaryOut(
            branch_id=branch.id,
            branch_code=branch.code,
            branch_name=branch.name,
            active_products=active_products,
            stock_cost_value=cost_val.quantize(TWO_DP, rounding=ROUND_HALF_UP),
            stock_retail_value=retail_val.quantize(TWO_DP, rounding=ROUND_HALF_UP),
            low_stock_count=low_count,
            out_of_stock_count=oos_count,
            expiring_soon_count=int(expiring_count),
            pending_transfers_in=int(pending_in),
            pending_transfers_out=int(pending_out),
            open_purchase_orders=int(open_pos),
            sales_revenue_30d=Decimal(sales_30d).quantize(TWO_DP, rounding=ROUND_HALF_UP),
            purchase_spend_30d=Decimal(purchases_30d).quantize(TWO_DP, rounding=ROUND_HALF_UP),
            integration_status=integ_status,
            last_successful_sync=last_sync,
            sync_delayed=sync_delayed,
        )

    def get_super_admin_dashboard(self) -> SuperAdminDashboardOut:
        branches = list(self.db.scalars(select(Branch).order_by(Branch.code.asc())).all())
        summaries = [self.get_branch_summary(b) for b in branches]
        pending_transfers = self.db.scalar(
            select(func.count(StockTransfer.id)).where(
                StockTransfer.status.in_(("REQUESTED", "APPROVED", "DISPATCHED", "IN_TRANSIT"))
            )
        ) or 0
        return SuperAdminDashboardOut(
            branches=summaries,
            total_active_products=sum(s.active_products for s in summaries),
            consolidated_cost_value=sum((s.stock_cost_value for s in summaries), Decimal("0.00")),
            consolidated_retail_value=sum((s.stock_retail_value for s in summaries), Decimal("0.00")),
            total_sales_30d=sum((s.sales_revenue_30d for s in summaries), Decimal("0.00")),
            total_purchases_30d=sum((s.purchase_spend_30d for s in summaries), Decimal("0.00")),
            total_low_stock_alerts=sum(s.low_stock_count for s in summaries),
            total_expiring_alerts=sum(s.expiring_soon_count for s in summaries),
            pending_transfers_count=int(pending_transfers),
            unhealthy_integrations_count=sum(1 for s in summaries if s.integration_status == "ERROR"),
        )

    def get_branch_dashboard(self, branch: Branch) -> BranchDashboardOut:
        summary = self.get_branch_summary(branch)
        now = utc_now()
        since_30d = now - timedelta(days=30)
        since_12m = now - timedelta(days=365)

        txs = list(
            self.db.scalars(
                select(SalesTransaction).where(
                    SalesTransaction.branch_id == branch.id,
                    SalesTransaction.status.in_(("COMPLETED", "PARTIALLY_RETURNED")),
                    SalesTransaction.transaction_date >= since_12m,
                )
            ).all()
        )
        daily_map: dict[str, tuple[Decimal, int]] = defaultdict(lambda: (Decimal("0.00"), 0))
        monthly_map: dict[str, tuple[Decimal, int]] = defaultdict(lambda: (Decimal("0.00"), 0))
        for tx in txs:
            tx_dt = tx.transaction_date if tx.transaction_date.tzinfo else tx.transaction_date.replace(tzinfo=UTC)
            m_key = tx_dt.strftime("%Y-%m")
            rev_m, cnt_m = monthly_map[m_key]
            monthly_map[m_key] = (rev_m + tx.total, cnt_m + 1)
            if tx_dt >= since_30d:
                d_key = tx_dt.strftime("%Y-%m-%d")
                rev_d, cnt_d = daily_map[d_key]
                daily_map[d_key] = (rev_d + tx.total, cnt_d + 1)

        daily_sales = [
            SalesSeriesPoint(period=k, revenue=v[0].quantize(TWO_DP), transactions=v[1])
            for k, v in sorted(daily_map.items())
        ]
        monthly_sales = [
            SalesSeriesPoint(period=k, revenue=v[0].quantize(TWO_DP), transactions=v[1])
            for k, v in sorted(monthly_map.items())
        ]

        # Category stock breakdown
        cat_rows = self.db.execute(
            select(BranchInventory, BranchProduct, Category.name)
            .join(BranchProduct, BranchProduct.id == BranchInventory.branch_product_id)
            .outerjoin(Category, Category.id == BranchProduct.category_id)
            .where(BranchInventory.branch_id == branch.id, BranchProduct.deleted_at.is_(None))
        ).all()
        cat_agg: dict[str, tuple[Decimal, Decimal]] = defaultdict(lambda: (Decimal("0"), Decimal("0.00")))
        for inv, prod, cat_name in cat_rows:
            label = cat_name or "Uncategorized"
            u, cv = cat_agg[label]
            cat_agg[label] = (u + inv.available_quantity, cv + (inv.available_quantity * prod.purchase_price))

        category_stock = [
            CategoryStockPoint(
                category_name=k,
                units=v[0].quantize(Decimal("0.0001")),
                cost_value=v[1].quantize(TWO_DP, rounding=ROUND_HALF_UP),
            )
            for k, v in sorted(cat_agg.items(), key=lambda x: x[1][1], reverse=True)
        ]

        # Product velocity (30d)
        sold_rows = self.db.execute(
            select(
                SalesTransactionItem.branch_product_id,
                func.coalesce(func.sum(SalesTransactionItem.quantity - SalesTransactionItem.returned_quantity), 0),
                func.coalesce(func.sum(SalesTransactionItem.final_amount), 0),
            )
            .join(SalesTransaction, SalesTransaction.id == SalesTransactionItem.sales_transaction_id)
            .where(
                SalesTransaction.branch_id == branch.id,
                SalesTransaction.original_sales_transaction_id.is_(None),
                SalesTransaction.status.in_(("COMPLETED", "PARTIALLY_RETURNED")),
                SalesTransaction.transaction_date >= since_30d,
            )
            .group_by(SalesTransactionItem.branch_product_id)
        ).all()
        sold_map = {row[0]: (Decimal(row[1]), Decimal(row[2])) for row in sold_rows}

        velocities: list[ProductVelocityPoint] = []
        for inv, prod, _ in cat_rows:
            units, rev = sold_map.get(prod.id, (Decimal("0"), Decimal("0.00")))
            velocities.append(
                ProductVelocityPoint(
                    branch_product_id=prod.id,
                    sku=prod.sku,
                    product_name=prod.product_name,
                    units_sold_30d=units,
                    revenue_30d=rev.quantize(TWO_DP),
                    available_quantity=inv.available_quantity,
                )
            )
        fast = sorted(velocities, key=lambda x: x.units_sold_30d, reverse=True)[:10]
        slow = sorted(velocities, key=lambda x: x.units_sold_30d)[:10]

        return BranchDashboardOut(
            summary=summary,
            daily_sales=daily_sales,
            monthly_sales=monthly_sales,
            category_stock=category_stock,
            fast_moving_products=fast,
            slow_moving_products=slow,
        )
