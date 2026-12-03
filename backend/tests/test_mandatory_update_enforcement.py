"""Comprehensive tests for HEVIKA 48-hour mandatory update enforcement and admin security."""

from datetime import datetime, timedelta, timezone
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.db.database import get_connection
from app.main import app
from app.services.update_policy_service import UpdatePolicyService


def _restore_default_policies() -> None:
    """Clean up test rows from release_policies so static manifest defaults apply again."""
    conn = get_connection()
    try:
        conn.execute("DELETE FROM release_policies")
        conn.commit()
    finally:
        conn.close()


@pytest.fixture(autouse=True)
def clean_release_policies():
    _restore_default_policies()
    yield
    _restore_default_policies()


def test_48h_grace_window_optional_reminder_and_mandatory():
    """Verify exact transitions: 0-24h optional -> 24-48h reminder -> >=48h mandatory based on UTC release_published_at."""
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    UpdatePolicyService.publish_release(
        platform="windows",
        latest_version="0.5.0",
        minimum_supported_version="0.4.0",
        grace_period_hours=48.0,
        release_published_at=t0.isoformat(),
        filename="HEVIKA_AI_0.5.0_x64-setup.exe",
        size_bytes=180000000,
        sha256="A" * 64,
        download_url="https://ai.hevikafunds.in/downloads/HEVIKA_AI_0.5.0_x64-setup.exe",
        verified=True,
        signed=True,
        updated_by="test_admin",
    )

    # Hour 0 (optional)
    at_0 = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0)
    assert at_0["update_available"] is True
    assert at_0["enforcement_level"] == "optional"
    assert at_0["mandatory_update"] is False
    assert 47.9 <= at_0["hours_remaining"] <= 48.0

    # Hour 12 (still optional)
    at_12 = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0 + timedelta(hours=12))
    assert at_12["enforcement_level"] == "optional"
    assert at_12["mandatory_update"] is False

    # Hour 25 (prominent reminder window: 24h..48h)
    at_25 = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0 + timedelta(hours=25))
    assert at_25["enforcement_level"] == "reminder"
    assert at_25["mandatory_update"] is False
    assert 22.9 <= at_25["hours_remaining"] <= 23.1

    # Hour 48 (mandatory enforcement deadline reached)
    at_48 = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0 + timedelta(hours=48))
    assert at_48["enforcement_level"] == "mandatory"
    assert at_48["mandatory_update"] is True
    assert at_48["hours_remaining"] == 0.0

    # Client already on 0.5.0 is never blocked after 48h
    up_to_date = UpdatePolicyService.evaluate_update("windows", "0.5.0", now_utc=t0 + timedelta(hours=72))
    assert up_to_date["update_available"] is False
    assert up_to_date["mandatory_update"] is False
    assert up_to_date["enforcement_level"] == "none"


def test_critical_security_update_and_minimum_version_enforcement():
    """Verify critical_security_update enforces immediately and unsupported versions are blocked."""
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    UpdatePolicyService.publish_release(
        platform="android",
        latest_version="0.6.0",
        version_code=2,
        minimum_supported_version="0.5.0",
        grace_period_hours=48.0,
        critical_security_update=False,
        release_published_at=t0.isoformat(),
        filename="hevika-v0.6.0.apk",
        size_bytes=81564080,
        sha256="B" * 64,
        signature_thumbprint="1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
        download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
        verified=True,
        signed=True,
        updated_by="test_admin",
    )

    # 0.5.0 gets optional during first 24h; 0.4.0 (< min 0.5.0) is immediately mandatory
    res_supported = UpdatePolicyService.evaluate_update("android", "0.5.0", current_version_code=1, now_utc=t0 + timedelta(minutes=5))
    assert res_supported["enforcement_level"] == "optional"
    assert res_supported["mandatory_update"] is False
    assert res_supported["updater_eligible"] is True
    assert res_supported["version_code"] == 2

    res_unsupported = UpdatePolicyService.evaluate_update("android", "0.4.0", now_utc=t0 + timedelta(minutes=5))
    assert res_unsupported["enforcement_level"] == "mandatory"
    assert res_unsupported["mandatory_update"] is True

    # Flipping critical_security_update forces immediate mandatory even on 0.5.0
    UpdatePolicyService.update_policy_thresholds(
        platform="android",
        critical_security_update=True,
        updated_by="test_admin",
    )
    res_crit = UpdatePolicyService.evaluate_update("android", "0.5.0", now_utc=t0 + timedelta(minutes=10))
    assert res_crit["critical_security_update"] is True
    assert res_crit["enforcement_level"] == "mandatory"
    assert res_crit["mandatory_update"] is True


