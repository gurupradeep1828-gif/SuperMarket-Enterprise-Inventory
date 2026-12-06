"""ORM model exports for Alembic metadata discovery."""

from app.models.audit import AuditLog
from app.models.batch import InventoryBatch
from app.models.billing import (
    BillingEvent,
    BillingIntegration,
    ExternalProductMapping,
    OutboxEvent,
    SalesTransaction,
    SalesTransactionItem,
)
from app.models.branch import Branch
from app.models.catalog import (
    BranchPrice,
    BranchProduct,
    Category,
    PriceHistory,
    ProductEquivalence,
    ProductIdentifier,
)
from app.models.inventory import (
    BranchInventory,
    InventoryMovement,
    InventoryReconciliation,
    InventoryReconciliationItem,
)
from app.models.notification import Notification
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
from app.models.rbac import Permission, Role, RolePermission, UserBranchAssignment
from app.models.session import LoginHistory, UserSession
from app.models.transfer import StockTransfer, StockTransferItem
from app.models.user import User

__all__ = [
    "AuditLog",
    "BillingEvent",
    "BillingIntegration",
    "Branch",
    "BranchInventory",
    "BranchPrice",
    "BranchProduct",
    "Category",
    "ExternalProductMapping",
    "GoodsReceipt",
    "GoodsReceiptItem",
    "InventoryBatch",
    "InventoryMovement",
    "InventoryReconciliation",
    "InventoryReconciliationItem",
    "LoginHistory",
    "Notification",
    "OutboxEvent",
    "Permission",
    "PriceHistory",
    "ProductEquivalence",
    "ProductIdentifier",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "PurchaseReturn",
    "PurchaseReturnItem",
    "Role",
    "RolePermission",
    "SalesTransaction",
    "SalesTransactionItem",
    "StockTransfer",
    "StockTransferItem",
    "Supplier",
    "SupplierProduct",
    "User",
    "UserBranchAssignment",
    "UserSession",
]
