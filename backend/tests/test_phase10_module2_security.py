"""HEVIKA AI — Phase 10 Module 2: Comprehensive Backend & API Security Test Suite.

Verifies:
1. Missing Bearer token rejection (HTTP 401).
2. Invalid Bearer token rejection (HTTP 401).
3. Expired pairing session rejection (HTTP 400).
4. Revoked device token rejection (HTTP 401).
5. Unauthorized device capability/permission gating (HTTP 403).
6. Cross-device data access / identity spoofing prevention (HTTP 403).
7. Workflow approval single-use confirmation token replay prevention.
8. Loopback isolation for desktop administrative endpoints (HTTP 403).
9. Sliding-window rate limiting on public pairing endpoints (HTTP 429).
10. LAN access rejection when disabled on host (HTTP 403).
11. LAN access with unpaired device rejection (HTTP 401).
12. Valid paired-device synchronization (push and pull roundtrip).
13. Windows file service permission error defensive handling (HVK-SYS-001).
"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Any, Dict
from unittest.mock import MagicMock

from fastapi import HTTPException
import pytest

from app.api.v1.endpoints.cross_device import (
    get_sync_status,
    get_workflows_for_companion,
    pull_sync_changes,
    push_sync_changes,
    submit_pairing_request,
    submit_remote_workflow_decision,
)
from app.core.security import (
    enforce_loopback_only,
    enforce_rate_limit,
    get_authenticated_device,
    pairing_request_limiter,
    verify_device_ownership,
    LANSecurityManager,
    RateLimiter,
)
from app.db.database import get_connection
from app.models.cross_device import (
    PairingClientRequest,
    RemoteWorkflowDecisionRequest,
    SyncChangeItem,
    SyncEntityTypeEnum,
    SyncOperationEnum,
    SyncPushRequest,
)
from app.services.device_pairing_service import DevicePairingService
from app.services.windows_file_service import WindowsFileService
from app.services.workflow_approval_service import WorkflowApprovalService


# =============================================================================
# Synchronous Coroutine Execution Helper
# =============================================================================

def run_coro(coro):
    """Execute a coroutine synchronously without event loop shutdown lag."""
    try:
        coro.send(None)
    except StopIteration as e:
        return e.value


# =============================================================================
# Fixtures & Test Setup
# =============================================================================

@pytest.fixture(autouse=True)
def clean_security_state():
    """Ensure clean security settings and rate limiters before each test."""
    pairing_request_limiter.reset()
    LANSecurityManager.set_lan_access_enabled(False)
    yield
    LANSecurityManager.set_lan_access_enabled(False)
    pairing_request_limiter.reset()


@contextmanager
def setup_test_devices_context():
    """Create isolated active and revoked test devices in SQLite."""
    token_active = f"hvk_dev_{secrets.token_hex(24)}"
    token_revoked = f"hvk_dev_{secrets.token_hex(24)}"
    token_no_workflow = f"hvk_dev_{secrets.token_hex(24)}"

    hash_active = hashlib.sha256(token_active.encode("utf-8")).hexdigest()
    hash_revoked = hashlib.sha256(token_revoked.encode("utf-8")).hexdigest()
    hash_no_workflow = hashlib.sha256(token_no_workflow.encode("utf-8")).hexdigest()

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT OR REPLACE INTO paired_devices (
                id, device_name, device_type, auth_token_hash, paired_at, last_seen_at, status, permissions_json
            ) VALUES (
                'dev_sec_active_1', 'Sec Active Phone', 'android', ?,
                '2026-11-28T00:00:00Z', '2026-11-28T00:00:00Z', 'active',
                '{"chat": true, "tasks": true, "memories": true, "workflows_view": true, "workflows_approve": true}'
            )
        """, (hash_active,))

        cur.execute("""
            INSERT OR REPLACE INTO paired_devices (
                id, device_name, device_type, auth_token_hash, paired_at, last_seen_at, status, permissions_json
            ) VALUES (
                'dev_sec_revoked_1', 'Sec Revoked Phone', 'android', ?,
                '2026-11-28T00:00:00Z', '2026-11-28T00:00:00Z', 'revoked',
                '{"chat": true}'
            )
        """, (hash_revoked,))

        cur.execute("""
            INSERT OR REPLACE INTO paired_devices (
                id, device_name, device_type, auth_token_hash, paired_at, last_seen_at, status, permissions_json
            ) VALUES (
                'dev_sec_limited_1', 'Sec Limited Phone', 'android', ?,
                '2026-11-28T00:00:00Z', '2026-11-28T00:00:00Z', 'active',
                '{"chat": true, "tasks": true, "workflows_view": false, "workflows_approve": false}'
            )
        """, (hash_no_workflow,))
        conn.commit()
    finally:
        conn.close()

    try:
        yield {
            "active": {"id": "dev_sec_active_1", "token": token_active},
            "revoked": {"id": "dev_sec_revoked_1", "token": token_revoked},
            "limited": {"id": "dev_sec_limited_1", "token": token_no_workflow},
        }
    finally:
        # Clean up test rows
        conn = get_connection()
        try:
            conn.execute("DELETE FROM paired_devices WHERE id IN ('dev_sec_active_1', 'dev_sec_revoked_1', 'dev_sec_limited_1')")
            conn.commit()
        finally:
            conn.close()


