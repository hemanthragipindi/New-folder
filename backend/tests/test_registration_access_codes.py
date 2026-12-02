"""Comprehensive Tests for Mandatory Admin-Generated Registration Access Codes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import logging
import secrets
import sys
from pathlib import Path
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.api.v1.endpoints.admin import admin_write_limiter
from app.api.v1.endpoints.auth import auth_limiter
from app.config import get_settings
from app.core.logging import redact_sensitive_text
from app.core.security import admin_auth_limiter, redeem_limiter
from app.db.database import get_connection, init_db
from app.main import app
from app.services.access_code_service import AccessCodeService, hash_access_code
from app.services.admin_service import AdminService

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_isolated_state():
    init_db()
    auth_limiter.reset()
    admin_auth_limiter.reset()
    admin_write_limiter.reset()
    redeem_limiter.reset()


def _bootstrap_or_login_super_admin() -> tuple[str, dict]:
    """Ensure a super_admin session exists in isolated test DB and return (token, admin_ctx)."""
    init_db()
    settings = get_settings()
    admin_email = f"reg_admin_{uuid.uuid4().hex[:8]}@hevikafunds.in"
    admin_pw = "SuperAdminPass!1234"
    boot_tok = "boot_" + secrets.token_hex(20)

    conn = get_connection()
    try:
        conn.execute("DELETE FROM admin_sessions")
        conn.execute("DELETE FROM admin_users")
        conn.commit()
    finally:
        conn.close()

    with patch.object(settings, "ADMIN_BOOTSTRAP_TOKEN", boot_tok), patch.object(
        settings, "ADMIN_BOOTSTRAP_EMAIL", admin_email
    ):
        resp = client.post(
            "/api/v1/admin/bootstrap",
            json={
                "email": admin_email,
                "password": admin_pw,
                "display_name": "Registration Admin",
                "bootstrap_token": boot_tok,
            },
        )
        assert resp.status_code == 201, resp.text
        login = client.post(
            "/api/v1/admin/auth/login",
            json={"email": admin_email, "password": admin_pw},
        )
        assert login.status_code == 200, login.text
        data = login.json()
        return data["access_token"], data["admin"]


def _create_code(
    admin_token: str,
    *,
    purpose: str = "registration",
    max_uses: int = 1,
    tier: str = "standard",
    expires_in_hours: int | None = 24,
    entitlements: list[str] | None = None,
) -> dict:
    res = client.post(
        "/api/v1/admin/access-codes",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "count": 1,
            "max_uses": max_uses,
            "purpose": purpose,
            "tier": tier,
            "entitlements": entitlements if entitlements is not None else ([] if purpose == "registration" else ["cloud_sync"]),
            "expires_in_hours": expires_in_hours,
            "description": f"Test {purpose} code",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["codes"][0]


def test_1_to_6_and_8_to_9_registration_code_lifecycle_and_normal_login():
    admin_token, _ = _bootstrap_or_login_super_admin()
    pw = "StrongUserPass!123"

    # 1. Registration without a code is rejected
    r_missing = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"nocode_{uuid.uuid4().hex[:6]}@example.com",
            "password": pw,
            "display_name": "No Code User",
        },
    )
    assert r_missing.status_code == 400
    assert "access code" in r_missing.text.lower()

    # 2. Invalid code is rejected
    r_invalid = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"badcode_{uuid.uuid4().hex[:6]}@example.com",
            "password": pw,
            "display_name": "Bad Code User",
            "access_code": "HVK-ZZZZ-YYYY-XXXX",
        },
    )
    assert r_invalid.status_code in (400, 403)
    assert "HVK-ZZZZ-YYYY-XXXX" not in r_invalid.text

    # 3. Expired code is rejected
    exp_code = _create_code(admin_token, purpose="registration", max_uses=1)
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    conn = get_connection()
    try:
        conn.execute("UPDATE access_codes SET expires_at = ? WHERE id = ?", (past_iso, exp_code["id"]))
        conn.commit()
    finally:
        conn.close()

    r_expired = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"expired_{uuid.uuid4().hex[:6]}@example.com",
            "password": pw,
            "display_name": "Expired Code User",
            "access_code": exp_code["plaintext_code"],
        },
    )
    assert r_expired.status_code == 400
    assert "expired" in r_expired.text.lower()

    # 4. Revoked code is rejected
    rev_code = _create_code(admin_token, purpose="registration", max_uses=1)
    r_rev_action = client.post(
        f"/api/v1/admin/access-codes/{rev_code['id']}/revoke",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Testing revocation"},
    )
    assert r_rev_action.status_code == 200

    r_revoked = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"revoked_{uuid.uuid4().hex[:6]}@example.com",
            "password": pw,
            "display_name": "Revoked Code User",
            "access_code": rev_code["plaintext_code"],
        },
    )
    assert r_revoked.status_code == 403
    assert "revoked" in r_revoked.text.lower()

    # 6. Valid admin-generated registration code permits registration (and case/dash normalized)
    valid_code = _create_code(admin_token, purpose="registration", max_uses=1)
    plaintext = valid_code["plaintext_code"]
    user_email = f"valid_{uuid.uuid4().hex[:8]}@example.com"

    # First check plaintext is NOT stored anywhere in DB
    conn = get_connection()
    try:
        raw_hits = conn.execute(
            "SELECT COUNT(*) AS cnt FROM access_codes WHERE code_hash = ? OR code_prefix = ? OR description = ?",
            (plaintext, plaintext, plaintext),
        ).fetchone()
        assert int(raw_hits["cnt"]) == 0
        stored_hash = conn.execute(
            "SELECT code_hash FROM access_codes WHERE id = ?", (valid_code["id"],)
        ).fetchone()["code_hash"]
        assert stored_hash == hash_access_code(plaintext)
        assert stored_hash != plaintext
    finally:
        conn.close()

    r_ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": user_email,
            "password": pw,
            "display_name": "Valid User",
            "device_name": "Windows 11 PC",
            "device_type": "windows",
            "access_code": plaintext.lower().replace("-", ""),
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    ok_data = r_ok.json()
    assert ok_data["access_token"].startswith("hevika_usr_")
    assert plaintext not in r_ok.text

    # 5. Already redeemed code is rejected
    r_reuse = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"reuse_{uuid.uuid4().hex[:8]}@example.com",
            "password": pw,
            "display_name": "Reuse User",
            "access_code": plaintext,
        },
    )
    assert r_reuse.status_code == 409
    assert "already been redeemed" in r_reuse.text.lower()

    # Duplicate email attempt must fail cleanly WITHOUT consuming a brand-new single-use code
    unused_code = _create_code(admin_token, purpose="registration", max_uses=1)
    r_dup_email = client.post(
        "/api/v1/auth/register",
        json={
            "email": user_email,
            "password": pw,
            "display_name": "Duplicate Email User",
            "access_code": unused_code["plaintext_code"],
        },
    )
    assert r_dup_email.status_code == 409
    code_details = client.get(
        f"/api/v1/admin/access-codes/{unused_code['id']}",
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()["code"]
    assert code_details["uses_count"] == 0, "Failed duplicate-email registration must not burn a valid code"

    # 8. Ordinary login succeeds WITHOUT any access code
    r_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": user_email,
            "password": pw,
            "device_name": "Windows 11 PC",
            "device_type": "windows",
        },
    )
    assert r_login.status_code == 200, r_login.text
    assert r_login.json()["access_token"].startswith("hevika_usr_")

    # 9. Existing user remains able to log in after new codes are generated or unused codes are revoked
    another_code = _create_code(admin_token, purpose="registration", max_uses=1)
    client.post(
        f"/api/v1/admin/access-codes/{another_code['id']}/revoke",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Rotate invite"},
    )
    client.post(
        f"/api/v1/admin/access-codes/{unused_code['id']}/regenerate",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={},
    )
    r_login_after = client.post(
        "/api/v1/auth/login",
        json={"email": user_email, "password": pw, "device_name": "Windows 11 PC"},
    )
    assert r_login_after.status_code == 200, r_login_after.text


def test_7_concurrent_single_use_registration_code_race_safety():
    admin_token, _ = _bootstrap_or_login_super_admin()
    race_code = _create_code(admin_token, purpose="registration", max_uses=1)
    plaintext = race_code["plaintext_code"]
    prefix = f"race_{uuid.uuid4().hex[:6]}"

    def _attempt(idx: int) -> tuple[int, str]:
        with TestClient(app) as local_client:
            resp = local_client.post(
                "/api/v1/auth/register",
                json={
                    "email": f"{prefix}_{idx}@example.com",
                    "password": "StrongRacePass!123",
                    "display_name": f"Race User {idx}",
                    "access_code": plaintext,
                },
            )
            return resp.status_code, resp.text

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_attempt, range(6)))

    statuses = [s for s, _ in results]
    assert statuses.count(201) == 1, f"Expected exactly 1 success in race, got {results}"
    assert all(s in (201, 409, 429) for s in statuses)

    conn = get_connection()
    try:
        user_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE email LIKE ?", (f"{prefix}_%",)
        ).fetchone()["cnt"]
        code_row = conn.execute(
            "SELECT uses_count FROM access_codes WHERE id = ?", (race_code["id"],)
        ).fetchone()
        assert int(user_cnt) == 1
        assert int(code_row["uses_count"]) == 1
    finally:
        conn.close()


def test_10_non_admin_cannot_generate_or_revoke_registration_codes():
    admin_token, _ = _bootstrap_or_login_super_admin()
    user_code = _create_code(admin_token, purpose="registration", max_uses=1)

    user_reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"ordinary_{uuid.uuid4().hex[:8]}@example.com",
            "password": "StrongUserPass!123",
            "display_name": "Ordinary User",
            "access_code": user_code["plaintext_code"],
        },
    )
    assert user_reg.status_code == 201
    user_token = user_reg.json()["access_token"]

    # Unauthenticated generate
    r_unauth = client.post(
        "/api/v1/admin/access-codes",
        json={"count": 1, "max_uses": 1, "purpose": "registration", "tier": "standard"},
    )
    assert r_unauth.status_code == 401

    # Ordinary user token (hevika_usr_) blocked
    r_user = client.post(
        "/api/v1/admin/access-codes",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"count": 1, "max_uses": 1, "purpose": "registration", "tier": "standard"},
    )
    assert r_user.status_code in (401, 403)

    # Ordinary user cannot revoke a registration code
    target_code = _create_code(admin_token, purpose="registration", max_uses=1)
    r_revoke = client.post(
        f"/api/v1/admin/access-codes/{target_code['id']}/revoke",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"reason": "Unauthorized attempt"},
    )
    assert r_revoke.status_code in (401, 403)

    # Viewer admin cannot create or revoke registration codes
    viewer_seed = _create_code(admin_token, purpose="registration", max_uses=1)
    viewer_email = f"viewer_{uuid.uuid4().hex[:6]}@example.com"
    client.post(
        "/api/v1/auth/register",
        json={
            "email": viewer_email,
            "password": "ViewerStrongPass!123",
            "display_name": "Viewer Admin",
            "access_code": viewer_seed["plaintext_code"],
        },
    )
    assign_res = client.post(
        "/api/v1/admin/administrators",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"email": viewer_email, "role": "viewer", "is_active": True},
    )
    assert assign_res.status_code == 200
    viewer_token = client.post(
        "/api/v1/admin/auth/login",
        json={"email": viewer_email, "password": "ViewerStrongPass!123"},
    ).json()["access_token"]

    assert (
        client.post(
            "/api/v1/admin/access-codes",
            headers={"Authorization": f"Bearer {viewer_token}"},
            json={"count": 1, "max_uses": 1, "purpose": "registration", "tier": "standard"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/access-codes/{target_code['id']}/revoke",
            headers={"Authorization": f"Bearer {viewer_token}"},
            json={"reason": "Viewer cannot revoke"},
        ).status_code
        == 403
    )


def test_11_purpose_separation_subscription_redemption_android_pairing_and_log_redaction():
    admin_token, _ = _bootstrap_or_login_super_admin()

    sub_code = _create_code(
        admin_token, purpose="subscription", max_uses=1, tier="pro", entitlements=["cloud_sync", "priority_ai"]
    )
    reg_code = _create_code(admin_token, purpose="registration", max_uses=1, tier="standard")

    # Subscription code cannot register a new user
    r_sub_on_reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"subreg_{uuid.uuid4().hex[:8]}@example.com",
            "password": "StrongUserPass!123",
            "display_name": "Wrong Purpose User",
            "access_code": sub_code["plaintext_code"],
        },
    )
    assert r_sub_on_reg.status_code == 403

    # Valid registration code creates user cleanly
    reg_ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"isolated_{uuid.uuid4().hex[:8]}@example.com",
            "password": "StrongUserPass!123",
            "display_name": "Isolated User",
            "access_code": reg_code["plaintext_code"],
        },
    )
    assert reg_ok.status_code == 201
    user_token = reg_ok.json()["access_token"]
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Fresh registration code cannot be redeemed via Stage 6 subscription endpoint
    reg_code_2 = _create_code(admin_token, purpose="registration", max_uses=1, tier="standard")
    r_reg_on_sub = client.post(
        "/api/v1/access-codes/redeem",
        headers=user_headers,
        json={"code": reg_code_2["plaintext_code"]},
    )
    assert r_reg_on_sub.status_code == 400

    # Real subscription code still works cleanly for authenticated user
    r_sub_ok = client.post(
        "/api/v1/access-codes/redeem",
        headers=user_headers,
        json={"code": sub_code["plaintext_code"]},
    )
    assert r_sub_ok.status_code == 200, r_sub_ok.text

    # Android temporary pairing ceremony stays unaffected
    p_start = client.post("/api/v1/pairing/start", headers=user_headers)
    assert p_start.status_code == 200
    p_data = p_start.json()["data"]
    assert p_data["qr_payload"].startswith("hevika://pair?")

    # Plaintext registration code is scrubbed by log redaction
    sample_log = f"Attempted register with access_code={reg_code['plaintext_code']} registration_code=HVK-AAAA-BBBB-CCCC"
    scrubbed = redact_sensitive_text(sample_log)
    assert reg_code["plaintext_code"] not in scrubbed
    assert "HVK-AAAA-BBBB-CCCC" not in scrubbed


def test_env_admin_dashboard_credentials_sync_login_and_rotation():
    """Verify ADMIN_EMAIL + ADMIN_PASSWORD in .env provision/update super_admin without manual bootstrap."""
    init_db()
    settings = get_settings()
    env_email = f"env_super_{uuid.uuid4().hex[:8]}@hevikafunds.in"
    env_pw_1 = "EnvSuperPass!123"
    env_pw_2 = "RotatedEnvPass!456"

    with patch.object(settings, "ADMIN_EMAIL", env_email), patch.object(
        settings, "ADMIN_PASSWORD", env_pw_1
    ), patch.object(settings, "ADMIN_DISPLAY_NAME", "Env Portal Admin"):
        # Bootstrap status reports initialized=True automatically after syncing .env admin
        status_res = client.get("/api/v1/admin/bootstrap/status")
        assert status_res.status_code == 200
        assert status_res.json()["initialized"] is True

        # Wrong password must still fail closed with 401
        bad_login = client.post(
            "/api/v1/admin/auth/login",
            json={"email": env_email, "password": "WrongPassword!999"},
        )
        assert bad_login.status_code == 401

        # Exact .env credentials authenticate into Admin Dashboard immediately
        good_login = client.post(
            "/api/v1/admin/auth/login",
            json={"email": env_email, "password": env_pw_1},
        )
        assert good_login.status_code == 200, good_login.text
        tok = good_login.json()["access_token"]
        assert tok.startswith("hvk_adm_")
        assert good_login.json()["admin"]["role"] == "super_admin"

        # Env-provisioned admin can generate registration codes right away
        code_res = _create_code(tok, purpose="registration", max_uses=1)
        assert code_res["plaintext_code"].startswith("HVK-")

    # Rotating ADMIN_PASSWORD in .env invalidates old password on next sync/login and accepts new one
    with patch.object(settings, "ADMIN_EMAIL", env_email), patch.object(
        settings, "ADMIN_PASSWORD", env_pw_2
    ), patch.object(settings, "ADMIN_DISPLAY_NAME", "Env Portal Admin"):
        old_pw_attempt = client.post(
            "/api/v1/admin/auth/login",
            json={"email": env_email, "password": env_pw_1},
        )
        assert old_pw_attempt.status_code == 401

        rotated_login = client.post(
            "/api/v1/admin/auth/login",
            json={"email": env_email, "password": env_pw_2},
        )
        assert rotated_login.status_code == 200, rotated_login.text

