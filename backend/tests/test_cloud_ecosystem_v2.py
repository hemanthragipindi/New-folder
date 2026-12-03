"""End-to-end verification tests for HEVIKA Cloud Auth, Ownership Isolation, Updates, and WakeWord."""

import base64
import uuid
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.access_code_service import AccessCodeService
from app.services.wakeword_service import WakeWordService, OPENWAKEWORD_AVAILABLE


def _test_reg_code() -> str:
    ok, _, msg, payload = AccessCodeService.create_access_codes(
        count=1,
        max_uses=1,
        purpose="registration",
        tier="standard",
        entitlements=[],
        expires_in_hours=24,
        expires_at=None,
        description="Cloud ecosystem v2 test registration",
        admin_ctx={"admin_id": "adm_test", "user_id": "usr_test", "email": "admin@hevikafunds.in", "role": "super_admin"},
    )
    assert ok and payload, msg
    return payload["codes"][0]["plaintext_code"]


@pytest.mark.asyncio
async def test_auth_registration_login_devices_sessions_and_isolation():
    """Verify full user lifecycle, device ownership, and cross-user conversation isolation."""
    uid = uuid.uuid4().hex[:8]
    email_a = f"alice_{uid}@hevikafunds.in"
    email_b = f"bob_{uid}@hevikafunds.in"
    password = "StrongTestPassword!99"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Register User A
        reg_a = await client.post(
            "/api/v1/auth/register",
            json={
                "email": email_a,
                "password": password,
                "display_name": "Alice Test",
                "device_name": "Alice Windows PC",
                "device_type": "windows",
                "app_version": "0.4.0",
                "access_code": _test_reg_code(),
            },
        )
        assert reg_a.status_code == 201, reg_a.text
        data_a = reg_a.json()
        assert data_a["success"] is True
        token_a = data_a["access_token"]
        assert token_a.startswith("hevika_usr_")
        device_a_id = data_a["device_id"]

        # 2. Register User B
        reg_b = await client.post(
            "/api/v1/auth/register",
            json={
                "email": email_b,
                "password": password,
                "display_name": "Bob Test",
                "device_name": "Bob Android",
                "device_type": "android",
                "app_version": "0.5.0",
                "access_code": _test_reg_code(),
            },
        )
        assert reg_b.status_code == 201, reg_b.text
        token_b = reg_b.json()["access_token"]

        # 3. Verify /auth/me for User A
        me_a = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_a}"})
        assert me_a.status_code == 200
        assert me_a.json()["user"]["email"] == email_a

        # 4. User A creates a conversation; User B must NOT see or access it
        conv_res = await client.post(
            "/api/v1/ai/conversations",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"title": f"Alice Secret {uid}", "model": "openai/gpt-oss-120b"},
        )
        assert conv_res.status_code in (200, 201), conv_res.text
        conv_id = conv_res.json()["id"]

        list_a = await client.get(
            "/api/v1/ai/conversations",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert list_a.status_code == 200
        assert any(c["id"] == conv_id for c in list_a.json())

        list_b = await client.get(
            "/api/v1/ai/conversations",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert list_b.status_code == 200
        assert not any(c["id"] == conv_id for c in list_b.json())

        get_b_forbidden = await client.get(
            f"/api/v1/ai/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert get_b_forbidden.status_code == 404

        del_b_forbidden = await client.delete(
            f"/api/v1/ai/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert del_b_forbidden.status_code == 404

        # 5. User B cannot delete User A's device
        rm_b_dev = await client.delete(
            f"/api/v1/auth/devices/{device_a_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert rm_b_dev.status_code == 404

        # 6. User A can register a second device & sign in on another session
        login_a = await client.post(
            "/api/v1/auth/login",
            json={
                "email": email_a,
                "password": password,
                "device_name": "Alice Phone",
                "device_type": "android",
            },
        )
        assert login_a.status_code == 200
        token_a2 = login_a.json()["access_token"]

        sessions_a = await client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {token_a2}"},
        )
        assert sessions_a.status_code == 200
        assert sessions_a.json()["count"] >= 2

        # 7. Revoke session via /auth/logout and verify token rejection
        logout_res = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_a2}"},
        )
        assert logout_res.status_code == 200
        after_logout = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_a2}"},
        )
        assert after_logout.status_code == 401

        # Clean up Alice conversation
        del_a = await client.delete(
            f"/api/v1/ai/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert del_a.status_code == 200


@pytest.mark.asyncio
async def test_health_and_models_contract_endpoints():
    """Verify /health, /api/v1/health, and /api/v1/ai/models contract alignment."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_root = await client.get("/health")
        assert r_root.status_code == 200
        assert r_root.json()["status"] == "healthy"

        r_v1 = await client.get("/api/v1/health")
        assert r_v1.status_code == 200
        assert r_v1.json()["status"] == "healthy"

        r_models = await client.get("/api/v1/ai/models")
        assert r_models.status_code == 200
        names = [m["name"] for m in r_models.json()["models"]]
        assert "openai/gpt-oss-120b" in names


@pytest.mark.asyncio
async def test_updates_manifest_and_check_endpoints():
    """Verify release manifest structure and safe update check gating."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        m_res = await client.get("/api/v1/updates/manifest")
        assert m_res.status_code == 200
        m_data = m_res.json()
        assert m_data["success"] is True
        manifest = m_data["manifest"]
        assert "windows" in manifest and "android" in manifest
        assert manifest["android"]["filename"].endswith(".apk")

        chk = await client.get(
            "/api/v1/updates/check",
            params={"platform": "windows", "current_version": "0.1.0"},
        )
        assert chk.status_code == 200
        chk_data = chk.json()
        assert chk_data["update_available"] is True
        if not chk_data["verified"]:
            assert chk_data["download_url"] is None


@pytest.mark.asyncio
async def test_local_intent_evaluate_loopback_enforced():
    """Ensure local Windows intent evaluation works on loopback and blocks forwarded remote callers."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok_res = await client.post(
            "/api/v1/system/actions/evaluate",
            json={"message": "just a regular conversational question"},
        )
        assert ok_res.status_code == 200
        assert ok_res.json()["matched"] is False

        blocked_res = await client.post(
            "/api/v1/system/actions/evaluate",
            headers={"x-forwarded-for": "203.0.113.55"},
            json={"message": "open calculator"},
        )
        assert blocked_res.status_code == 403


def test_wakeword_atomic_rollback_and_genuine_models():
    """Verify openWakeWord model catalog, atomic rollback on invalid model, and reset."""
    status = WakeWordService.get_status()
    assert status.engine is not None
    assert len(status.available_models) >= 1

    # Invalid custom model must fail and leave current valid model untouched
    prev_model = status.active_model
    ok, msg, rolled_back = WakeWordService.apply_configuration(
        enabled=False,
        active_model="nonexistent_model_xyz",
        persist=False,
    )
    assert ok is False
    assert rolled_back.active_model == prev_model

    # Loud non-speech PCM should NOT falsely trigger wake word when openWakeWord ONNX is loaded
    if OPENWAKEWORD_AVAILABLE:
        pcm = (np.ones(16000, dtype=np.int16) * 20000).tobytes()
        det = WakeWordService.detect_chunk_base64(base64.b64encode(pcm).decode("ascii"))
        assert det.detected is False

    reset_status = WakeWordService.reset_to_defaults()
    assert reset_status.active_model == "hey_jarvis"
    assert reset_status.wake_phrase == "Hey HEVIKA"


@pytest.mark.asyncio
async def test_cloud_desktop_tauri_cors_and_chat_streaming_flow(monkeypatch: pytest.MonkeyPatch):
    """Verify Windows Tauri http://tauri.localhost CORS preservation and full Cloud AI chat/streaming flow."""
    from pathlib import Path
    from unittest.mock import AsyncMock, patch
    from app.config import Settings, get_settings
    from app.services.groq_service import GroqService

    # 1. Simulating Render ALLOWED_ORIGINS override without http://tauri.localhost must still preserve Tauri origins
    overridden = Settings(
        CLOUD_MODE=True,
        ALLOWED_ORIGINS=["https://ai.hevikafunds.in", "https://tauri.localhost"],
    )
    cors_list = overridden.effective_cors_origins()
    assert "http://tauri.localhost" in cors_list
    assert "https://tauri.localhost" in cors_list
    assert "tauri://localhost" in cors_list
    assert "https://ai.hevikafunds.in" in cors_list

    render_yaml_path = Path(__file__).resolve().parents[2] / "render.yaml"
    if render_yaml_path.exists():
        assert "http://tauri.localhost" in render_yaml_path.read_text(encoding="utf-8")

    # 2. Verify live ASGI middleware honors http://tauri.localhost preflight on Cloud AI endpoints
    async with AsyncClient(transport=ASGITransport(app=app, client=("127.0.0.1", 50000)), base_url="http://127.0.0.1:8000") as client:
        for path in ("/api/v1/ai/conversations", "/api/v1/ai/chat/stream", "/api/v1/updates/check"):
            preflight = await client.options(
                path,
                headers={
                    "Origin": "http://tauri.localhost",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert preflight.status_code == 200
            assert preflight.headers.get("access-control-allow-origin") == "http://tauri.localhost"

        blocked_preflight = await client.options(
            "/api/v1/ai/conversations",
            headers={
                "Origin": "https://evil-origin.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert blocked_preflight.headers.get("access-control-allow-origin") != "https://evil-origin.example"

    # 3. Full Cloud Mode chat, Groq response, SSE streaming, persistence, and 401 failure handling
    settings = get_settings()
    orig_cloud = settings.CLOUD_MODE
    orig_provider = settings.AI_PROVIDER
    orig_key = settings.GROQ_API_KEY
    settings.CLOUD_MODE = True
    settings.AI_PROVIDER = "groq"
    settings.GROQ_API_KEY = "gsk_test_mock_key_only"

    uid = uuid.uuid4().hex[:8]
    email = f"cloudchat_{uid}@hevikafunds.in"

    async def _fake_stream(*args, **kwargs):
        yield "Hello "
        yield "from Groq"

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/api/v1/info")).status_code == 200
            assert (await client.post("/api/v1/ai/conversations", json={"title": "Unauth"})).status_code == 401

            reg = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "password": "StrongTestPassword!99",
                    "display_name": "Cloud Chat User",
                    "device_name": "Windows Desktop",
                    "device_type": "windows",
                    "app_version": "0.4.0",
                    "access_code": _test_reg_code(),
                },
            )
            assert reg.status_code == 201, reg.text
            hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}", "Origin": "http://tauri.localhost"}

            created = await client.post(
                "/api/v1/ai/conversations",
                headers=hdrs,
                json={"title": "Desktop Cloud Chat", "model": "openai/gpt-oss-120b"},
            )
            assert created.status_code == 201, created.text
            conv_id = created.json()["id"]

            listed = await client.get("/api/v1/ai/conversations", headers=hdrs)
            assert listed.status_code == 200
            assert any(c["id"] == conv_id for c in listed.json())

            with patch.object(GroqService, "chat", new=AsyncMock(return_value="Sync Groq reply")):
                sync_res = await client.post(
                    "/api/v1/ai/chat",
                    headers=hdrs,
                    json={"conversation_id": conv_id, "message": "Ping sync", "client_message_id": f"sync_{uid}"},
                )
            assert sync_res.status_code == 200, sync_res.text
            assert sync_res.json()["response"] == "Sync Groq reply"

            with patch.object(GroqService, "chat_stream", new=_fake_stream):
                stream_res = await client.post(
                    "/api/v1/ai/chat/stream",
                    headers=hdrs,
                    json={"conversation_id": conv_id, "message": "Ping stream", "client_message_id": f"str_{uid}"},
                )
            assert stream_res.status_code == 200
            assert "text/event-stream" in stream_res.headers.get("content-type", "")
            sse_text = stream_res.text
            assert '"type": "start"' in sse_text
            assert '"type": "chunk"' in sse_text
            assert '"type": "done"' in sse_text
            assert "Hello from Groq" in sse_text

            detail = await client.get(f"/api/v1/ai/conversations/{conv_id}", headers=hdrs)
            assert detail.status_code == 200
            contents = [m["content"] for m in detail.json()["messages"]]
            assert "Ping sync" in contents
            assert "Sync Groq reply" in contents
            assert "Ping stream" in contents
            assert "Hello from Groq" in contents

            await client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=hdrs)
    finally:
        settings.CLOUD_MODE = orig_cloud
        settings.AI_PROVIDER = orig_provider
        settings.GROQ_API_KEY = orig_key