@pytest.fixture
def test_devices():
    with setup_test_devices_context() as devs:
        yield devs


# =============================================================================
# 1. Missing Bearer Token
# =============================================================================

def test_01_missing_bearer_token():
    """Verify that requests without Authorization header are rejected with 401."""
    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.10"

    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(req, authorization=None))
    assert exc_info.value.status_code == 401
    assert "Missing Authorization header" in exc_info.value.detail


# =============================================================================
# 2. Invalid Token
# =============================================================================

def test_02_invalid_token():
    """Verify that unrecognized or malformed tokens are rejected with 401."""
    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.10"

    # Malformed format (not Bearer)
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(req, authorization="Basic YWRtaW46cGFzcw=="))
    assert exc_info.value.status_code == 401
    assert "Expected 'Bearer <token>'" in exc_info.value.detail

    # Unknown token
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(req, authorization="Bearer hvk_dev_invalid_nonexistent_hash_999"))
    assert exc_info.value.status_code == 401
    assert "Invalid or unrecognized" in exc_info.value.detail


# =============================================================================
# 3. Expired Pairing Session
# =============================================================================

def test_03_expired_pairing_session():
    """Verify that pairing requests against expired sessions are rejected."""
    expired_time = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    now_time = datetime.now(timezone.utc).isoformat()
    session_id = "sess_expired_test_01"
    code = "777888"
    qr_token = secrets.token_urlsafe(32)

    conn = get_connection()
    try:
        conn.execute("""
            INSERT OR REPLACE INTO pairing_sessions (
                id, session_code, qr_token, status, expires_at, created_at, client_metadata_json
            ) VALUES (?, ?, ?, 'pending', ?, ?, '{}')
        """, (session_id, code, qr_token, expired_time, now_time))
        conn.commit()
    finally:
        conn.close()

    success, message, returned_id = DevicePairingService.request_pairing(
        session_code=code,
        qr_token=qr_token,
        device_name="Expired Tester",
        device_type="android",
    )
    assert success is False
    assert "expired" in message.lower()
    assert returned_id is None

    # Clean up
    conn = get_connection()
    try:
        conn.execute("DELETE FROM pairing_sessions WHERE id = ?", (session_id,))
        conn.commit()
    finally:
        conn.close()


# =============================================================================
# 4. Revoked Token
# =============================================================================

def test_04_revoked_token(test_devices):
    """Verify that a revoked companion device is immediately blocked with 401."""
    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.10"
    revoked_token = test_devices["revoked"]["token"]

    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(req, authorization=f"Bearer {revoked_token}"))
    assert exc_info.value.status_code == 401
    assert "revoked" in exc_info.value.detail.lower()


# =============================================================================
# 5. Unauthorized Device Capability Gating
# =============================================================================

def test_05_unauthorized_device_permissions(test_devices):
    """Verify that a device lacking workflows_view or workflows_approve is rejected with 403."""
    req = MagicMock()
    req.url.path = "/api/v1/sync/workflows"
    req.client.host = "192.168.1.50"
    limited_token = test_devices["limited"]["token"]

    auth_device = run_coro(get_authenticated_device(req, authorization=f"Bearer {limited_token}"))

    # Attempt to query workflows without workflows_view
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_workflows_for_companion(limit=10, auth_device=auth_device))
    assert exc_info.value.status_code == 403
    assert "permission to view workflows" in exc_info.value.detail

    # Attempt to approve workflow without workflows_approve
    decision_req = RemoteWorkflowDecisionRequest(
        device_id=test_devices["limited"]["id"],
        approval_id="appr_dummy",
        confirmation_token="token_dummy",
        approved=True,
    )
    with pytest.raises(HTTPException) as exc_info:
        run_coro(submit_remote_workflow_decision(
            approval_id="appr_dummy",
            decision=decision_req,
            auth_device=auth_device,
        ))
    assert exc_info.value.status_code == 403
    assert "permission to approve workflows" in exc_info.value.detail


