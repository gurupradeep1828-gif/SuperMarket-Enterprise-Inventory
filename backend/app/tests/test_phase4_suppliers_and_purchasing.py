"""Phase 4 tests: Branch suppliers, purchase orders, partial/full receipts, rejections, and purchase returns."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import login_and_get_headers


def test_supplier_po_partial_receipt_and_purchase_return(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    b1, b2 = branches[0]["id"], branches[1]["id"]

    client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "pomgr1@freshmart.com",
            "full_name": "PO Manager 1",
            "password": "ManagerPass!2026",
            "role_name": "BRANCH_MANAGER",
            "branch_ids": [b1],
        },
    )
    m1_headers, _ = login_and_get_headers(client, "pomgr1@freshmart.com", "ManagerPass!2026")

    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Organic Curd 500g",
            "sku": "CURD-500",
            "unit_of_measure": "PACK",
            "purchase_price": "32.00",
            "selling_price": "45.00",
            "is_expiry_tracked": True,
        },
    ).json()

    sup = client.post(
        f"/api/v1/branches/{b1}/suppliers",
        headers=m1_headers,
        json={
            "supplier_code": "SUP-DAIRY-01",
            "name": "Sahyadri Dairy Co",
            "gstin": "27AABCS1429B1Z5",
            "payment_terms": "Net 15",
        },
    )
    assert sup.status_code == 201
    sup_id = sup.json()["id"]

    # Branch 1 manager cannot read Branch 2 suppliers
    assert client.get(f"/api/v1/branches/{b2}/suppliers", headers=m1_headers).status_code == 403

    # Create PO for 100 packs
    po_resp = client.post(
        f"/api/v1/branches/{b1}/purchase-orders",
        headers=m1_headers,
        json={
            "supplier_id": sup_id,
            "items": [
                {
                    "branch_product_id": prod["id"],
                    "ordered_quantity": "100",
                    "unit_purchase_price": "31.50",
                    "tax_rate": "5.00",
                }
            ],
        },
    )
    assert po_resp.status_code == 201
    po = po_resp.json()
    po_item_id = po["items"][0]["id"]
    assert po["total_amount"] == "3307.50"

    # Cannot receive against DRAFT PO
    exp_date = (date.today() + timedelta(days=14)).isoformat()
    draft_recv = client.post(
        f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/receive",
        headers=m1_headers,
        json={
            "items": [
                {
                    "purchase_order_item_id": po_item_id,
                    "accepted_quantity": "50",
                    "batch_number": "B-001",
                    "expiry_date": exp_date,
                }
            ]
        },
    )
    assert draft_recv.status_code == 422

    # Approve PO
    app_resp = client.post(f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/approve", headers=m1_headers)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"

    # Partial receipt: 60 accepted, 5 rejected (damaged packaging)
    grn1 = client.post(
        f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/receive",
        headers=m1_headers,
        json={
            "notes": "First truck delivery",
            "items": [
                {
                    "purchase_order_item_id": po_item_id,
                    "accepted_quantity": "60",
                    "rejected_quantity": "5",
                    "rejection_reason": "Leaking tubs",
                    "batch_number": "BATCH-CURD-A",
                    "expiry_date": exp_date,
                }
            ],
        },
    )
    assert grn1.status_code == 201

    po_after_1 = [p for p in client.get(f"/api/v1/branches/{b1}/purchase-orders", headers=m1_headers).json() if p["id"] == po["id"]][0]
    assert po_after_1["status"] == "PARTIALLY_RECEIVED"

    inv_after_1 = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_after_1["available_quantity"]) == Decimal("60")

    # Over-receiving (> remaining 40) must fail
    over_recv = client.post(
        f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/receive",
        headers=m1_headers,
        json={
            "items": [
                {
                    "purchase_order_item_id": po_item_id,
                    "accepted_quantity": "45",
                    "batch_number": "BATCH-CURD-B",
                    "expiry_date": exp_date,
                }
            ]
        },
    )
    assert over_recv.status_code == 422

    # Receive remaining 40 -> PO becomes RECEIVED, available=100
    grn2 = client.post(
        f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/receive",
        headers=m1_headers,
        json={
            "items": [
                {
                    "purchase_order_item_id": po_item_id,
                    "accepted_quantity": "40",
                    "batch_number": "BATCH-CURD-B",
                    "expiry_date": exp_date,
                }
            ]
        },
    )
    assert grn2.status_code == 201
    po_after_2 = [p for p in client.get(f"/api/v1/branches/{b1}/purchase-orders", headers=m1_headers).json() if p["id"] == po["id"]][0]
    assert po_after_2["status"] == "RECEIVED"

    # Purchase return of 10 packs -> available=90
    pret = client.post(
        f"/api/v1/branches/{b1}/purchase-returns",
        headers=m1_headers,
        json={
            "supplier_id": sup_id,
            "purchase_order_id": po["id"],
            "reason": "Near-expiry batch return agreement",
            "items": [{"branch_product_id": prod["id"], "quantity": "10", "unit_cost": "31.50"}],
        },
    )
    assert pret.status_code == 201
    inv_after_ret = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_after_ret["available_quantity"]) == Decimal("90")
