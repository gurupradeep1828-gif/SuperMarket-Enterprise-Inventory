"""Tests for 4-branch realistic simulation, concurrent billing webhooks, dashboards, notifications, and intelligence."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
import json

from fastapi.testclient import TestClient

from app.integrations.base import compute_hmac_signature
from app.tests.conftest import login_and_get_headers


def test_four_branch_simulation_dashboards_and_intelligence(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    assert len(branches) == 4

    mgr_headers_list: list[dict[str, str]] = []
    products: list[dict] = []
    integrations: list[dict] = []
    secret = "branch-webhook-secret-2026"

    for idx, br in enumerate(branches, start=1):
        bid = br["id"]
        client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "email": f"simmgr{idx}@freshmart.com",
                "full_name": f"Sim Manager {idx}",
                "password": "ManagerPass!2026",
                "role_name": "BRANCH_MANAGER",
                "branch_ids": [bid],
            },
        )
        m_headers, _ = login_and_get_headers(client, f"simmgr{idx}@freshmart.com", "ManagerPass!2026")
        mgr_headers_list.append(m_headers)

        # Each branch creates its own catalog item with branch-specific price
        prod = client.post(
            f"/api/v1/branches/{bid}/products",
            headers=m_headers,
            json={
                "product_name": f"Branch {idx} Coffee 250g",
                "sku": f"COF-B{idx}",
                "unit_of_measure": "PACK",
                "purchase_price": str(100 + idx * 10),
                "selling_price": str(150 + idx * 15),
                "minimum_stock_level": "15",
                "reorder_quantity": "30",
            },
        ).json()
        products.append(prod)

        # Seed 40 units opening stock
        client.post(
            f"/api/v1/branches/{bid}/inventory/adjustments",
            headers=m_headers,
            json={
                "branch_product_id": prod["id"],
                "adjustment_type": "OPENING_STOCK",
                "quantity_delta": "40",
                "reason": "Opening inventory",
            },
        )

        # Configure per-branch billing integration & map product
        integ = client.post(
            f"/api/v1/branches/{bid}/integrations",
            headers=m_headers,
            json={
                "provider_name": f"BranchPOS-{idx}",
                "api_base_url": f"https://pos-b{idx}.example.com/api",
                "webhook_secret": secret,
            },
        ).json()
        integrations.append(integ)
        client.post(
            f"/api/v1/integrations/{integ['id']}/mappings",
            headers=m_headers,
            json={"external_product_id": f"EXT-COF-{idx}", "branch_product_id": prod["id"]},
        )

        # Fire a sale of 28 units (leaves 12 <= minimum 15 -> triggers low-stock alert & reorder recommendation)
        sale = {
            "external_event_id": f"SIM-EVT-{idx}",
            "idempotency_key": f"SIM-IDEMP-{idx}",
            "event_type": "SALE",
            "external_transaction_id": f"SIM-BILL-{idx}",
            "transaction_date": datetime.now(UTC).isoformat(),
            "bill_status": "PAID",
            "subtotal": str((150 + idx * 15) * 28),
            "total": str((150 + idx * 15) * 28),
            "items": [
                {
                    "external_product_id": f"EXT-COF-{idx}",
                    "quantity": "28",
                    "unit_price": str(150 + idx * 15),
                    "final_amount": str((150 + idx * 15) * 28),
                }
            ],
        }
        raw = json.dumps(sale).encode("utf-8")
        ts = str(int(datetime.now(UTC).timestamp()))
        sig = compute_hmac_signature(timestamp=ts, raw_body=raw, secret=secret)
        w_resp = client.post(
            f"/api/v1/integrations/{integ['id']}/webhooks/sales",
            content=raw,
            headers={"Content-Type": "application/json", "X-Webhook-Timestamp": ts, "X-Webhook-Signature": sig},
        )
        assert w_resp.status_code == 200

    # Super Admin consolidated dashboard aggregates actual DB values across all 4 branches
    sa_dash = client.get("/api/v1/reports/super-admin-dashboard", headers=admin_headers)
    assert sa_dash.status_code == 200
    sa_data = sa_dash.json()
    assert len(sa_data["branches"]) == 4
    assert sa_data["total_active_products"] == 4
    assert sa_data["total_low_stock_alerts"] == 4
    expected_cost = sum(Decimal(12 * (100 + i * 10)) for i in range(1, 5))
    assert Decimal(sa_data["consolidated_cost_value"]) == expected_cost

    # Branch 1 dashboard & intelligence
    b1_id = branches[0]["id"]
    b1_dash = client.get(f"/api/v1/reports/branches/{b1_id}/dashboard", headers=mgr_headers_list[0])
    assert b1_dash.status_code == 200
    assert len(b1_dash.json()["daily_sales"]) == 1

    intel = client.get(f"/api/v1/reports/branches/{b1_id}/intelligence", headers=mgr_headers_list[0])
    assert intel.status_code == 200
    intel_data = intel.json()
    assert intel_data["is_advisory"] is True
    assert intel_data["requires_user_approval"] is True
    assert len(intel_data["reorder_recommendations"]) == 1
    assert intel_data["abc_analysis"][0]["abc_class"] == "A"

    # Notifications exist for low stock and can be marked read
    notifs = client.get("/api/v1/notifications?unread_only=true", headers=mgr_headers_list[0]).json()
    assert len(notifs) >= 1
    read_resp = client.post(f"/api/v1/notifications/{notifs[0]['id']}/read", headers=mgr_headers_list[0])
    assert read_resp.status_code == 200


def test_concurrent_billing_webhooks_preserve_stock_integrity(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    b1 = client.get("/api/v1/branches", headers=admin_headers).json()[0]["id"]

    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=admin_headers,
        json={
            "product_name": "Concurrency Water 1L",
            "sku": "WAT-1L",
            "unit_of_measure": "PCS",
            "purchase_price": "10.00",
            "selling_price": "20.00",
        },
    ).json()
    client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=admin_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "OPENING_STOCK",
            "quantity_delta": "100",
            "reason": "Concurrency seed",
        },
    )

    secret = "concurrency-secret-2026"
    integ = client.post(
        f"/api/v1/branches/{b1}/integrations",
        headers=admin_headers,
        json={
            "provider_name": "ConcurrentPOS",
            "api_base_url": "https://pos.example.com",
            "webhook_secret": secret,
        },
    ).json()
    client.post(
        f"/api/v1/integrations/{integ['id']}/mappings",
        headers=admin_headers,
        json={"external_product_id": "EXT-WAT", "branch_product_id": prod["id"]},
    )

    def send_bill(i: int, idemp_suffix: str) -> int:
        payload = {
            "external_event_id": f"CEVT-{i}-{idemp_suffix}",
            "idempotency_key": f"CIDEMP-{idemp_suffix}",
            "event_type": "SALE",
            "external_transaction_id": f"CBILL-{idemp_suffix}",
            "transaction_date": datetime.now(UTC).isoformat(),
            "bill_status": "PAID",
            "subtotal": "40.00",
            "total": "40.00",
            "items": [
                {
                    "external_product_id": "EXT-WAT",
                    "quantity": "2",
                    "unit_price": "20.00",
                    "final_amount": "40.00",
                }
            ],
        }
        raw = json.dumps(payload).encode("utf-8")
        ts = str(int(datetime.now(UTC).timestamp()))
        sig = compute_hmac_signature(timestamp=ts, raw_body=raw, secret=secret)
        r = client.post(
            f"/api/v1/integrations/{integ['id']}/webhooks/sales",
            content=raw,
            headers={"Content-Type": "application/json", "X-Webhook-Timestamp": ts, "X-Webhook-Signature": sig},
        )
        return r.status_code

    # Fire 10 unique sales (each qty 2 = 20 units) + 5 duplicate retries concurrently
    tasks = [(i, str(i)) for i in range(10)] + [(i + 100, str(i)) for i in range(5)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda args: send_bill(*args), tasks))

    assert all(code == 200 for code in statuses)
    inv = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=admin_headers).json()
    assert Decimal(inv["available_quantity"]) == Decimal("80")
