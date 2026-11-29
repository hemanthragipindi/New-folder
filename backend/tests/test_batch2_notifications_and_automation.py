"""Unit and integration tests for Phase 5 Batch 2:
Windows Notifications (Module 5) and Controlled Desktop Automation (Module 6).
"""

import os
from pathlib import Path
import pytest
import pytest_asyncio
import httpx

from app.db.database import get_connection, init_db
from app.main import app
from app.models.system_intelligence import (
    ActionAuditItem,
    ActionExecutionResult,
    ActionStatusEnum,
    CreateNotificationRequest,
    ExecuteActionRequest,
    NotificationItem,
    NotificationTypeEnum,
    WorkflowExecuteRequest,
    WorkflowExecutionResult,
    WorkflowStepRequest,
)
from app.services.action_intent_service import ActionIntentService
from app.services.controlled_automation_service import (
    ALLOWLISTED_ACTIONS,
    ControlledAutomationService,
)
from app.services.windows_notification_service import WindowsNotificationService


@pytest.fixture(scope="module", autouse=True)
def setup_module():
    init_db()


# ==========================================
# 1. Module 5: Windows Notifications Tests
# ==========================================

def test_send_and_persist_notification():
    """Verify notification dispatch, ID assignment, and SQLite persistence."""
    success, msg, notif = WindowsNotificationService.send_notification(
        title="Test Alert",
        message="This is a test notification from unit tests.",
        notification_type=NotificationTypeEnum.SUCCESS,
        source="TestRunner",
    )
    assert success is True
    assert isinstance(notif, NotificationItem)
    assert notif.title == "Test Alert"
    assert notif.is_read is False
    assert notif.source == "TestRunner"

    # Verify presence in database
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notif.id,)).fetchone()
        assert row is not None
        assert row["title"] == "Test Alert"
        assert row["type"] == "success"
    finally:
        conn.close()


def test_notification_read_tracking_and_clearing():
    """Verify read state toggling, unread filtering, and single/all clearing."""
    # Send two notifications
    _, _, n1 = WindowsNotificationService.send_notification(title="Unread 1", message="Msg 1")
    _, _, n2 = WindowsNotificationService.send_notification(title="Unread 2", message="Msg 2")

    # Verify both show in unread list
    unreads = WindowsNotificationService.list_notifications(unread_only=True)
    unread_ids = [u.id for u in unreads]
    assert n1.id in unread_ids
    assert n2.id in unread_ids

    # Mark n1 as read
    res1 = WindowsNotificationService.mark_as_read(n1.id)
    assert res1 is True

    unreads_after = WindowsNotificationService.list_notifications(unread_only=True)
    after_ids = [u.id for u in unreads_after]
    assert n1.id not in after_ids
    assert n2.id in after_ids

    # Mark all read
    marked_count = WindowsNotificationService.mark_all_as_read()
    assert marked_count >= 1

    # Delete specific notification
    del_res = WindowsNotificationService.clear_notification(n2.id)
    assert del_res is True


def test_notification_permission_enforcement():
    """Verify that disabling notifications_send blocks notification dispatch."""
    conn = get_connection()
    try:
        # Disable permission
        conn.execute("UPDATE system_permissions SET is_enabled = 0 WHERE permission_key = 'notifications_send'")
        conn.commit()

        success, msg, _ = WindowsNotificationService.send_notification(
            title="Blocked Alert",
            message="Should not be permitted.",
        )
        assert success is False
        assert "disabled in settings" in msg

        # Re-enable permission
        conn.execute("UPDATE system_permissions SET is_enabled = 1 WHERE permission_key = 'notifications_send'")
        conn.commit()
    finally:
        conn.close()


def test_listener_capability_privacy_default():
    """Verify that external notification reading is strictly disabled by default."""
    status = WindowsNotificationService.check_listener_status()
    assert status.is_supported is True
    # By default, opt-in permission should be disabled (0)
    assert status.is_authorized is False
    assert "DISABLED by default" in status.status_message


# ==========================================
# 2. Module 6: Controlled Desktop Automation Tests
# ==========================================

