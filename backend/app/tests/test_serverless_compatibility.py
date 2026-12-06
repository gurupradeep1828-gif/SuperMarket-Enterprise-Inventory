"""Stage 5 tests: Vercel serverless entrypoint, NullPool, DB rate limiting, and notification endpoints."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.exceptions import RateLimitExceededError
from app.core.rate_limit import check_login_rate_limit
from app.database.session import build_engine
from app.repositories.user_repo import UserRepository
from app.tests.conftest import login_and_get_headers


def test_vercel_entrypoint_imports_and_serves_health() -> None:
    entrypoint = Path(__file__).resolve().parents[3] / "api" / "index.py"
    assert entrypoint.exists(), f"Expected Vercel entrypoint at {entrypoint}"
    spec = spec_from_file_location("vercel_api_index", entrypoint)
    assert spec is not None and spec.loader is not None
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)

    with TestClient(mod.app) as c:
        r1 = c.get("/health")
        r2 = c.get("/api/health")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r2.json()["status"] == "ok"


def test_serverless_settings_and_nullpool_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_URL", "freshmart-preview.vercel.app")
    monkeypatch.setenv("CORS_ORIGINS", "https://erp.freshmart.com, https://admin.freshmart.com")
    s = Settings(
        DATABASE_URL="postgresql://user:pass@ep-demo-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )
    assert s.SERVERLESS_MODE is True
    assert s.DATABASE_URL.startswith("postgresql+psycopg://")
    assert "https://freshmart-preview.vercel.app" in s.CORS_ORIGINS
    assert "https://erp.freshmart.com" in s.CORS_ORIGINS
    assert s.CORS_ORIGIN_REGEX == r"^https://.*\.vercel\.app$"

    pg_engine = build_engine(s.DATABASE_URL, serverless_override=True)
    assert isinstance(pg_engine.pool, NullPool)
    pg_engine.dispose()


def test_db_backed_login_rate_limiting_in_serverless_mode(db_session: Session) -> None:
    repo = UserRepository(db_session)
    for _ in range(3):
        repo.record_login_attempt(
            user_id=None,
            email_attempted="brute@freshmart.com",
            success=False,
            ip_address="203.0.113.10",
            user_agent="test",
            failure_reason="INVALID_PASSWORD",
        )
    db_session.commit()

    # 3 attempts within window with limit=3 must raise RateLimitExceededError
    with pytest.raises(RateLimitExceededError):
        check_login_rate_limit(
            db_session,
            ip_address="203.0.113.10",
            email="brute@freshmart.com",
            limit=3,
            window_seconds=60,
            use_db=True,
        )

    # Different IP is unaffected
    check_login_rate_limit(
        db_session,
        ip_address="203.0.113.99",
        email="brute@freshmart.com",
        limit=3,
        window_seconds=60,
        use_db=True,
    )


def test_notifications_mark_all_read(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    b1 = client.get("/api/v1/branches", headers=admin_headers).json()[0]["id"]

    # Create product with min stock 10, seed 15, deduct 10 -> triggers LOW_STOCK notification
    prod = client.post(
        f"/api/v1/branches/{b1}/products",
        headers=admin_headers,
        json={
            "product_name": "Alert Milk",
            "sku": "ALERT-1",
            "unit_of_measure": "PCS",
            "purchase_price": "20",
            "selling_price": "30",
            "minimum_stock_level": "10",
        },
    ).json()
    client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=admin_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "OPENING_STOCK",
            "quantity_delta": "15",
            "reason": "Seed",
        },
    )
    client.post(
        f"/api/v1/branches/{b1}/inventory/adjustments",
        headers=admin_headers,
        json={
            "branch_product_id": prod["id"],
            "adjustment_type": "STOCK_ADJUSTMENT",
            "quantity_delta": "-10",
            "reason": "Trigger low stock",
        },
    )

    unread_before = client.get("/api/v1/notifications?unread_only=true", headers=admin_headers).json()
    assert len(unread_before) >= 1

    res = client.post("/api/v1/notifications/read-all", headers=admin_headers)
    assert res.status_code == 200
    unread_after = client.get("/api/v1/notifications?unread_only=true", headers=admin_headers).json()
    assert len(unread_after) == 0
