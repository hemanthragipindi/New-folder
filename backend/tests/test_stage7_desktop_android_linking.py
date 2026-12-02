"""Stage 7 Integration Tests: Desktop-Android WhatsApp-style Linking, Ownership, and Companion Auth."""

import sys
from pathlib import Path
from fastapi.testclient import TestClient
import pytest

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.main import app
from app.db.database import init_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def ensure_db():
    init_db()


def _register_desktop_user(email: str, display_name: str = "Desktop Owner") -> dict:
    from app.services.access_code_service import AccessCodeService
    ok_c, _, msg_c, pl_c = AccessCodeService.create_access_codes(
        count=1,
        max_uses=1,
        purpose="registration",
        tier="standard",
        entitlements=[],
        expires_in_hours=24,
        expires_at=None,
        description="Stage 7 desktop test registration",
        admin_ctx={"admin_id": "adm_test", "user_id": "usr_test", "email": "admin@hevikafunds.in", "role": "super_admin"},
    )
    assert ok_c and pl_c, msg_c
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "display_name": display_name,
            "device_name": "Windows Desktop",
            "device_type": "windows",
            "access_code": pl_c["codes"][0]["plaintext_code"],
        },
    )
    if resp.status_code in (200, 201):
        return resp.json()
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "device_name": "Windows Desktop",
            "device_type": "windows",
        },
    )
    assert login.status_code == 200, login.text
    return login.json()


def test_desktop_owned_pairing_ceremony_device_info_chat_and_revocation():
    owner = _register_desktop_user("stage7_owner_a@example.com", "Owner A")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}

    other_owner = _register_desktop_user("stage7_owner_b@example.com", "Owner B")
    other_headers = {"Authorization": f"Bearer {other_owner['access_token']}"}

    # 1. Owner A starts pairing ceremony on Desktop
    start = client.post("/api/v1/pairing/start", headers=owner_headers)
    assert start.status_code == 200, start.text
    start_data = start.json()["data"]
    assert start_data["qr_payload"].startswith("hevika://pair?")
    assert len(start_data["session_code"]) == 6

    # 2. Android requests link via scanned QR code + qr_token (unauthenticated device)
    req = client.post(
        "/api/v1/pairing/request",
        json={
            "session_code": start_data["session_code"],
            "qr_token": start_data["qr_token"],
            "device_name": "Stage7 Pixel 9",
            "device_type": "android",
        },
    )
    assert req.status_code == 200, req.text
    req_json = req.json()
    assert req_json["success"] is True
    session_id = req_json["data"]["session_id"]

    # 3. Cross-account isolation: Owner B must NOT see or approve Owner A's pending request
    b_pending = client.get("/api/v1/pairing/pending", headers=other_headers)
    assert b_pending.status_code == 200
    assert all(p["session_id"] != session_id for p in b_pending.json()["data"])

    b_decide = client.post(
        "/api/v1/pairing/approve",
        headers=other_headers,
        json={"session_id": session_id, "approved": True},
    )
    assert b_decide.status_code in (400, 403, 404)

    # 4. Owner A sees pending request and approves
    a_pending = client.get("/api/v1/pairing/pending", headers=owner_headers)
    assert a_pending.status_code == 200
    assert any(p["session_id"] == session_id for p in a_pending.json()["data"])

    approve = client.post(
        "/api/v1/pairing/approve",
        headers=owner_headers,
        json={"session_id": session_id, "approved": True},
    )
    assert approve.status_code == 200, approve.text

    # 5. Android polls status once and receives active hvk_dev_ token
    poll1 = client.get(f"/api/v1/pairing/check/{session_id}")
    assert poll1.status_code == 200
    poll_data = poll1.json()["data"]
    assert poll_data["status"] == "approved"
    assert poll_data["auth_token"].startswith("hvk_dev_")
    device_token = poll_data["auth_token"]
    device_id = poll_data["device_id"]

    # 6. Paired Android device must verify active identity via GET /api/v1/pairing/device
    dev_headers = {"Authorization": f"Bearer {device_token}"}
    dev_info = client.get("/api/v1/pairing/device", headers=dev_headers)
    assert dev_info.status_code == 200, dev_info.text
    dev_payload = dev_info.json()["data"]
    assert dev_payload["device_id"] == device_id
    assert dev_payload["owner_id"] == owner["user"]["id"]

    # 7. Paired Android device cannot access Desktop pairing management endpoints (/start)
    forbidden_start = client.post("/api/v1/pairing/start", headers=dev_headers)
    assert forbidden_start.status_code == 403

    # 8. Paired Android device CAN query tenant-scoped sync pull
    sync_pull = client.get(
        f"/api/v1/sync/pull?device_id={device_id}",
        headers=dev_headers,
    )
    assert sync_pull.status_code == 200, sync_pull.text

    # 9. Cross-owner revocation fails, same-owner revocation succeeds immediately
    rev_other = client.delete(f"/api/v1/pairing/devices/{device_id}", headers=other_headers)
    assert rev_other.status_code in (403, 404)

    rev_owner = client.delete(f"/api/v1/pairing/devices/{device_id}", headers=owner_headers)
    assert rev_owner.status_code == 200, rev_owner.text

    # 10. Revoked device token is immediately rejected by /pairing/device and /sync/pull
    dev_info_after = client.get("/api/v1/pairing/device", headers=dev_headers)
    assert dev_info_after.status_code in (401, 403)

    sync_after = client.get(
        f"/api/v1/sync/pull?device_id={device_id}",
        headers=dev_headers,
    )
    assert sync_after.status_code in (401, 403)