def test_withdrawn_release_replacement_and_downgrade_prevention():
    """Verify defective releases can be withdrawn/replaced and version downgrades are rejected."""
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    UpdatePolicyService.publish_release(
        platform="windows",
        latest_version="0.5.0",
        minimum_supported_version="0.4.0",
        release_published_at=t0.isoformat(),
        download_url="https://ai.hevikafunds.in/downloads/v0.5.0.exe",
        size_bytes=181324026,
        sha256="A" * 64,
        verified=True,
        signed=True,
    )

    # Direct downgrade rejected when active
    with pytest.raises(ValueError, match="downgrade"):
        UpdatePolicyService.publish_release(
            platform="windows",
            latest_version="0.4.5",
            minimum_supported_version="0.4.0",
        )

    # Withdraw defective 0.5.0 -> clients must NOT receive download URL or mandatory lock
    UpdatePolicyService.withdraw_release(platform="windows", reason="Installer regression in 0.5.0")
    after_withdraw = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0 + timedelta(hours=60))
    assert after_withdraw["withdrawn"] is True
    assert after_withdraw["mandatory_update"] is False
    assert after_withdraw["download_url"] is None

    # Replace withdrawn 0.5.0 with fixed 0.5.1
    UpdatePolicyService.publish_release(
        platform="windows",
        latest_version="0.5.1",
        minimum_supported_version="0.4.0",
        release_published_at=(t0 + timedelta(hours=61)).isoformat(),
        download_url="https://ai.hevikafunds.in/downloads/v0.5.1.exe",
        size_bytes=181324026,
        sha256="D" * 64,
        verified=True,
        signed=True,
    )
    replaced = UpdatePolicyService.evaluate_update("windows", "0.4.0", now_utc=t0 + timedelta(hours=62))
    assert replaced["withdrawn"] is False
    assert replaced["latest_version"] == "0.5.1"
    assert replaced["enforcement_level"] == "optional"

    # Client ahead of latest_version shows downgrade blocked
    ahead = UpdatePolicyService.evaluate_update("windows", "0.9.0", now_utc=t0 + timedelta(hours=62))
    assert ahead["is_downgrade_blocked"] is True
    assert ahead["update_available"] is False


