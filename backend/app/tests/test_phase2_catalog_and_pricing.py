"""Phase 2 tests: Independent branch product catalogs, pricing, equivalences, and tax math."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import login_and_get_headers


def _setup_two_managers(client: TestClient) -> tuple[dict[str, str], dict[str, str], dict[str, str], list[str]]:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()
    branch_ids = [b["id"] for b in branches]

    for idx in range(1, 3):
        resp = client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "email": f"catmgr{idx}@freshmart.com",
                "full_name": f"Catalog Manager {idx}",
                "password": "ManagerPass!2026",
                "role_name": "BRANCH_MANAGER",
                "branch_ids": [branch_ids[idx - 1]],
            },
        )
        assert resp.status_code == 201

    m1_headers, _ = login_and_get_headers(client, "catmgr1@freshmart.com", "ManagerPass!2026")
    m2_headers, _ = login_and_get_headers(client, "catmgr2@freshmart.com", "ManagerPass!2026")
    return admin_headers, m1_headers, m2_headers, branch_ids


def test_independent_branch_catalogs_and_uniqueness(client: TestClient) -> None:
    _, m1_headers, m2_headers, branch_ids = _setup_two_managers(client)
    b1, b2 = branch_ids[0], branch_ids[1]

    # Branch 1 creates Milk
    p1_resp = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Fresh Milk 1L",
            "sku": "MILK-1L",
            "barcode": "8901234567890",
            "unit_of_measure": "LITER",
            "purchase_price": "52.00",
            "selling_price": "65.00",
            "tax_rate": "5.00",
            "is_tax_inclusive": True,
            "hsn_code": "0401",
            "is_expiry_tracked": True,
        },
    )
    assert p1_resp.status_code == 201, p1_resp.text
    p1 = p1_resp.json()

    # Branch 2 does NOT automatically receive Branch 1's product
    b2_list = client.get(f"/api/v1/branches/{b2}/products", headers=m2_headers).json()
    assert b2_list["total"] == 0

    # Duplicate SKU or barcode inside Branch 1 is rejected
    dup_sku = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Duplicate SKU Milk",
            "sku": "MILK-1L",
            "barcode": "8909999999999",
            "unit_of_measure": "LITER",
            "purchase_price": "50.00",
            "selling_price": "60.00",
        },
    )
    assert dup_sku.status_code == 409

    dup_bc = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Duplicate Barcode Milk",
            "sku": "MILK-1L-ALT",
            "barcode": "8901234567890",
            "unit_of_measure": "LITER",
            "purchase_price": "50.00",
            "selling_price": "60.00",
        },
    )
    assert dup_bc.status_code == 409

    # Branch 2 CAN independently use the same SKU or different SKU with a different selling price
    p2_resp = client.post(
        f"/api/v1/branches/{b2}/products",
        headers=m2_headers,
        json={
            "product_name": "Fresh Farm Milk 1000ml",
            "sku": "MILK-1L",
            "barcode": "8901234567890",
            "unit_of_measure": "LITER",
            "purchase_price": "54.00",
            "selling_price": "72.00",
            "tax_rate": "5.00",
            "is_tax_inclusive": False,
        },
    )
    assert p2_resp.status_code == 201
    p2 = p2_resp.json()
    assert Decimal(p2["selling_price"]) == Decimal("72.0000")

    # Branch 1 manager cannot access or modify Branch 2 product
    assert client.get(f"/api/v1/branches/{b2}/products/{p2['id']}", headers=m1_headers).status_code == 403

    # Soft archive works in Branch 1 without deleting Branch 2
    arch = client.delete(f"/api/v1/branches/{b1}/products/{p1['id']}", headers=m1_headers)
    assert arch.status_code == 200
    assert arch.json()["is_active"] is False
    assert client.get(f"/api/v1/branches/{b1}/products", headers=m1_headers).json()["total"] == 0
    assert client.get(f"/api/v1/branches/{b2}/products", headers=m2_headers).json()["total"] == 1


def test_branch_pricing_history_promotions_and_equivalences(client: TestClient) -> None:
    admin_headers, m1_headers, m2_headers, branch_ids = _setup_two_managers(client)
    b1, b2 = branch_ids[0], branch_ids[1]

    sugar_b1 = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=m1_headers,
        json={
            "product_name": "Refined Sugar Bulk",
            "sku": "SUG-KG-01",
            "unit_of_measure": "KG",
            "purchase_price": "38.00",
            "selling_price": "45.00",
            "tax_rate": "5.00",
            "is_tax_inclusive": False,
        },
    ).json()

    sugar_b2 = client.post(
        f"/api/v1/branches/{b2}/products",
        headers=m2_headers,
        json={
            "product_name": "Refined Sugar Pouch",
            "sku": "SUG-GM-500",
            "unit_of_measure": "GRAM",
            "purchase_price": "0.04",
            "selling_price": "0.05",
            "tax_rate": "5.00",
            "is_tax_inclusive": True,
        },
    ).json()

    oil_b2 = client.post(
        f"/api/v1/branches/{b2}/products",
        headers=m2_headers,
        json={
            "product_name": "Sunflower Oil 1L",
            "sku": "OIL-1L",
            "unit_of_measure": "LITER",
            "purchase_price": "110.00",
            "selling_price": "130.00",
        },
    ).json()

    # Tax-exclusive calculation on Branch 1: 45.00 + 5% = 47.25
    eff_base = client.get(f"/api/v1/branches/{b1}/prices/{sugar_b1['id']}", headers=m1_headers).json()
    assert eff_base["base_price_ex_tax"] == "45.00"
    assert eff_base["tax_amount"] == "2.25"
    assert eff_base["final_price_inc_tax"] == "47.25"

    # Promotional price override in Branch 1
    now = datetime.now(UTC)
    promo_resp = client.put(
        f"/api/v1/branches/{b1}/prices/{sugar_b1['id']}",
        headers=m1_headers,
        json={
            "purchase_price": "38.00",
            "selling_price": "40.00",
            "tax_rate": "5.00",
            "is_tax_inclusive": True,
            "is_promotional": True,
            "effective_from": (now - timedelta(hours=1)).isoformat(),
            "effective_until": (now + timedelta(days=2)).isoformat(),
            "change_reason": "Weekend Offer",
        },
    )
    assert promo_resp.status_code == 200

    eff_promo = client.get(f"/api/v1/branches/{b1}/prices/{sugar_b1['id']}", headers=m1_headers).json()
    assert eff_promo["is_promotional"] is True
    assert eff_promo["final_price_inc_tax"] == "40.00"

    # Price history recorded both initial and promo entries; Branch 2 untouched
    hist = client.get(f"/api/v1/branches/{b1}/prices/{sugar_b1['id']}/history", headers=m1_headers).json()
    assert len(hist) == 2
    b2_price = client.get(f"/api/v1/branches/{b2}/prices/{sugar_b2['id']}", headers=m2_headers).json()
    assert b2_price["is_promotional"] is False

    # Compatible equivalence (KG <-> GRAM) succeeds; incompatible (KG <-> LITER) fails
    eq_ok = client.post(
        "/api/v1/product-equivalences",
        headers=admin_headers,
        json={
            "common_product_code": "COM-SUGAR",
            "source_branch_product_id": sugar_b1["id"],
            "target_branch_product_id": sugar_b2["id"],
            "conversion_factor": "1000",
            "is_bidirectional": True,
        },
    )
    assert eq_ok.status_code == 201

    eq_bad = client.post(
        "/api/v1/product-equivalences",
        headers=admin_headers,
        json={
            "common_product_code": "INVALID",
            "source_branch_product_id": sugar_b1["id"],
            "target_branch_product_id": oil_b2["id"],
            "conversion_factor": "1",
        },
    )
    assert eq_bad.status_code == 422