def test_allowlist_enforcement():
    """Verify that non-allowlisted actions are rejected with REJECTED status."""
    # Prohibited action
    req = ExecuteActionRequest(
        action_type="arbitrary_cmd_exec",
        parameters={"cmd": "whoami"},
    )
    result = ControlledAutomationService.execute_action(req)
    assert result.success is False
    assert result.status == ActionStatusEnum.REJECTED
    assert "not in the HEVIKA authorized allowlist" in result.summary

    # Allowlisted action (get_telemetry)
    valid_req = ExecuteActionRequest(action_type="get_telemetry")
    valid_res = ControlledAutomationService.execute_action(valid_req)
    assert valid_res.success is True
    assert valid_res.status == ActionStatusEnum.EXECUTED
    assert "CPU:" in valid_res.summary


def test_action_permission_enforcement():
    """Verify that disabling action permission key rejects action execution."""
    conn = get_connection()
    try:
        # Disable system_telemetry
        conn.execute("UPDATE system_permissions SET is_enabled = 0 WHERE permission_key = 'system_telemetry'")
        conn.commit()

        req = ExecuteActionRequest(action_type="get_telemetry")
        res = ControlledAutomationService.execute_action(req)
        assert res.success is False
        assert res.status == ActionStatusEnum.REJECTED
        assert "Required permission 'system_telemetry' is currently disabled" in res.summary

        # Re-enable
        conn.execute("UPDATE system_permissions SET is_enabled = 1 WHERE permission_key = 'system_telemetry'")
        conn.commit()
    finally:
        conn.close()


def test_sensitive_action_requires_confirmation():
    """Verify that sensitive operations like close_app require explicit confirmation."""
    current_pid = os.getpid()
    req = ExecuteActionRequest(
        action_type="close_app",
        parameters={"pid": current_pid, "process_name": "python.exe"},
    )
    res = ControlledAutomationService.execute_action(req)
    assert res.requires_confirmation is True
    assert res.status == ActionStatusEnum.PENDING_CONFIRMATION
    assert res.confirmation_token is not None


def test_action_audit_logging_and_history():
    """Verify that executed actions are written to action_audit_log and queryable."""
    req = ExecuteActionRequest(
        action_type="send_notification",
        parameters={"title": "Audit Test", "message": "Logged Action", "type": "info"},
    )
    res = ControlledAutomationService.execute_action(req)
    assert res.success is True

    # Query audit history
    history = ControlledAutomationService.get_audit_history(limit=10)
    assert len(history) > 0
    recent = history[0]
    assert recent.action_type in ALLOWLISTED_ACTIONS
    assert recent.status in (ActionStatusEnum.EXECUTED, ActionStatusEnum.PENDING_CONFIRMATION)


# ==========================================
# 3. Part C: Multi-Step Workflows Tests
# ==========================================

def test_multi_step_workflow_success():
    """Verify that valid multi-step workflows execute sequentially to completion."""
    wf_req = WorkflowExecuteRequest(
        workflow_name="Test Two-Step Diagnostic",
        steps=[
            WorkflowStepRequest(
                step_id="step_1",
                name="Telemetry Step",
                action_type="get_telemetry",
                parameters={"refresh": True},
            ),
            WorkflowStepRequest(
                step_id="step_2",
                name="Hardware Info Step",
                action_type="get_hardware_info",
                parameters={},
            ),
        ],
    )
    wf_res = ControlledAutomationService.execute_workflow(wf_req)
    assert isinstance(wf_res, WorkflowExecutionResult)
    assert wf_res.success is True
    assert wf_res.status == "COMPLETED"
    assert wf_res.total_steps == 2
    assert wf_res.completed_steps == 2
    assert wf_res.failed_step_index is None
    assert len(wf_res.step_results) == 2


def test_multi_step_workflow_fail_fast():
    """Verify that if a step fails, the workflow immediately halts and skips remaining steps."""
    wf_req = WorkflowExecuteRequest(
        workflow_name="Fail Fast Test",
        steps=[
            WorkflowStepRequest(
                step_id="step_1",
                name="Invalid App Step",
                action_type="open_app",
                parameters={"app_name": "DefinitelyNonExistentApp12345"},
            ),
            WorkflowStepRequest(
                step_id="step_2",
                name="Downstream Telemetry Step",
                action_type="get_telemetry",
                parameters={},
            ),
        ],
    )
    wf_res = ControlledAutomationService.execute_workflow(wf_req)
    assert wf_res.success is False
    assert wf_res.status == "FAILED"
    assert wf_res.failed_step_index == 0
    # Step 2 must never have executed!
    assert len(wf_res.step_results) == 1
    assert "Subsequent steps halted" in wf_res.summary


