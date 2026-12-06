"""Phase 3 tests: Inventory ledger, adjustments, negative stock guard, valuation, and reconciliation."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import login_and_get_headers


def test_inventory_ledger_adjustments_valuation_and_reconciliation(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    b1, b2 = branches[0]["id"], branches[1]["id"]

    client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "invmgr1@freshmart.com",
            "full_name": "Inv Manager 1",
            "password": "ManagerPass!2026",
            "role_name": "BRANCH_MANAGER",
            "branch_ids": [b1],
        },
    )
    m1_headers, _ = login_and_get_headers(client, "invmgr1@freshmart.com", "ManagerPass!2026")

    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Basmati Rice 5kg",
            "sku": "RICE-5KG",
            "unit_of_measure": "PACK",
            "purchase_price": "400.00",
            "selling_price": "520.00",
            "minimum_stock_level": "10",
        },
    ).json()

    # Initial zeroed inventory
    inv0 = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv0["available_quantity"]) == Decimal("0")
    assert inv0["is_out_of_stock"] is True

    # Negative stock blocked
    neg_resp = client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "STOCK_ADJUSTMENT",
            "quantity_delta": "-5",
            "reason": "Invalid negative stock test",
        },
    )
    assert neg_resp.status_code == 422

    # Opening stock +50
    open_resp = client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "OPENING_STOCK",
            "quantity_delta": "50",
            "reason": "Initial shelf count",
        },
    )
    assert open_resp.status_code == 201
    assert Decimal(open_resp.json()["resulting_quantity"]) == Decimal("50")

    # Mark 3 units damaged and 2 units expired -> available=45, damaged=3, expired=2
    dmg_resp = client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "DAMAGE",
            "quantity_delta": "3",
            "reason": "Torn bags during unloading",
        },
    )
    assert dmg_resp.status_code == 201
    exp_resp = client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "EXPIRY",
            "quantity_delta": "2",
            "reason": "Past shelf-life date",
        },
    )
    assert exp_resp.status_code == 201

    inv1 = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv1["available_quantity"]) == Decimal("45")
    assert Decimal(inv1["damaged_quantity"]) == Decimal("3")
    assert Decimal(inv1["expired_quantity"]) == Decimal("2")
    assert inv1["stock_cost_value"] == "18000.00"
    assert inv1["stock_retail_value"] == "23400.00"

    # Physical reconciliation: physical count is 42 -> variance -3
    recon = client.post(
        f"/api/v1/branches/{b1}/inventory/reconciliations",
        headers=m1_headers,
        json={
            "notes": "Weekly cycle count",
            "items": [
                {"branch_product_id": prod["id"], "counted_quantity": "42", "reason": "Shrinkage variance"},
            ],
        },
    )
    assert recon.status_code == 201
    recon_id = recon.json()["id"]
    assert Decimal(recon.json()["items"][0]["variance_quantity"]) == Decimal("-3")

    approved = client.post(
        f"/api/v1/branches/{b1}/inventory/reconciliations/{recon_id}/approve",
        headers=m1_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    inv2 = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv2["available_quantity"]) == Decimal("42")

    # Immutable movement ledger contains all 4 movements
    mvs = client.get(f"/api/v1/branches/{b1}/inventory/movements", headers=m1_headers).json()
    assert mvs["total"] == 4

    # Stock ageing and branch valuation
    ageing = client.get(f"/api/v1/branches/{b1}/inventory/ageing", headers=m1_headers)
    assert ageing.status_code == 200
    assert ageing.json()[0]["ageing_bucket"] == "0-30_DAYS"

    val = client.get(f"/api/v1/branches/{b1}/inventory/valuation", headers=m1_headers).json()
    assert val["total_cost_value"] == "16800.00"

    # Branch isolation & Super Admin consolidated valuation
    assert client.get(f"/api/v1/branches/{b2}/inventory", headers=m1_headers).status_code == 403
    assert client.get("/api/v1/inventory/consolidated-valuation", headers=m1_headers).status_code == 403
    cons = client.get("/api/v1/inventory/consolidated-valuation", headers=admin_headers)
    assert cons.status_code == 200
    assert cons.json()["total_cost_value"] == "16800.00"