@pytest.mark.asyncio
async def test_admin_endpoints_reject_ordinary_users_and_preserve_user_data(monkeypatch: pytest.MonkeyPatch):
    """Verify Stage 6 RBAC, legacy bypass removal, admin audit logs, and user conversation preservation."""
    import secrets
    from app.services.access_code_service import AccessCodeService
    from app.services.admin_service import AdminService
    from app.db.database import get_connection
    from app.api.v1.endpoints.updates import admin_limiter

    admin_limiter.reset()
    settings = get_settings()
    uid = uuid.uuid4().hex[:8]
    ordinary_email = f"user_{uid}@hevikafunds.in"
    limited_admin_email = f"limited_adm_{uid}@hevikafunds.in"
    super_email = f"super_rel_{uid}@hevikafunds.in"
    super_pw = "SuperRelAdmin!99" + secrets.token_hex(4)

    monkeypatch.setattr(settings, "ADMIN_EMAIL", super_email)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", super_pw)
    monkeypatch.setattr(settings, "UPDATE_ADMIN_SECRET", "legacy-secret-must-not-work")
    monkeypatch.setattr(settings, "UPDATE_ADMIN_EMAILS", [ordinary_email])
    AdminService.sync_env_admin_account()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok_code, _, code_msg, code_payload = AccessCodeService.create_access_codes(
            count=2,
            max_uses=1,
            purpose="registration",
            tier="standard",
            entitlements=[],
            expires_in_hours=24,
            expires_at=None,
            description="Mandatory update test registration",
            admin_ctx={"admin_id": "adm_test", "user_id": "usr_test", "email": "admin@hevikafunds.in", "role": "super_admin"},
        )
        assert ok_code and code_payload, code_msg
        reg_code_1 = code_payload["codes"][0]["plaintext_code"]
        reg_code_2 = code_payload["codes"][1]["plaintext_code"]

        # Register ordinary user (even though listed in legacy UPDATE_ADMIN_EMAILS!)
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": ordinary_email,
                "password": "StrongPassword!99",
                "display_name": "Regular User",
                "access_code": reg_code_1,
            },
        )
        assert reg.status_code == 201
        user_token = reg.json()["access_token"]

        # Register a second user to be promoted to non-super_admin role ('admin' lacks settings:manage)
        reg_lim = await client.post(
            "/api/v1/auth/register",
            json={
                "email": limited_admin_email,
                "password": "StrongPassword!99",
                "display_name": "Limited Admin",
                "access_code": reg_code_2,
            },
        )
        assert reg_lim.status_code == 201

        conv = await client.post(
            "/api/v1/ai/conversations",
            headers={"Authorization": f"Bearer {user_token}"},
            json={"title": "Keep My History Safe", "model": "openai/gpt-oss-120b"},
        )
        assert conv.status_code in (200, 201)
        conv_id = conv.json()["id"]

        # 1. Unauthenticated admin call -> 401
        unauth = await client.post(
            "/api/v1/updates/admin/withdraw",
            json={"platform": "windows", "reason": "hack"},
        )
        assert unauth.status_code == 401

        # 2. Ordinary user token (even if email matched legacy UPDATE_ADMIN_EMAILS) -> 403
        user_attempt = await client.post(
            "/api/v1/updates/admin/publish",
            headers={"Authorization": f"Bearer {user_token}"},
            json={"platform": "windows", "latest_version": "0.9.9"},
        )
        assert user_attempt.status_code == 403

        # 3. Legacy X-Admin-Secret bypass removed -> 401 (no hvk_adm_ Bearer session)
        legacy_secret = await client.put(
            "/api/v1/updates/admin/policy",
            headers={"X-Admin-Secret": "legacy-secret-must-not-work"},
            json={"platform": "windows", "critical_security_update": True},
        )
        assert legacy_secret.status_code == 401

        # Sign in as super_admin -> receives hvk_adm_ token with settings:manage
        super_login = await client.post(
            "/api/v1/admin/auth/login",
            json={"email": super_email, "password": super_pw},
        )
        assert super_login.status_code == 200
        super_token = super_login.json()["access_token"]
        assert super_token.startswith("hvk_adm_")

        # Grant 'admin' role (not super_admin) and verify 403 on updates admin endpoints
        grant_res = await client.post(
            "/api/v1/admin/administrators",
            headers={"Authorization": f"Bearer {super_token}"},
            json={"email": limited_admin_email, "role": "admin"},
        )
        assert grant_res.status_code == 200
        lim_login = await client.post(
            "/api/v1/admin/auth/login",
            json={"email": limited_admin_email, "password": "StrongPassword!99"},
        )
        assert lim_login.status_code == 200
        lim_token = lim_login.json()["access_token"]
        lim_attempt = await client.post(
            "/api/v1/updates/admin/publish",
            headers={"Authorization": f"Bearer {lim_token}"},
            json={"platform": "windows", "latest_version": "0.9.9"},
        )
        assert lim_attempt.status_code == 403

        # 4. Super Admin publishes release -> succeeds, writes admin_audit_logs, & preserves user conversation
        old_pub = (datetime.now(timezone.utc) - timedelta(hours=50)).isoformat()
        admin_pub = await client.post(
            "/api/v1/updates/admin/publish",
            headers={"Authorization": f"Bearer {super_token}"},
            json={
                "platform": "windows",
                "latest_version": "0.5.0",
                "minimum_supported_version": "0.4.0",
                "release_published_at": old_pub,
                "download_url": "https://ai.hevikafunds.in/downloads/HEVIKA_0.5.0.exe",
                "size_bytes": 181324026,
                "sha256": "C" * 64,
                "verified": True,
                "signed": True,
            },
        )
        assert admin_pub.status_code == 200, admin_pub.text

        # Reject invalid debug cert on Android release endpoint -> 400 + release_publish_rejected audit log
        bad_android_pub = await client.post(
            "/api/v1/updates/admin/publish",
            headers={"Authorization": f"Bearer {super_token}"},
            json={
                "platform": "android",
                "latest_version": "0.6.0",
                "version_code": 2,
                "minimum_supported_version": "0.5.0",
                "release_published_at": old_pub,
                "download_url": "https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
                "size_bytes": 81564080,
                "sha256": "E" * 64,
                "signature_thumbprint": "FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C",
                "verified": True,
                "signed": True,
            },
        )
        assert bad_android_pub.status_code == 400

        conn = get_connection()
        try:
            pub_audits = conn.execute(
                "SELECT action, target_id, success FROM admin_audit_logs WHERE actor_email = ? ORDER BY created_at DESC",
                (super_email,),
            ).fetchall()
            actions = [(r["action"], r["target_id"], r["success"]) for r in pub_audits]
            assert ("release_published", "windows", 1) in actions
            assert ("release_publish_rejected", "android", 0) in actions
        finally:
            conn.close()

        chk = await client.get(
            "/api/v1/updates/check",
            params={"platform": "windows", "current_version": "0.4.0"},
        )
        assert chk.status_code == 200
        assert chk.json()["mandatory_update"] is True
        assert chk.json()["enforcement_level"] == "mandatory"

        # User data must still be completely intact
        conv_after = await client.get(
            f"/api/v1/ai/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert conv_after.status_code == 200
        assert conv_after.json()["title"] == "Keep My History Safe"

        await client.delete(
            f"/api/v1/ai/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {user_token}"},
        )


