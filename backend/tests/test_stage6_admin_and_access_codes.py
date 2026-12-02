"""Stage 6 Security, RBAC, Access Code Concurrency, Entitlement & Audit Test Suite."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import logging
import os
import secrets
import tempfile
import uuid
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
import pytest

from app.config import get_settings
from app.core.logging import RedactingFilter, redact_sensitive_text
from app.core.security import LANSecurityManager, admin_auth_limiter, redeem_limiter
from app.db.database import get_connection, init_db
from app.main import app
from app.services.access_code_service import AccessCodeService, hash_access_code
from app.services.admin_service import AdminService
from app.services.auth_service import AuthService


def _register_user(prefix: str = "s6"):
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    ok_c, _, msg_c, pl_c = AccessCodeService.create_access_codes(
        count=1,
        max_uses=1,
        purpose="registration",
        tier="standard",
        entitlements=[],
        expires_in_hours=24,
        expires_at=None,
        description="Stage 6 test registration",
        admin_ctx={"admin_id": "adm_test", "user_id": "usr_test", "email": "admin@hevikafunds.in", "role": "super_admin"},
    )
    assert ok_c and pl_c, msg_c
    ok, msg, data = AuthService.register_user(
        email,
        "StrongPass!123",
        f"User {prefix}",
        "WebClient",
        "web",
        access_code=pl_c["codes"][0]["plaintext_code"],
    )
    assert ok and data, msg
    return email, data["user"]["id"], data["access_token"], data["device_id"]


def _seed_super_admin():
    settings = get_settings()
    token = "boot_" + secrets.token_hex(20)
    email = f"super_{uuid.uuid4().hex[:6]}@hevikafunds.in"
    with patch.object(settings, "ADMIN_BOOTSTRAP_TOKEN", token), patch.object(settings, "ADMIN_BOOTSTRAP_EMAIL", email):
        # First clear existing admins only in isolated test helper when explicitly bootstrapping fresh scenario
        pass
    return email, token


@pytest.mark.asyncio
async def test_bootstrap_fail_closed_rbac_hierarchy_and_session_lifecycle():
    """Verify explicit bootstrap security, 401/403 RBAC checks, privilege escalation prevention, and session revocation."""
    init_db()
    admin_auth_limiter.reset()
    settings = get_settings()

    # Clear admins in isolated test DB to exercise fresh bootstrap boundary
    conn = get_connection()
    try:
        conn.execute("DELETE FROM admin_sessions")
        conn.execute("DELETE FROM admin_users")
        conn.commit()
    finally:
        conn.close()

    async with AsyncClient(transport=ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://127.0.0.1:8000") as client:
        # 1. Fail closed when ADMIN_BOOTSTRAP_TOKEN is unset
        with patch.object(settings, "ADMIN_BOOTSTRAP_TOKEN", None):
            r_disabled = await client.post(
                "/api/v1/admin/bootstrap",
                json={
                    "email": "init@hevikafunds.in",
                    "password": "AdminStrongPassword123",
                    "display_name": "Super",
                    "bootstrap_token": "x" * 30,
                },
            )
            assert r_disabled.status_code == 503

        # 2. Wrong bootstrap token rejected cleanly (403)
        real_boot = "boot_" + secrets.token_hex(24)
        super_email = f"super_{uuid.uuid4().hex[:6]}@hevikafunds.in"
        with patch.object(settings, "ADMIN_BOOTSTRAP_TOKEN", real_boot), patch.object(settings, "ADMIN_BOOTSTRAP_EMAIL", super_email):
            r_bad_tok = await client.post(
                "/api/v1/admin/bootstrap",
                json={
                    "email": super_email,
                    "password": "AdminStrongPassword123",
                    "display_name": "Super",
                    "bootstrap_token": "wrong_" + ("y" * 28),
                },
            )
            assert r_bad_tok.status_code == 403

            # 3. Valid bootstrap succeeds ONCE
            r_boot = await client.post(
                "/api/v1/admin/bootstrap",
                json={
                    "email": super_email,
                    "password": "AdminStrongPassword123",
                    "display_name": "Primary Super Admin",
                    "bootstrap_token": real_boot,
                },
            )
            assert r_boot.status_code == 201

            # 4. Subsequent bootstrap permanently closed (409)
            r_reboot = await client.post(
                "/api/v1/admin/bootstrap",
                json={
                    "email": super_email,
                    "password": "AdminStrongPassword123",
                    "display_name": "Duplicate",
                    "bootstrap_token": real_boot,
                },
            )
            assert r_reboot.status_code == 409

        # 5. Sign in as super_admin -> receives hvk_adm_ token
        r_login = await client.post(
            "/api/v1/admin/auth/login",
            json={"email": super_email, "password": "AdminStrongPassword123"},
        )
        assert r_login.status_code == 200
        super_tok = r_login.json()["access_token"]
        assert super_tok.startswith("hvk_adm_")
        super_hdr = {"Authorization": f"Bearer {super_tok}"}

        # 6. Register ordinary user -> must receive 403 trying admin APIs with hevika_usr_ token
        ord_email, ord_id, ord_tok, ord_dev = _register_user("ordinary")
        r_unauth = await client.get("/api/v1/admin/dashboard")
        assert r_unauth.status_code == 401
        r_ord_admin = await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {ord_tok}"})
        assert r_ord_admin.status_code == 403

        # 7. Create viewer, support, and admin roles via super_admin
        v_email, v_id, v_usr_tok, _ = _register_user("viewer")
        s_email, s_id, _, _ = _register_user("support")
        a_email, a_id, _, _ = _register_user("admin")

        assert (await client.post("/api/v1/admin/administrators", json={"email": v_email, "role": "viewer"}, headers=super_hdr)).status_code == 200
        assert (await client.post("/api/v1/admin/administrators", json={"email": s_email, "role": "support"}, headers=super_hdr)).status_code == 200
        assert (await client.post("/api/v1/admin/administrators", json={"email": a_email, "role": "admin"}, headers=super_hdr)).status_code == 200

        v_tok = (await client.post("/api/v1/admin/auth/login", json={"email": v_email, "password": "StrongPass!123"})).json()["access_token"]
        s_tok = (await client.post("/api/v1/admin/auth/login", json={"email": s_email, "password": "StrongPass!123"})).json()["access_token"]
        a_tok = (await client.post("/api/v1/admin/auth/login", json={"email": a_email, "password": "StrongPass!123"})).json()["access_token"]

        # Viewer: can read dashboard/users/audit, CANNOT access codes or mutate anything
        assert (await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {v_tok}"})).status_code == 200
        assert (await client.get("/api/v1/admin/access-codes", headers={"Authorization": f"Bearer {v_tok}"})).status_code == 403
        assert (await client.patch(f"/api/v1/admin/users/{ord_id}/status", json={"status": "suspended"}, headers={"Authorization": f"Bearer {v_tok}"})).status_code == 403

        # Support: can view codes (limited), revoke ordinary user's device, CANNOT suspend users or mint codes or revoke super_admin device
        assert (await client.get("/api/v1/admin/access-codes", headers={"Authorization": f"Bearer {s_tok}"})).status_code == 200
        assert (await client.post("/api/v1/admin/access-codes", json={"tier": "pro"}, headers={"Authorization": f"Bearer {s_tok}"})).status_code == 403
        assert (await client.patch(f"/api/v1/admin/users/{ord_id}/status", json={"status": "suspended"}, headers={"Authorization": f"Bearer {s_tok}"})).status_code == 403
        assert (await client.post(f"/api/v1/admin/devices/{ord_dev}/revoke", json={"source": "cloud"}, headers={"Authorization": f"Bearer {s_tok}"})).status_code == 200
        # Revoking ordinary device must invalidate ordinary user's session immediately
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ord_tok}"})).status_code == 401

        # Admin: cannot escalate themselves or manage administrators / system settings
        assert (await client.post("/api/v1/admin/administrators", json={"email": a_email, "role": "super_admin"}, headers={"Authorization": f"Bearer {a_tok}"})).status_code == 403
        assert (await client.put("/api/v1/admin/settings/update-policy", json={"platform": "windows", "minimum_supported_version": "0.4.0"}, headers={"Authorization": f"Bearer {a_tok}"})).status_code == 403

        # Admin suspending ordinary user succeeds & revokes sessions
        assert (await client.patch(f"/api/v1/admin/users/{v_id}/status", json={"status": "suspended"}, headers={"Authorization": f"Bearer {a_tok}"})).status_code == 200
        assert (await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {v_tok}"})).status_code == 401

        # Super Admin can manage settings and logout invalidates super_tok
        assert (await client.put("/api/v1/admin/settings/update-policy", json={"platform": "windows", "minimum_supported_version": "0.4.0", "grace_period_hours": 48}, headers=super_hdr)).status_code == 200
        assert (await client.post("/api/v1/admin/auth/logout", headers=super_hdr)).status_code == 200
        assert (await client.get("/api/v1/admin/dashboard", headers=super_hdr)).status_code == 401

        # Expired admin session fails closed (simulate DB past expiry)
        r_login2 = await client.post("/api/v1/admin/auth/login", json={"email": super_email, "password": "AdminStrongPassword123"})
        super_tok2 = r_login2.json()["access_token"]
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE admin_sessions SET expires_at = ?",
                ((datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),),
            )
            conn.commit()
        finally:
            conn.close()
        assert (await client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {super_tok2}"})).status_code == 401


@pytest.mark.asyncio
async def test_access_codes_lifecycle_concurrency_and_isolation():
    """Verify one-time plaintext reveal, hashing, atomic max_uses concurrency, expiry, revocation, and entitlement isolation."""
    init_db()
    admin_auth_limiter.reset()
    redeem_limiter.reset()
    settings = get_settings()

    conn = get_connection()
    try:
        conn.execute("DELETE FROM admin_sessions")
        conn.execute("DELETE FROM admin_users")
        conn.commit()
    finally:
        conn.close()

    real_boot = "boot_" + secrets.token_hex(24)
    super_email = f"codesadm_{uuid.uuid4().hex[:6]}@hevikafunds.in"

    async with AsyncClient(transport=ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://127.0.0.1:8000") as client:
        with patch.object(settings, "ADMIN_BOOTSTRAP_TOKEN", real_boot), patch.object(settings, "ADMIN_BOOTSTRAP_EMAIL", super_email):
            assert (await client.post(
                "/api/v1/admin/bootstrap",
                json={"email": super_email, "password": "AdminStrongPassword123", "display_name": "Code Admin", "bootstrap_token": real_boot},
            )).status_code == 201

        adm_tok = (await client.post("/api/v1/admin/auth/login", json={"email": super_email, "password": "AdminStrongPassword123"})).json()["access_token"]
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

        # 1. Generate single-use code -> plaintext returned ONCE, DB stores hash only
        c1_res = await client.post(
            "/api/v1/admin/access-codes",
            json={"count": 1, "max_uses": 1, "tier": "pro", "entitlements": ["cloud_sync", "priority_ai"], "expires_in_hours": 24, "description": "Single Use Beta"},
            headers=adm_hdr,
        )
        assert c1_res.status_code == 201
        created1 = c1_res.json()["codes"][0]
        raw_c1 = created1["plaintext_code"]
        c1_id = created1["id"]
        assert raw_c1.startswith("HVK-") and len(raw_c1) == 18

        list_res = await client.get("/api/v1/admin/access-codes", headers=adm_hdr)
        assert list_res.status_code == 200
        assert raw_c1 not in list_res.text

        # 2. User A redeems cleanly -> gets active entitlement; duplicate User A attempt fails (409); User B blocked at limit (409)
        _, u1_id, u1_tok, _ = _register_user("redeem1")
        _, u2_id, u2_tok, _ = _register_user("redeem2")

        red1 = await client.post("/api/v1/access-codes/redeem", json={"code": raw_c1.lower().replace("-", "")}, headers={"Authorization": f"Bearer {u1_tok}"})
        assert red1.status_code == 200
        assert red1.json()["entitlement"]["tier"] == "pro"

        red_dup = await client.post("/api/v1/access-codes/redeem", json={"code": raw_c1}, headers={"Authorization": f"Bearer {u1_tok}"})
        assert red_dup.status_code == 409

        red_over = await client.post("/api/v1/access-codes/redeem", json={"code": raw_c1}, headers={"Authorization": f"Bearer {u2_tok}"})
        assert red_over.status_code == 409

        # Entitlement tenant isolation: User A sees 'pro', User B sees empty entitlements
        ent_u1 = await client.get("/api/v1/entitlements/me", headers={"Authorization": f"Bearer {u1_tok}"})
        ent_u2 = await client.get("/api/v1/entitlements/me", headers={"Authorization": f"Bearer {u2_tok}"})
        assert "pro" in ent_u1.json()["active_tiers"]
        assert ent_u2.json()["active_tiers"] == []

        # 3. Revoked & expired codes fail redemption
        c_rev_res = await client.post("/api/v1/admin/access-codes", json={"count": 1, "max_uses": 5, "tier": "plus"}, headers=adm_hdr)
        c_rev = c_rev_res.json()["codes"][0]
        assert (await client.post(f"/api/v1/admin/access-codes/{c_rev['id']}/revoke", json={"reason": "leaked"}, headers=adm_hdr)).status_code == 200
        assert (await client.post("/api/v1/access-codes/redeem", json={"code": c_rev["plaintext_code"]}, headers={"Authorization": f"Bearer {u2_tok}"})).status_code == 400

        # Regenerate issues fresh code and keeps old revoked
        regen_res = await client.post(f"/api/v1/admin/access-codes/{c_rev['id']}/regenerate", json={}, headers=adm_hdr)
        assert regen_res.status_code == 201
        assert regen_res.json()["new_code"]["plaintext_code"] != c_rev["plaintext_code"]

        # Force-expire a fresh code in DB -> verify 400 expiry block
        c_exp_res = await client.post("/api/v1/admin/access-codes", json={"count": 1, "max_uses": 5, "tier": "vip"}, headers=adm_hdr)
        c_exp = c_exp_res.json()["codes"][0]
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE access_codes SET expires_at = ? WHERE id = ?",
                ((datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(), c_exp["id"]),
            )
            conn.commit()
        finally:
            conn.close()
        assert (await client.post("/api/v1/access-codes/redeem", json={"code": c_exp["plaintext_code"]}, headers={"Authorization": f"Bearer {u2_tok}"})).status_code == 400

        # 4. Audit log secret scrubbing check
        audits = await client.get("/api/v1/admin/audit-logs?limit=100", headers=adm_hdr)
        assert audits.status_code == 200
        audit_text = audits.text
        assert raw_c1 not in audit_text
        assert real_boot not in audit_text
        assert "AdminStrongPassword123" not in audit_text

        # 5. Concurrent multi-use redemption race condition test (max_uses=2, 6 simultaneous distinct users)
        c_race_res = await client.post("/api/v1/admin/access-codes", json={"count": 1, "max_uses": 2, "tier": "team"}, headers=adm_hdr)
        c_race = c_race_res.json()["codes"][0]
        race_users = [_register_user(f"race{i}") for i in range(6)]

        def _attempt_redeem(u_tuple):
            em, uid, _, _ = u_tuple
            return AccessCodeService.redeem_access_code(
                user_id=uid,
                user_email=em,
                raw_code=c_race["plaintext_code"],
                ip_address="127.0.0.1",
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            race_results = list(pool.map(_attempt_redeem, race_users))

        ok_count = sum(1 for ok, _, _, _ in race_results if ok)
        assert ok_count == 2, f"Expected strictly 2 successful concurrent redemptions, got {ok_count}: {race_results}"

        race_meta = AccessCodeService.get_access_code(c_race["id"])
        assert race_meta is not None and race_meta["uses_count"] == 2 and race_meta["computed_status"] == "exhausted"


@pytest.mark.asyncio
async def test_brute_force_rate_limiting_cloud_routing_and_log_redaction():
    """Verify login/redemption brute-force rate limiting, log redaction filter, and cloud allowlist."""
    init_db()
    admin_auth_limiter.reset()
    redeem_limiter.reset()

    assert "HVK-[REDACTED_CODE]" in redact_sensitive_text("Submitted key HVK-AB12-CD34-EF56 failed")
    assert "hvk_adm_[REDACTED]" in redact_sensitive_text("Admin token hvk_adm_supersecret123456")
    assert "hvk_adm_supersecret123456" not in redact_sensitive_text("Authorization: Bearer hvk_adm_supersecret123456")

    settings = get_settings()
    with patch.object(settings, "CLOUD_MODE", True):
        assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/admin/dashboard") is True
        assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/access-codes/redeem") is True
        assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/entitlements/me") is True

    _, _, u_tok, _ = _register_user("bruteforce")

    async with AsyncClient(transport=ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://127.0.0.1:8000") as client:
        # 6 invalid code attempts permitted, 7th rate limited (429)
        statuses_redeem = []
        for i in range(7):
            r = await client.post(
                "/api/v1/access-codes/redeem",
                json={"code": f"HVK-XXXX-YYYY-ZZZ{i}"},
                headers={"Authorization": f"Bearer {u_tok}"},
            )
            statuses_redeem.append(r.status_code)
        assert statuses_redeem[-1] == 429

        # Admin login rate limit (429 after 8 attempts)
        statuses_login = []
        for i in range(9):
            r = await client.post(
                "/api/v1/admin/auth/login",
                json={"email": "nobody@hevikafunds.in", "password": f"WrongPass{i}"},
            )
            statuses_login.append(r.status_code)
        assert statuses_login[-1] == 429