def test_multi_step_workflow_confirmation_halt():
    """Verify that a workflow halts when encountering a confirmation-gated step."""
    current_pid = os.getpid()
    wf_req = WorkflowExecuteRequest(
        workflow_name="Confirmation Gate Test",
        steps=[
            WorkflowStepRequest(
                step_id="step_1",
                name="Sensitive Close Step",
                action_type="close_app",
                parameters={"pid": current_pid, "process_name": "python.exe"},
            ),
            WorkflowStepRequest(
                step_id="step_2",
                name="Never Reach Step",
                action_type="get_telemetry",
                parameters={},
            ),
        ],
    )
    wf_res = ControlledAutomationService.execute_workflow(wf_req)
    assert wf_res.success is False
    assert wf_res.status == "PENDING_CONFIRMATION"
    assert len(wf_res.step_results) == 1


# ==========================================
# 4. REST Endpoint Integration Tests
# ==========================================

from app.api.v1.endpoints.system_intelligence import (
    list_notifications as api_list_notifications,
    send_notification as api_send_notification,
    mark_notification_read as api_mark_notification_read,
    delete_notification as api_delete_notification,
    execute_action as api_execute_action,
    get_action_history as api_get_action_history,
    execute_workflow as api_execute_workflow,
)


def _run_coro(coro):
    """Direct asynchronous coroutine runner that avoids Windows IOCP proactor event-loop deadlocks."""
    try:
        return coro.send(None)
    except StopIteration as e:
        return e.value


def test_api_notifications_crud():
    """Test REST API endpoints for notifications."""
    # 1. Send notification
    req = CreateNotificationRequest(title="REST Test", message="Hello from API test", type="info", source="API")
    post_res = _run_coro(api_send_notification(req))
    assert post_res["success"] is True
    notif_id = post_res["notification"]["id"]

    # 2. List notifications
    items = _run_coro(api_list_notifications(limit=10, unread_only=False))
    assert isinstance(items, list)
    assert any(item.id == notif_id for item in items)

    # 3. Mark read
    read_res = _run_coro(api_mark_notification_read(notif_id))
    assert read_res["success"] is True

    # 4. Delete
    del_res = _run_coro(api_delete_notification(notif_id))
    assert del_res["success"] is True


def test_api_action_and_workflow_execution():
    """Test REST API endpoints for action and workflow execution."""
    # Execute single action
    action_res = _run_coro(api_execute_action(
        ExecuteActionRequest(action_type="get_hardware_info", parameters={})
    ))
    assert action_res.success is True

    # Query history
    hist = _run_coro(api_get_action_history(limit=5))
    assert len(hist) > 0

    # Execute workflow
    wf_res = _run_coro(api_execute_workflow(
        WorkflowExecuteRequest(
            workflow_name="API Diagnostic Workflow",
            steps=[
                WorkflowStepRequest(
                    step_id="step_1",
                    name="Check Hardware",
                    action_type="get_hardware_info",
                    parameters={},
                )
            ],
        )
    ))
    assert wf_res.status == "COMPLETED"


# ==========================================
# 5. Natural Language Intent Multi-Step Tests
# ==========================================

def test_intent_multi_step_calc_and_ram():
    """Verify 'Open Calculator and tell me how much RAM is available' triggers multi-step workflow."""
    response = ActionIntentService.evaluate_intent("Open Calculator and tell me how much RAM is available")
    assert response is not None
    assert "Workflow Executed Successfully" in response
    assert "RAM:" in response


def test_intent_multi_step_find_pdfs_in_downloads():
    """Verify 'Find my PDF files in Downloads and show me the results' triggers workflow."""
    response = ActionIntentService.evaluate_intent("Find my PDF files in Downloads and show me the results")
    assert response is not None
    assert "Downloads" in response


def test_intent_send_notification():
    """Verify 'Send a notification saying System update ready' triggers toast dispatch."""
    response = ActionIntentService.evaluate_intent("Send a notification saying System update ready")
    assert response is not None
    assert "Notification sent" in response