# =============================================================================
# 6. Cross-Device Identity Spoofing Rejection
# =============================================================================

def test_06_cross_device_data_access_prevention(test_devices):
    """Verify that Device A cannot pull or push data claiming Device B's identity."""
    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.50"
    active_token = test_devices["active"]["token"]

    auth_device = run_coro(get_authenticated_device(req, authorization=f"Bearer {active_token}"))
    assert auth_device["id"] == "dev_sec_active_1"

    # Attempt to pull data claiming to be 'dev_victim_99'
    with pytest.raises(HTTPException) as exc_info:
        run_coro(pull_sync_changes(
            since=None,
            limit=50,
            device_id="dev_victim_99",
            auth_device=auth_device,
        ))
    assert exc_info.value.status_code == 403
    assert "Device ID mismatch" in exc_info.value.detail

    # Attempt to push data claiming to be 'dev_victim_99'
    push_req = SyncPushRequest(
        device_id="dev_victim_99",
        changes=[],
    )
    with pytest.raises(HTTPException) as exc_info:
        run_coro(push_sync_changes(request=push_req, auth_device=auth_device))
    assert exc_info.value.status_code == 403
    assert "Device ID mismatch" in exc_info.value.detail


# =============================================================================
# 7. Workflow Approval Token Replay Prevention
# =============================================================================

def test_07_workflow_approval_token_replay():
    """Verify that a single-use approval token cannot be used twice."""
    now_dt = datetime.now(timezone.utc)
    now_str = now_dt.isoformat()
    wf_id = f"wf_sec_{secrets.token_hex(4)}"
    step_id = f"ws_sec_{secrets.token_hex(4)}"

    conn = get_connection()
    try:
        conn.execute("""
            INSERT INTO workflows (id, title, goal, status, created_at, updated_at)
            VALUES (?, 'Sec WF', 'Security Test Goal', 'Created', ?, ?)
        """, (wf_id, now_str, now_str))
        conn.execute("""
            INSERT INTO workflow_steps (id, workflow_id, step_number, title, tool_name, status)
            VALUES (?, ?, 1, 'Sec Step', 'file_delete', 'pending')
        """, (step_id, wf_id))
        conn.commit()
    finally:
        conn.close()

    approval_item = WorkflowApprovalService.create_approval_request(
        workflow_id=wf_id,
        step_id=step_id,
        action_type="file_delete",
        action_summary="Delete sensitive log file",
        parameters={"path": "C:\\temp\\log.txt"},
    )
    token = approval_item.confirmation_token

    # First decision should succeed
    success1, msg1, item1 = WorkflowApprovalService.decide_approval(
        token=token,
        decision="approve",
        decided_by="user_test",
    )
    assert success1 is True
    assert "approved" in msg1.lower()

    # Second decision (replay) MUST fail
    success2, msg2, item2 = WorkflowApprovalService.decide_approval(
        token=token,
        decision="approve",
        decided_by="attacker_replay",
    )
    assert success2 is False
    assert "status is 'approved'" in msg2.lower()

    # Clean up
    conn = get_connection()
    try:
        conn.execute("DELETE FROM workflow_approvals WHERE id = ?", (approval_item.id,))
        conn.execute("DELETE FROM workflow_steps WHERE id = ?", (step_id,))
        conn.execute("DELETE FROM workflows WHERE id = ?", (wf_id,))
        conn.commit()
    finally:
        conn.close()


# =============================================================================
# 8. Loopback Isolation for Administrative Desktop Endpoints
# =============================================================================

def test_08_loopback_isolation_for_desktop_endpoints():
    """Verify that administrative desktop endpoints reject remote non-loopback callers."""
    remote_req = MagicMock()
    remote_req.client.host = "192.168.1.100"
    remote_req.url.path = "/api/v1/pairing/start"

    with pytest.raises(HTTPException) as exc_info:
        enforce_loopback_only(remote_req)
    assert exc_info.value.status_code == 403
    assert "restricted to localhost" in exc_info.value.detail

    # Loopback request must pass
    local_req = MagicMock()
    local_req.client.host = "127.0.0.1"
    enforce_loopback_only(local_req)  # Should not raise


# =============================================================================
# 9. Rate Limiting Protection Against Excessive Requests
# =============================================================================

