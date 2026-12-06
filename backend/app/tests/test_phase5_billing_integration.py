"""Phase 5 tests: Billing API integration, HMAC replay protection, idempotency, returns, reversals, and retry."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json

from fastapi.testclient import TestClient

from app.integrations.base import compute_hmac_signature
from app.tests.conftest import login_and_get_headers


def _post_signed_webhook(client: TestClient, integration_id: str, secret: str, payload: dict, *, ts_offset: int = 0):
    raw_body = json.dumps(payload).encode("utf-8")
    ts = str(int((datetime.now(UTC) + timedelta(seconds=ts_offset)).timestamp()))
    sig = compute_hmac_signature(timestamp=ts, raw_body=raw_body, secret=secret)
    return client.post(
        f"/api/v1/integrations/{integration_id}/webhooks/sales",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Webhook-Timestamp": ts,
            "X-Webhook-Signature": sig,
        },
    )


def test_billing_webhooks_idempotency_returns_cancellations_and_retry(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    b1 = branches[0]["id"]

    client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "billmgr1@freshmart.com",
            "full_name": "Billing Manager 1",
            "password": "ManagerPass!2026",
            "role_name": "BRANCH_MANAGER",
            "branch_ids": [b1],
        },
    )
    m1_headers, _ = login_and_get_headers(client, "billmgr1@freshmart.com", "ManagerPass!2026")

    # Create product and seed 50 units
    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Whole Wheat Atta 10kg",
            "sku": "ATTA-10KG",
            "unit_of_measure": "PACK",
            "purchase_price": "380.00",
            "selling_price": "450.00",
        },
    ).json()
    client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=m1_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "OPENING_STOCK",
            "quantity_delta": "50",
            "reason": "Opening stock",
        },
    )

    # Create billing integration; verify secret is not leaked in response
    webhook_secret = "super-secret-pos-webhook-key-2026"
    integ_resp = client.post(
        f"/api/v1/branches/{b1}/integrations",
        headers=m1_headers,
        json={
            "provider_name": "GenericPOS",
            "api_base_url": "https://pos.example.com/api/v2",
            "authentication_type": "HMAC_SHA256",
            "api_credentials": "pos-api-token-xyz",
            "webhook_secret": webhook_secret,
        },
    )
    assert integ_resp.status_code == 201
    integ = integ_resp.json()
    assert "webhook_secret" not in integ
    assert "api_credentials" not in integ
    assert "encrypted_credentials_reference" not in integ

    # Map external product ID
    map_resp = client.post(
        f"/api/v1/integrations/{integ['id']}/mappings",
        headers=m1_headers,
        json={
            "external_product_id": "POS-ITEM-101",
            "branch_product_id": prod["id"],
            "external_sku": "POS-ATTA-10",
        },
    )
    assert map_resp.status_code == 201

    now_iso = datetime.now(UTC).isoformat()
    sale_payload = {
        "external_event_id": "EVT-1001",
        "idempotency_key": "IDEMP-1001",
        "event_type": "SALE",
        "external_transaction_id": "BILL-1001",
        "transaction_date": now_iso,
        "bill_status": "PAID",
        "subtotal": "4400.00",
        "discount": "100.00",
        "tax": "0.00",
        "total": "4300.00",
        "items": [
            {
                "external_product_id": "POS-ITEM-101",
                "quantity": "10",
                "unit_price": "440.00",
                "discount": "100.00",
                "tax": "0.00",
                "final_amount": "4300.00",
            }
        ],
    }

    # Invalid signature rejected (401)
    bad_sig = _post_signed_webhook(client, integ["id"], "wrong-secret-000000", sale_payload)
    assert bad_sig.status_code == 401

    # Replay timestamp > 300s old rejected (401)
    stale = _post_signed_webhook(client, integ["id"], webhook_secret, sale_payload, ts_offset=-600)
    assert stale.status_code == 401

    # Valid sale deducts 10 -> available = 40
    ok_sale = _post_signed_webhook(client, integ["id"], webhook_secret, sale_payload)
    assert ok_sale.status_code == 200
    assert ok_sale.json()["processing_status"] == "PROCESSED"
    inv1 = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv1["available_quantity"]) == Decimal("40")

    # Duplicate webhook delivery safely ignored -> stock remains 40
    dup_sale = _post_signed_webhook(client, integ["id"], webhook_secret, sale_payload)
    assert dup_sale.status_code == 200
    assert dup_sale.json()["processing_status"] == "DUPLICATE_IGNORED"
    inv_dup = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_dup["available_quantity"]) == Decimal("40")

    # Failed bill never reduces stock
    failed_bill = {
        "external_event_id": "EVT-1002",
        "idempotency_key": "IDEMP-1002",
        "event_type": "SALE_FAILED",
        "external_transaction_id": "BILL-1002-FAIL",
        "transaction_date": now_iso,
        "bill_status": "FAILED",
        "subtotal": "450.00",
        "total": "450.00",
        "items": [
            {
                "external_product_id": "POS-ITEM-101",
                "quantity": "1",
                "unit_price": "450.00",
                "final_amount": "450.00",
            }
        ],
    }
    assert _post_signed_webhook(client, integ["id"], webhook_secret, failed_bill).status_code == 200
    inv_fail = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_fail["available_quantity"]) == Decimal("40")

    # Partial return of 3 units -> stock becomes 43
    partial_ret = {
        "external_event_id": "EVT-1003",
        "idempotency_key": "IDEMP-1003",
        "event_type": "PARTIAL_RETURN",
        "external_transaction_id": "RET-1001",
        "original_external_transaction_id": "BILL-1001",
        "transaction_date": now_iso,
        "bill_status": "RETURNED",
        "subtotal": "1320.00",
        "total": "1320.00",
        "items": [
            {
                "external_product_id": "POS-ITEM-101",
                "quantity": "3",
                "unit_price": "440.00",
                "final_amount": "1320.00",
            }
        ],
    }
    assert _post_signed_webhook(client, integ["id"], webhook_secret, partial_ret).status_code == 200
    inv_ret = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_ret["available_quantity"]) == Decimal("43")

    # Cancel remaining 7 units of BILL-1001 -> stock restored to 50
    cancel_evt = {
        "external_event_id": "EVT-1004",
        "idempotency_key": "IDEMP-1004",
        "event_type": "SALE_CANCELLED",
        "external_transaction_id": "CANC-1001",
        "original_external_transaction_id": "BILL-1001",
        "transaction_date": now_iso,
        "bill_status": "CANCELLED",
        "subtotal": "0.00",
        "total": "0.00",
        "items": [],
    }
    assert _post_signed_webhook(client, integ["id"], webhook_secret, cancel_evt).status_code == 200
    inv_canc = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_canc["available_quantity"]) == Decimal("50")

    # Unmapped product fails and records FAILED event; after mapping, retry succeeds
    unmapped_sale = {
        "external_event_id": "EVT-1005",
        "idempotency_key": "IDEMP-1005",
        "event_type": "SALE",
        "external_transaction_id": "BILL-1005",
        "transaction_date": now_iso,
        "bill_status": "PAID",
        "subtotal": "900.00",
        "total": "900.00",
        "items": [
            {
                "external_product_id": "POS-ITEM-UNMAPPED",
                "quantity": "2",
                "unit_price": "450.00",
                "final_amount": "900.00",
            }
        ],
    }
    fail_resp = _post_signed_webhook(client, integ["id"], webhook_secret, unmapped_sale)
    assert fail_resp.status_code == 422

    events = client.get(f"/api/v1/integrations/{integ['id']}/events", headers=m1_headers).json()
    failed_evt = [e for e in events if e["idempotency_key"] == "IDEMP-1005"][0]
    assert failed_evt["processing_status"] == "FAILED"

    # Now map POS-ITEM-UNMAPPED -> prod and retry
    client.post(
        f"/api/v1/integrations/{integ['id']}/mappings",
        headers=m1_headers,
        json={"external_product_id": "POS-ITEM-UNMAPPED", "branch_product_id": prod["id"]},
    )
    retry_resp = client.post(
        f"/api/v1/integrations/{integ['id']}/events/{failed_evt['id']}/retry",
        headers=m1_headers,
    )
    assert retry_resp.status_code == 200
    assert retry_resp.json()["processing_status"] == "PROCESSED"

    inv_final = client.get(f"/api/v1/branches/{b1}/inventory/{prod['id']}", headers=m1_headers).json()
    assert Decimal(inv_final["available_quantity"]) == Decimal("48")

    # Reconciliation report shows zero discrepancy
    recon = client.get(f"/api/v1/integrations/{integ['id']}/reconciliation", headers=m1_headers).json()
    assert recon["is_reconciled"] is True
    assert Decimal(recon["discrepancy_units"]) == Decimal("0")
