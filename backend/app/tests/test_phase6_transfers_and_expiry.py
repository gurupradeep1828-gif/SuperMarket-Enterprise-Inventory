"""Phase 6 tests: Inter-branch stock transfers, unit conversions, reservations, FEFO, and expiry isolation."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import login_and_get_headers


def test_stock_transfer_workflow_with_unit_conversion_and_cancellation(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    b1, b2 = branches[0]["id"], branches[1]["id"]

    for idx, bid in enumerate((b1, b2), start=1):
        client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "email": f"trfmgr{idx}@freshmart.com",
                "full_name": f"Transfer Mgr {idx}",
                "password": "ManagerPass!2026",
                "role_name": "BRANCH_MANAGER",
                "branch_ids": [bid],
            },
        )
    m1_headers, _ = login_and_get_headers(client, "trfmgr1@freshmart.com", "ManagerPass!2026")
    m2_headers, _ = login_and_get_headers(client, "trfmgr2@freshmart.com", "ManagerPass!2026")

    p1 = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Almonds Bulk",
            "sku": "ALM-KG",
            "unit_of_measure": "KG",
            "purchase_price": "700.00",
            "selling_price": "900.00",
        },
    ).json()
    p2 = client.post(
        f"/api/v1/branches/{b2}/products",
        headers=m2_headers,
        json={
            "product_name": "Almonds Retail Pack",
            "sku": "ALM-GM",
            "unit_of_measure": "GRAM",
            "purchase_price": "0.75",
            "selling_price": "1.00",
        },
    ).json()

    # Seed 20 KG in Branch 1
    client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": p1["id"],
            "adjustment_type": "OPENING_STOCK",
            "quantity_delta": "20",
            "reason": "Opening bulk almonds",
        },
    )

    # Transfer fails without equivalence mapping
    no_eq = client.post(
        "/api/v1/transfers",
        headers=m2_headers,
        json={
            "source_branch_id": b1,
            "destination_branch_id": b2,
            "items": [
                {
                    "source_branch_product_id": p1["id"],
                    "destination_branch_product_id": p2["id"],
                    "requested_quantity": "5",
                }
            ],
        },
    )
    assert no_eq.status_code == 422

    # Create equivalence: 1 KG -> 1000 GRAM
    client.post(
        "/api/v1/product-equivalences",
        headers=admin_headers,
        json={
            "common_product_code": "COM-ALMOND",
            "source_branch_product_id": p1["id"],
            "target_branch_product_id": p2["id"],
            "conversion_factor": "1000",
        },
    )

    # Branch 2 requests 5 KG
    trf = client.post(
        "/api/v1/transfers",
        headers=m2_headers,
        json={
            "source_branch_id": b1,
            "destination_branch_id": b2,
            "items": [
                {
                    "source_branch_product_id": p1["id"],
                    "destination_branch_product_id": p2["id"],
                    "requested_quantity": "5",
                }
            ],
        },
    )
    assert trf.status_code == 201
    trf_data = trf.json()
    trf_id = trf_data["id"]
    trf_item_id = trf_data["items"][0]["id"]

    # Branch 2 cannot approve its own incoming request from Branch 1
    assert client.post(f"/api/v1/transfers/{trf_id}/approve", headers=m2_headers).status_code == 403

    # Branch 1 approves -> reserves 5 KG; Branch 2 still has 0
    app_resp = client.post(f"/api/v1/transfers/{trf_id}/approve", headers=m1_headers)
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"

    inv_b1_res = client.get(f"/api/v1/branches/{b1}/inventory/{p1['id']}", headers=m1_headers).json()
    assert Decimal(inv_b1_res["available_quantity"]) == Decimal("15")
    assert Decimal(inv_b1_res["reserved_quantity"]) == Decimal("5")

    inv_b2_pre = client.get(f"/api/v1/branches/{b2}/inventory/{p2['id']}", headers=m2_headers).json()
    assert Decimal(inv_b2_pre["available_quantity"]) == Decimal("0")

    # Branch 1 dispatches -> IN_TRANSIT, reserved=0, Branch 2 still 0
    disp_resp = client.post(f"/api/v1/transfers/{trf_id}/dispatch", headers=m1_headers)
    assert disp_resp.status_code == 200
    assert disp_resp.json()["status"] == "IN_TRANSIT"

    inv_b1_disp = client.get(f"/api/v1/branches/{b1}/inventory/{p1['id']}", headers=m1_headers).json()
    assert Decimal(inv_b1_disp["available_quantity"]) == Decimal("15")
    assert Decimal(inv_b1_disp["reserved_quantity"]) == Decimal("0")
    assert Decimal(
        client.get(f"/api/v1/branches/{b2}/inventory/{p2['id']}", headers=m2_headers).json()["available_quantity"]
    ) == Decimal("0")

    # Branch 2 receives 4.8 KG (= 4800 GRAM) with 0.2 KG discrepancy
    rcv_resp = client.post(
        f"/api/v1/transfers/{trf_id}/receive",
        headers=m2_headers,
        json={
            "notes": "Minor bag tear",
            "items": [
                {
                    "transfer_item_id": trf_item_id,
                    "received_quantity": "4.8",
                    "discrepancy_reason": "Spillage during transit",
                }
            ],
        },
    )
    assert rcv_resp.status_code == 200
    assert rcv_resp.json()["status"] == "PARTIALLY_RECEIVED"
    assert Decimal(rcv_resp.json()["items"][0]["discrepancy_quantity"]) == Decimal("0.2")

    inv_b2_post = client.get(f"/api/v1/branches/{b2}/inventory/{p2['id']}", headers=m2_headers).json()
    assert Decimal(inv_b2_post["available_quantity"]) == Decimal("4800")

    # Test cancellation after approval releases reservation
    trf2 = client.post(
        "/api/v1/transfers",
        headers=m2_headers,
        json={
            "source_branch_id": b1,
            "destination_branch_id": b2,
            "items": [
                {
                    "source_branch_product_id": p1["id"],
                    "destination_branch_product_id": p2["id"],
                    "requested_quantity": "3",
                }
            ],
        },
    ).json()
    client.post(f"/api/v1/transfers/{trf2['id']}/approve", headers=m1_headers)
    assert Decimal(
        client.get(f"/api/v1/branches/{b1}/inventory/{p1['id']}", headers=m1_headers).json()["available_quantity"]
    ) == Decimal("12")
    canc = client.post(f"/api/v1/transfers/{trf2['id']}/cancel", headers=m1_headers)
    assert canc.status_code == 200
    assert canc.json()["status"] == "CANCELLED"
    assert Decimal(
        client.get(f"/api/v1/branches/{b1}/inventory/{p1['id']}", headers=m1_headers).json()["available_quantity"]
    ) == Decimal("15")


def test_batch_fefo_and_expiry_isolation(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    b1 = branches[0]["id"]

    client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "expmgr1@freshmart.com",
            "full_name": "Expiry Mgr 1",
            "password": "ManagerPass!2026",
            "role_name": "BRANCH_MANAGER",
            "branch_ids": [b1],
        },
    )
    m1_headers, _ = login_and_get_headers(client, "expmgr1@freshmart.com", "ManagerPass!2026")

    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Greek Yogurt",
            "sku": "YOG-200",
            "unit_of_measure": "PACK",
            "purchase_price": "40.00",
            "selling_price": "60.00",
            "is_expiry_tracked": True,
        },
    ).json()

    sup = client.post(
        f"/api/v1/branches/{b1}/suppliers",
        headers=m1_headers,
        json={"supplier_code": "SUP-YOG", "name": "Dairy Fresh"},
    ).json()

    po = client.post(
        f"/api/v1/branches/{b1}/purchase-orders",
        headers=m1_headers,
        json={
            "supplier_id": sup["id"],
            "items": [{"branch_product_id": prod["id"], "ordered_quantity": "30", "unit_purchase_price": "40.00"}],
        },
    ).json()
    po_item_id = po["items"][0]["id"]
    client.post(f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/approve", headers=m1_headers)

    today = date.today()
    # Receive 3 batches: expired (-2d), near-expiry (+5d), fresh (+45d)
    for bnum, qty, exp in [
        ("BATCH-OLD", "10", (today - timedelta(days=2)).isoformat()),
        ("BATCH-NEAR", "10", (today + timedelta(days=5)).isoformat()),
        ("BATCH-FRESH", "10", (today + timedelta(days=45)).isoformat()),
    ]:
        resp = client.post(
            f"/api/v1/branches/{b1}/purchase-orders/{po['id']}/receive",
            headers=m1_headers,
            json={
                "items": [
                    {
                        "purchase_order_item_id": po_item_id,
                        "accepted_quantity": qty,
                        "batch_number": bnum,
                        "expiry_date": exp,
                    }
                ]
            },
        )
        assert resp.status_code == 201

    # FEFO excludes already-expired batch and puts BATCH-NEAR ahead of BATCH-FRESH
    fefo = client.get(f"/api/v1/branches/{b1}/batches/fefo/{prod['id']}", headers=m1_headers).json()
    assert [b["batch_number"] for b in fefo] == ["BATCH-NEAR", "BATCH-FRESH"]

    # Process expiries: isolates BATCH-OLD (10 units) and flags BATCH-NEAR
    proc = client.post(f"/api/v1/branches/{b1}/batches/process-expiries?near_expiry_days=15", headers=m1_headers)
    assert proc.status_code == 200
    summary = proc.json()
    assert summary["expired_batches_isolated"] == 1
    assert Decimal(summary["total_units_isolated"]) == Decimal("10")
    assert summary["near_expiry_batches_flagged"] == 1

    inv = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv["available_quantity"]) == Decimal("20")
    assert Decimal(inv["expired_quantity"]) == Decimal("10")