def test_unsigned_windows_release_keeps_download_url_but_blocks_mandatory_updater():
    """Verify SHA-256 verified unsigned Windows package is downloadable without enabling mandatory auto-install."""
    old_pub = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    UpdatePolicyService.publish_release(
        platform="windows",
        latest_version="0.5.0",
        minimum_supported_version="0.4.0",
        release_published_at=old_pub.isoformat(),
        download_url="https://github.com/hemanthragipindi/New-folder/releases/download/v1.0.0/HEVIKA.AI_0.4.0_x64-setup.exe",
        size_bytes=181324026,
        sha256="3" * 64,
        verified=True,
        signed=False,
        updated_by="release_pipeline",
    )

    manifest = UpdatePolicyService.get_full_manifest()
    assert manifest["windows"]["verified"] is True
    assert manifest["windows"]["signed"] is False
    assert manifest["windows"]["updater_eligible"] is False
    assert manifest["windows"]["download_url"] is not None

    eval_res = UpdatePolicyService.evaluate_update(
        "windows",
        "0.4.0",
        now_utc=old_pub + timedelta(hours=72),
    )
    assert eval_res["update_available"] is True
    assert eval_res["verified"] is True
    assert eval_res["signed"] is False
    assert eval_res["updater_eligible"] is False
    assert eval_res["mandatory_update"] is False
    assert eval_res["enforcement_level"] == "reminder"


def test_android_debug_or_unsigned_release_never_enables_updater():
    """Verify release metadata rejects debug-signed/unsigned/invalid Android APK publishes and guards legacy rows."""
    from app.db.database import get_connection

    old_pub = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)

    # Debug certificate APK must be rejected on publish
    with pytest.raises(ValueError, match="Debug-signed Android APKs"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="0.6.0",
            version_code=2,
            minimum_supported_version="0.5.0",
            release_published_at=old_pub.isoformat(),
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=81564080,
            sha256="4" * 64,
            signature_thumbprint="FA:C6:17:45:DC:09:03:78:6F:B9:ED:E6:2A:96:2B:39:9F:73:48:F0:BB:6F:89:9B:83:32:66:75:91:03:3B:9C",
            verified=True,
            signed=True,
            updated_by="release_pipeline",
        )

    # Unsigned verified Android APK must be rejected on publish
    with pytest.raises(ValueError, match="production-signed"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="0.6.0",
            version_code=2,
            minimum_supported_version="0.5.0",
            release_published_at=old_pub.isoformat(),
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=81564080,
            sha256="4" * 64,
            verified=True,
            signed=False,
            updated_by="release_pipeline",
        )

    # Wrong certificate, invalid SHA-256, and zero byte size must also be rejected
    with pytest.raises(ValueError, match="pinned production identity"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="0.6.0",
            version_code=2,
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=81564080,
            sha256="4" * 64,
            signature_thumbprint="AA" * 32,
            verified=True,
            signed=True,
        )

    with pytest.raises(ValueError, match="SHA-256"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="0.6.0",
            version_code=2,
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=81564080,
            sha256="not-a-hash",
            signature_thumbprint="1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
            verified=True,
            signed=True,
        )

    with pytest.raises(ValueError, match="size_bytes"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="0.6.0",
            version_code=2,
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=0,
            sha256="4" * 64,
            signature_thumbprint="1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
            verified=True,
            signed=True,
        )

    with pytest.raises(ValueError, match="Invalid latest_version"):
        UpdatePolicyService.publish_release(
            platform="android",
            latest_version="invalid-ver",
            version_code=2,
            download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
            size_bytes=81564080,
            sha256="4" * 64,
            signature_thumbprint="1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
            verified=True,
            signed=True,
        )

    # Defense-in-depth: even if a legacy DB row has debug cert stored, updater_eligible stays False
    UpdatePolicyService.publish_release(
        platform="android",
        latest_version="0.6.0",
        version_code=2,
        minimum_supported_version="0.5.0",
        release_published_at=old_pub.isoformat(),
        download_url="https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk",
        size_bytes=81564080,
        sha256="4" * 64,
        signature_thumbprint="1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
        verified=True,
        signed=True,
    )
    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE release_policies
            SET signature_thumbprint = 'FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C',
                mandatory_after = ?
            WHERE platform = 'android'
            """,
            ((old_pub + timedelta(hours=48)).isoformat(),),
        )
        conn.commit()
    finally:
        conn.close()

    manifest = UpdatePolicyService.get_full_manifest()
    assert manifest["android"]["updater_eligible"] is False

    eval_res = UpdatePolicyService.evaluate_update(
        "android",
        "0.5.0",
        now_utc=old_pub + timedelta(hours=72),
    )
    assert eval_res["updater_eligible"] is False
    assert eval_res["mandatory_update"] is False
    assert eval_res["enforcement_level"] == "reminder"
