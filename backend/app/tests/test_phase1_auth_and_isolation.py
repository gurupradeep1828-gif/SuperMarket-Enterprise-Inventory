"""Phase 1 tests: Authentication, Argon2id, session lifecycle, RBAC, and 4-branch isolation."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.tests.conftest import login_and_get_headers


def test_argon2id_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass!2026", hashed) is True
    assert verify_password("WrongPass!2026", hashed) is False


def test_four_branch_isolation_and_rbac(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")

    # Super admin sees all 4 seeded branches
    branches_resp = client.get("/api/v1/branches", headers=admin_headers)
    assert branches_resp.status_code == 200
    branches = branches_resp.json()
    assert len(branches) == 4
    branch_ids = [b["id"] for b in branches]

    # Create independent branch managers for Branch 1 and Branch 2
    for idx, b_id in enumerate(branch_ids[:2], start=1):
        u_resp = client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "email": f"mgr{idx}@freshmart.com",
                "full_name": f"Branch {idx} Manager",
                "password": "ManagerPass!2026",
                "role_name": "BRANCH_MANAGER",
                "branch_ids": [b_id],
            },
        )
        assert u_resp.status_code == 201, u_resp.text

    mgr1_headers, _ = login_and_get_headers(client, "mgr1@freshmart.com", "ManagerPass!2026")

    # Branch 1 manager sees only Branch 1
    mgr1_branches = client.get("/api/v1/branches", headers=mgr1_headers)
    assert mgr1_branches.status_code == 200
    assert [b["id"] for b in mgr1_branches.json()] == [branch_ids[0]]

    # Branch 1 manager can view Branch 1, denied on Branch 2/3/4
    assert client.get(f"/api/v1/branches/{branch_ids[0]}", headers=mgr1_headers).status_code == 200
    for forbidden_id in branch_ids[1:]:
        denied = client.get(f"/api/v1/branches/{forbidden_id}", headers=mgr1_headers)
        assert denied.status_code == 403
        assert denied.json()["error_code"] == "BRANCH_ACCESS_DENIED"

    # Branch manager cannot create branches, create users, or read audit logs
    assert (
        client.post(
            "/api/v1/branches",
            headers=mgr1_headers,
            json={"code": "BR99", "name": "Unauthorized Branch"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/users", headers=mgr1_headers).status_code == 403
    assert client.get("/api/v1/audit-logs", headers=mgr1_headers).status_code == 403

    # Super Admin can inspect audit logs
    audit_resp = client.get("/api/v1/audit-logs", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert audit_resp.json()["total"] >= 2


def test_session_rotation_reuse_detection_and_logout(client: TestClient) -> None:
    headers, tokens = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    old_refresh = tokens["refresh_token"]

    # Refresh rotates token
    ref_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref_resp.status_code == 200
    new_tokens = ref_resp.json()
    assert new_tokens["refresh_token"] != old_refresh

    # Old access token belonged to revoked session, so it must fail immediately
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    # Reusing the rotated-out old refresh token triggers full session revocation
    reuse_resp = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse_resp.status_code == 401

    new_headers = {"Authorization": f"Bearer {new_tokens['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 401

    # Fresh login + explicit logout
    headers2, tokens2 = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    assert client.get("/api/v1/auth/me", headers=headers2).status_code == 200
    out_resp = client.post(
        "/api/v1/auth/logout",
        headers=headers2,
        json={"refresh_token": tokens2["refresh_token"]},
    )
    assert out_resp.status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers2).status_code == 401


def test_account_lockout_and_rate_limiting_and_password_reset(client: TestClient) -> None:
    admin_headers, _ = login_and_get_headers(client, "admin@freshmart.com", "Admin@123456!")
    branches = client.get("/api/v1/branches", headers=admin_headers).json()

    created = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "mgr_lock@freshmart.com",
            "full_name": "Lock Test Manager",
            "password": "InitialPass!2026",
            "role_name": "BRANCH_MANAGER",
            "branch_ids": [branches[0]["id"]],
        },
    ).json()

    settings = get_settings()
    for _ in range(settings.MAX_FAILED_LOGIN_ATTEMPTS):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "mgr_lock@freshmart.com", "password": "WrongPassword!99"},
        )
        assert resp.status_code == 401

    # Subsequent attempt hits lockout (403)
    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "mgr_lock@freshmart.com", "password": "InitialPass!2026"},
    )
    assert locked.status_code == 403

    # Admin issues password reset token; confirming unlocks account and updates password
    reset_tok_resp = client.post(f"/api/v1/users/{created['id']}/reset-token", headers=admin_headers)
    assert reset_tok_resp.status_code == 200
    reset_token = reset_tok_resp.json()["reset_token"]

    confirm_resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"reset_token": reset_token, "new_password": "RecoveredPass!2026"},
    )
    assert confirm_resp.status_code == 200

    # Login with recovered password succeeds
    _, recovered = login_and_get_headers(client, "mgr_lock@freshmart.com", "RecoveredPass!2026")
    assert recovered["user"]["email"] == "mgr_lock@freshmart.com"

    # Login history recorded attempts
    history_resp = client.get("/api/v1/auth/login-history", headers=admin_headers)
    assert history_resp.status_code == 200
    assert len(history_resp.json()) >= settings.MAX_FAILED_LOGIN_ATTEMPTS + 1


def test_login_rate_limiting(client: TestClient) -> None:
    settings = get_settings()
    for _ in range(settings.RATE_LIMIT_LOGIN_PER_MINUTE):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@freshmart.com", "password": "WrongPassword!99"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@freshmart.com", "password": "WrongPassword!99"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