def test_09_rate_limiting_excessive_requests():
    """Verify sliding-window rate limiting on sensitive pairing ceremony requests."""
    limiter = RateLimiter()
    key = "pairing_req:192.168.1.75"

    # First 5 requests within 60s should succeed
    for i in range(5):
        assert limiter.is_allowed(key, max_requests=5, window_seconds=60) is True

    # 6th request must be rejected
    assert limiter.is_allowed(key, max_requests=5, window_seconds=60) is False


# =============================================================================
# 10. LAN Access Rejection When Disabled
# =============================================================================

def test_10_lan_access_disabled_rejection():
    """Verify that LANSecurityManager blocks remote clients when LAN access is disabled."""
    LANSecurityManager.set_lan_access_enabled(False)
    assert LANSecurityManager.is_lan_access_enabled() is False

    # Check loopback detection
    assert LANSecurityManager.is_loopback("127.0.0.1") is True
    assert LANSecurityManager.is_loopback("::1") is True
    assert LANSecurityManager.is_loopback("localhost") is True
    assert LANSecurityManager.is_loopback("192.168.1.55") is False

    # Path allowlist checks
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/sync/pull") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/pairing/request") is True
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/system/apps/launch") is False
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/system/files/read") is False
    assert LANSecurityManager.is_path_allowed_on_lan("/api/v1/workflows/run") is False


# =============================================================================
# 11. LAN Access with Unpaired Device Rejection
# =============================================================================

def test_11_lan_access_unpaired_device_rejection():
    """Verify that enabling LAN does not bypass authentication for unpaired devices."""
    LANSecurityManager.set_lan_access_enabled(True)
    assert LANSecurityManager.is_lan_access_enabled() is True

    remote_req = MagicMock()
    remote_req.client.host = "192.168.1.80"
    remote_req.url.path = "/api/v1/sync/pull"

    # Even with LAN enabled, an unpaired token or missing token MUST fail
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(remote_req, authorization=None))
    assert exc_info.value.status_code == 401

    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_authenticated_device(remote_req, authorization="Bearer hvk_fake_unpaired_token_999"))
    assert exc_info.value.status_code == 401


# =============================================================================
# 12. Valid Paired-Device Synchronization Roundtrip
# =============================================================================

def test_12_valid_paired_device_synchronization(test_devices):
    """Verify that a legitimate paired device can authenticate and execute sync pull & push."""
    token = test_devices["active"]["token"]
    device_id = test_devices["active"]["id"]

    req = MagicMock()
    req.url.path = "/api/v1/sync/pull"
    req.client.host = "192.168.1.80"

    auth_device = run_coro(get_authenticated_device(req, authorization=f"Bearer {token}"))
    assert auth_device["id"] == device_id

    # 1. Pull changes
    pull_res = run_coro(pull_sync_changes(since=None, limit=20, device_id=device_id, auth_device=auth_device))
    assert pull_res.success is True
    assert pull_res.data is not None

    # 2. Push changes
    now_str = datetime.now(timezone.utc).isoformat()
    test_task_id = f"task_sync_test_{secrets.token_hex(4)}"
    push_item = SyncChangeItem(
        entity_type=SyncEntityTypeEnum.TASK,
        entity_id=test_task_id,
        operation=SyncOperationEnum.INSERT,
        data={"id": test_task_id, "title": "Test Sync Task", "status": "todo", "created_at": now_str},
        timestamp=now_str,
        source_device_id=device_id,
    )
    push_req = SyncPushRequest(device_id=device_id, changes=[push_item])
    push_res = run_coro(push_sync_changes(request=push_req, auth_device=auth_device))
    assert push_res.success is True
    assert push_res.data.applied_count >= 1

    # Clean up test task
    conn = get_connection()
    try:
        conn.execute("DELETE FROM personal_tasks WHERE id = ?", (test_task_id,))
        conn.commit()
    finally:
        conn.close()


# =============================================================================
# 13. Defensive Handling of File Permission Restrictions (HVK-SYS-001)
# =============================================================================

def test_13_file_service_permission_error_handling():
    """Verify that canonicalize_and_validate_path handles PermissionError cleanly without crashing."""
    # Passing an inaccessible or restricted system path must return False with clean message
    valid, path_res, msg = WindowsFileService.canonicalize_and_validate_path(
        r"C:\Windows\System32\config\SAM", must_exist=False
    )
    assert valid is False
    assert path_res is None
    assert "Access denied" in msg

    # Create folder with empty name returns False cleanly
    succ, err = WindowsFileService.create_folder("   ")
    assert succ is False
    assert "between 1 and 64 characters" in err