def test_desktop_can_cancel_pairing_session_before_mobile_submits():
    owner = _register_desktop_user("stage7_cancel_owner@example.com", "Cancel Owner")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    start = client.post("/api/v1/pairing/start", headers=headers)
    assert start.status_code == 200
    data = start.json()["data"]

    cancel = client.post(f"/api/v1/pairing/cancel/{data['session_id']}", headers=headers)
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["data"]["session_id"] == data["session_id"]

    check = client.get(f"/api/v1/pairing/check/{data['session_id']}")
    assert check.status_code == 200
    assert check.json()["data"]["status"] in ("cancelled", "expired")

    req = client.post(
        "/api/v1/pairing/request",
        json={
            "session_code": data["session_code"],
            "qr_token": data["qr_token"],
            "device_name": "Late Phone",
            "device_type": "android",
        },
    )
    assert req.status_code in (200, 400, 404)
    if req.status_code == 200:
        assert req.json()["success"] is False


def test_manual_pin_linking_and_chat_auth_for_paired_companion():
    owner = _register_desktop_user("stage7_pin_owner@example.com", "PIN Owner")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    start = client.post("/api/v1/pairing/start", headers=headers).json()["data"]

    # Manual 6-digit PIN flow sends qr_token="MANUAL"
    req = client.post(
        "/api/v1/pairing/request",
        json={
            "session_code": start["session_code"],
            "qr_token": "MANUAL",
            "device_name": "Manual Code Android",
            "device_type": "android",
        },
    )
    assert req.status_code == 200
    req_json = req.json()
    assert req_json["success"] is True
    session_id = req_json["data"]["session_id"]

    approve = client.post(
        "/api/v1/pairing/approve",
        headers=headers,
        json={"session_id": session_id, "approved": True},
    )
    assert approve.status_code == 200

    poll = client.get(f"/api/v1/pairing/check/{session_id}").json()["data"]
    dev_token = poll["auth_token"]

    # Device token is accepted by inspect_auth_header / conversations endpoint (owner-isolated)
    conv_resp = client.get(
        "/api/v1/ai/conversations",
        headers={"Authorization": f"Bearer {dev_token}"},
    )
    assert conv_resp.status_code == 200, conv_resp.text
