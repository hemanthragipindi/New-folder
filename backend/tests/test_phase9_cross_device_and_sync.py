"""Comprehensive Unit & Integration Tests for Phase 9: Cross-Device Ecosystem & Sync."""

import json
from datetime import datetime, timezone
import pytest
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.db.database import get_connection, init_db
from app.models.cross_device import (
    DeviceTypeEnum,
    SyncChangeItem,
    SyncEntityTypeEnum,
    SyncOperationEnum,
    SyncPushRequest,
)
from app.services.cross_device_sync_service import CrossDeviceSyncService
from app.services.device_pairing_service import DevicePairingService
from app.services.workflow_approval_service import WorkflowApprovalService


@pytest.fixture(autouse=True)
def setup_database():
    """Ensure database schema is initialized before each test."""
    init_db()


def test_pairing_ceremony_lifecycle():
    """Test full pairing ceremony: start, request, pending, approve, check, revoke."""
    # 1. Start pairing session
    start_resp = DevicePairingService.start_pairing_session()
    assert len(start_resp.session_code) == 6
    assert start_resp.session_code.isdigit()
    assert start_resp.qr_token
    assert "hevika://pair" in start_resp.qr_payload
    session_id = start_resp.session_id

    # 2. Check initial status
    init_status = DevicePairingService.check_pairing_status(session_id)
    assert init_status.status == "pending"

    # 3. Mobile requests pairing
    success, msg, req_session_id = DevicePairingService.request_pairing(
        session_code=start_resp.session_code,
        qr_token=start_resp.qr_token,
        device_name="Pixel 9 Pro",
        device_type=DeviceTypeEnum.ANDROID,
        device_model="Google Pixel 9 Pro",
        os_version="Android 15",
        ip_address="192.168.1.150",
    )
    assert success is True
    assert req_session_id == session_id

    # 4. Desktop checks pending requests
    pending = DevicePairingService.get_pending_requests()
    target_pending = [p for p in pending if p.session_id == session_id]
    assert len(target_pending) == 1
    assert target_pending[0].device_name == "Pixel 9 Pro"
    assert target_pending[0].ip_address == "192.168.1.150"

    # 5. Mobile polls while awaiting approval
    poll_status = DevicePairingService.check_pairing_status(session_id)
    assert poll_status.status == "pending_approval"

    # 6. Desktop approves pairing
    appr_success, appr_msg = DevicePairingService.decide_pairing(
        session_id=session_id,
        approved=True,
    )
    assert appr_success is True

    # 7. Mobile receives approved status with auth token
    approved_status = DevicePairingService.check_pairing_status(session_id)
    assert approved_status.status == "approved"
    assert approved_status.device_id is not None
    assert approved_status.auth_token is not None
    device_id = approved_status.device_id
    auth_token = approved_status.auth_token

    # 8. Verify authentication with token
    auth_info = DevicePairingService.authenticate_device(auth_token)
    assert auth_info is not None
    assert auth_info["id"] == device_id
    assert auth_info["device_name"] == "Pixel 9 Pro"

    # 9. List paired devices
    devices = DevicePairingService.list_paired_devices()
    matched = [d for d in devices if d.id == device_id]
    assert len(matched) == 1
    assert matched[0].status.value == "active"

    # 10. Revoke device
    revoke_ok = DevicePairingService.revoke_device(device_id)
    assert revoke_ok is True

    # 11. Authenticate should fail after revocation
    auth_after_revoke = DevicePairingService.authenticate_device(auth_token)
    assert auth_after_revoke is None


def test_cross_device_sync_push_and_pull():
    """Test push mutations from mobile and delta pull retrieval."""
    now_str = datetime.now(timezone.utc).isoformat()
    test_device_id = "test_device_mobile_1"

    # 1. Prepare batch changes
    task_id = "sync_task_001"
    memory_id = "sync_mem_001"
    conv_id = "sync_conv_001"
    msg_id = "sync_msg_001"

    push_req = SyncPushRequest(
        device_id=test_device_id,
        changes=[
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.TASK,
                entity_id=task_id,
                operation=SyncOperationEnum.INSERT,
                data={
                    "title": "Review Mobile Architecture",
                    "description": "Cross-device sync verification",
                    "priority": "high",
                    "status": "todo",
                    "created_at": now_str,
                },
                timestamp=now_str,
            ),
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.PERSONAL_MEMORY,
                entity_id=memory_id,
                operation=SyncOperationEnum.INSERT,
                data={
                    "category": "preferences",
                    "content": "User prefers notifications in concise mode on mobile.",
                    "confidence": 0.95,
                },
                timestamp=now_str,
            ),
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.CONVERSATION,
                entity_id=conv_id,
                operation=SyncOperationEnum.INSERT,
                data={
                    "title": "Mobile Sync Session",
                    "model": "llama3.2:latest",
                },
                timestamp=now_str,
            ),
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.MESSAGE,
                entity_id=msg_id,
                operation=SyncOperationEnum.INSERT,
                data={
                    "conversation_id": conv_id,
                    "role": "user",
                    "content": "Hello from Android!",
                },
                timestamp=now_str,
            ),
        ],
    )

    # 2. Push changes
    push_res = CrossDeviceSyncService.push_changes(push_req)
    assert push_res.applied_count == 4
    assert push_res.failed_count == 0

    # 3. Verify SQLite tables reflect the changes
    conn = get_connection()
    try:
        cur = conn.cursor()
        task_row = cur.execute("SELECT title, priority FROM personal_tasks WHERE id = ?", (task_id,)).fetchone()
        assert task_row is not None
        assert task_row["title"] == "Review Mobile Architecture"

        mem_row = cur.execute("SELECT content FROM personal_memories WHERE id = ?", (memory_id,)).fetchone()
        assert mem_row is not None
        assert "User prefers notifications" in mem_row["content"]

        msg_row = cur.execute("SELECT content FROM messages WHERE id = ?", (msg_id,)).fetchone()
        assert msg_row is not None
        assert msg_row["content"] == "Hello from Android!"
    finally:
        conn.close()

    # 4. Pull changes for a second device (not test_device_id), paginating cleanly via has_more/cursor
    pulled_ids = []
    cursor = "2020-01-01T00:00:00"
    for _ in range(10):
        pull_res = CrossDeviceSyncService.pull_changes(
            since_timestamp=cursor,
            device_id="desktop_or_another_device",
        )
        pulled_ids.extend(c.entity_id for c in pull_res.changes)
        if not pull_res.has_more:
            break
        cursor = pull_res.cursor
    assert len(pulled_ids) >= 4
    assert task_id in pulled_ids
    assert memory_id in pulled_ids


