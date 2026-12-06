"""Pydantic schemas for real-DB dashboards, sales/inventory reports, notifications, and advisory intelligence."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel


class BranchSummaryOut(BaseModel):
    branch_id: uuid.UUID
    branch_code: str
    branch_name: str
    active_products: int
    stock_cost_value: Decimal
    stock_retail_value: Decimal
    low_stock_count: int
    out_of_stock_count: int
    expiring_soon_count: int
    pending_transfers_in: int
    pending_transfers_out: int
    open_purchase_orders: int
    sales_revenue_30d: Decimal
    purchase_spend_30d: Decimal
    integration_status: str
    last_successful_sync: datetime | None
    sync_delayed: bool


class SuperAdminDashboardOut(BaseModel):
    branches: list[BranchSummaryOut]
    total_active_products: int
    consolidated_cost_value: Decimal
    consolidated_retail_value: Decimal
    total_sales_30d: Decimal
    total_purchases_30d: Decimal
    total_low_stock_alerts: int
    total_expiring_alerts: int
    pending_transfers_count: int
    unhealthy_integrations_count: int


class SalesSeriesPoint(BaseModel):
    period: str
    revenue: Decimal
    transactions: int


class CategoryStockPoint(BaseModel):
    category_name: str
    units: Decimal
    cost_value: Decimal


class ProductVelocityPoint(BaseModel):
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    units_sold_30d: Decimal
    revenue_30d: Decimal
    available_quantity: Decimal


class BranchDashboardOut(BaseModel):
    summary: BranchSummaryOut
    daily_sales: list[SalesSeriesPoint]
    monthly_sales: list[SalesSeriesPoint]
    category_stock: list[CategoryStockPoint]
    fast_moving_products: list[ProductVelocityPoint]
    slow_moving_products: list[ProductVelocityPoint]


class NotificationOut(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None
    user_id: uuid.UUID | None
    category: str
    severity: str
    title: str
    message: str
    reference_type: str | None
    reference_id: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ABCItemOut(BaseModel):
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    revenue_30d: Decimal
    revenue_share_pct: Decimal
    abc_class: Literal["A", "B", "C"]


class ReorderRecommendationOut(BaseModel):
    branch_product_id: uuid.UUID
    sku: str
    product_name: str
    available_quantity: Decimal
    minimum_stock_level: Decimal
    avg_daily_sales: Decimal
    projected_7d_demand: Decimal
    recommended_order_qty: Decimal
    reason: str


class UnusualAdjustmentAlertOut(BaseModel):
    movement_id: uuid.UUID
    branch_product_id: uuid.UUID
    movement_type: str
    quantity_change: Decimal
    reason: str | None
    created_at: datetime


class BranchIntelligenceOut(BaseModel):
    branch_id: uuid.UUID
    is_advisory: bool = True
    requires_user_approval: bool = True
    methodology_note: str
    abc_analysis: list[ABCItemOut]
    reorder_recommendations: list[ReorderRecommendationOut]
    unusual_adjustments: list[UnusualAdjustmentAlertOut]
