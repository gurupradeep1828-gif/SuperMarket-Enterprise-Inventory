"""Seed local preview SQLite database with 4 branches, Super Admin, and 4 branch managers."""

import os
from decimal import Decimal

if not os.path.exists(os.path.join(os.path.dirname(__file__), ".env")):
    os.environ.setdefault("DATABASE_URL", "sqlite:///D:/SuperMarket_inventory/backend/local_preview.db")

from sqlalchemy import select

from app.core.security import hash_password
from app.database.base import Base
from app.database.init_db import assign_manager_to_branch, seed_demo_branches_and_admin
from app.database.session import SessionLocal, engine
from app.models.catalog import BranchProduct
from app.models.rbac import Role
from app.models.user import User
from app.schemas.catalog import BranchProductCreate
from app.schemas.inventory import StockAdjustmentRequest
from app.services.catalog_service import CatalogService
from app.services.inventory_service import InventoryService


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        branches, admin = seed_demo_branches_and_admin(db)
        mgr_role = db.scalar(select(Role).where(Role.name == "BRANCH_MANAGER"))
        assert mgr_role is not None

        catalog_svc = CatalogService(db)
        inv_svc = InventoryService(db)

        sample_items = [
            ("Fresh Milk 1L", "MILK-1L", "LITER", "52.00", "65.00", "40"),
            ("Basmati Rice 5kg", "RICE-5KG", "PACK", "380.00", "490.00", "25"),
            ("Sunflower Oil 1L", "OIL-1L", "LITER", "115.00", "145.00", "30"),
        ]

        for idx, branch in enumerate(branches, start=1):
            email = f"mgr{idx}@freshmart.com"
            mgr = db.scalar(select(User).where(User.email == email))
            if mgr is None:
                mgr = User(
                    email=email,
                    full_name=f"Branch {idx} Manager",
                    password_hash=hash_password("ManagerPass!2026"),
                    role_id=mgr_role.id,
                    is_active=True,
                )
                db.add(mgr)
                db.flush()
                assign_manager_to_branch(db, user=mgr, branch=branch)
                db.commit()

            # Seed sample branch-independent products if branch has none yet
            existing_prod = db.scalar(select(BranchProduct).where(BranchProduct.branch_id == branch.id))
            if existing_prod is None:
                for p_name, sku_base, uom, p_cost, s_price, qty in sample_items:
                    # Vary selling price slightly per branch to demonstrate independent pricing
                    adj_sell = str(Decimal(s_price) + Decimal(idx * 2))
                    prod = catalog_svc.create_product(
                        branch.id,
                        BranchProductCreate(
                            product_name=p_name,
                            sku=f"{sku_base}-B{idx}",
                            unit_of_measure=uom,  # type: ignore[arg-type]
                            purchase_price=Decimal(p_cost),
                            selling_price=Decimal(adj_sell),
                            tax_rate=Decimal("5.00"),
                            minimum_stock_level=Decimal("10"),
                            reorder_quantity=Decimal("25"),
                        ),
                        actor_id=admin.id,
                    )
                    inv_svc.adjust_stock(
                        branch.id,
                        StockAdjustmentRequest(
                            branch_product_id=prod.id,
                            adjustment_type="OPENING_STOCK",
                            quantity_delta=Decimal(qty),
                            reason="Local preview seed stock",
                        ),
                        actor_id=admin.id,
                    )
        print("Local preview database seeded successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