def test_remote_workflow_approval():
    """Test remote single-use approval decision from mobile."""
    # 0. Insert parent workflow and step to satisfy foreign keys
    now_str = datetime.now(timezone.utc).isoformat()
    wf_id = "wf_phase9_test"
    step_id = "step_test_01"
    conn = get_connection()
    try:
        conn.execute("""
            INSERT OR REPLACE INTO workflows (
                id, title, goal, status, created_at, updated_at
            ) VALUES (?, 'Phase 9 Test Workflow', 'Testing Mobile Approval', 'Running', ?, ?)
        """, (wf_id, now_str, now_str))

        conn.execute("""
            INSERT OR REPLACE INTO workflow_steps (
                id, workflow_id, step_number, title, tool_name, status, is_sensitive
            ) VALUES (?, ?, 1, 'Write config', 'file_write', 'pending_approval', 1)
        """, (step_id, wf_id))
        conn.commit()
    finally:
        conn.close()

    # 1. Create a mock approval request using WorkflowApprovalService
    appr_item = WorkflowApprovalService.create_approval_request(
        workflow_id=wf_id,
        step_id=step_id,
        action_type="file_write",
        action_summary="Write mobile config file",
        parameters={"path": "A:/New folder/test.txt"},
    )
    assert appr_item.confirmation_token is not None

    # 2. Verify mobile workflow retrieval
    mobile_wf_data = CrossDeviceSyncService.get_workflows_for_mobile()
    pending = [a for a in mobile_wf_data["pending_approvals"] if a["id"] == appr_item.id]
    assert len(pending) == 1
    assert pending[0]["action_type"] == "file_write"

    # 3. Submit remote approval decision
    success, msg = CrossDeviceSyncService.remote_workflow_decision(
        device_id="dev_pixel_9",
        approval_id=appr_item.id,
        confirmation_token=appr_item.confirmation_token,
        approved=True,
        reason="Approved from mobile lockscreen",
    )
    assert success is True
    assert "approved" in msg.lower()

    # 4. Replay protection: Submitting again with same token should fail
    replay_success, replay_msg = CrossDeviceSyncService.remote_workflow_decision(
        device_id="dev_pixel_9",
        approval_id=appr_item.id,
        confirmation_token=appr_item.confirmation_token,
        approved=True,
    )
    assert replay_success is False


def test_conflict_resolution_prevents_stale_overwrites():
    """Verify Last-Write-Wins conflict resolution protects newer data from stale offline sync."""
    mem_id = "mem_conflict_test_1"
    
    # 1. New update at 12:05:00
    newer_push = SyncPushRequest(
        device_id="desktop",
        changes=[
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.PERSONAL_MEMORY,
                entity_id=mem_id,
                operation=SyncOperationEnum.INSERT,
                data={
                    "category": "preferences",
                    "content": "Fresh desktop preference: dark mode with high contrast.",
                },
                timestamp="2026-11-28T12:05:00",
            )
        ]
    )
    res1 = CrossDeviceSyncService.push_changes(newer_push)
    assert res1.applied_count == 1

    # Verify content
    conn = get_connection()
    try:
        content = conn.execute("SELECT content FROM personal_memories WHERE id = ?", (mem_id,)).fetchone()[0]
        assert "Fresh desktop preference" in content
    finally:
        conn.close()

    # 2. Older mobile mutation created offline at 12:01:00 pushes later
    stale_push = SyncPushRequest(
        device_id="mobile_stale",
        changes=[
            SyncChangeItem(
                entity_type=SyncEntityTypeEnum.PERSONAL_MEMORY,
                entity_id=mem_id,
                operation=SyncOperationEnum.UPDATE,
                data={
                    "category": "preferences",
                    "content": "Old stale offline preference.",
                },
                timestamp="2026-11-28T12:01:00",
            )
        ]
    )
    res2 = CrossDeviceSyncService.push_changes(stale_push)
    assert res2.applied_count == 1

    # Verify content was NOT overwritten by stale offline change
    conn = get_connection()
    try:
        content_after = conn.execute("SELECT content FROM personal_memories WHERE id = ?", (mem_id,)).fetchone()[0]
        assert "Fresh desktop preference" in content_after
        assert "Old stale offline preference" not in content_after
    finally:
        conn.close()
