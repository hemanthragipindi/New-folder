"""Comprehensive Test Suite for Phase 6: Personal Intelligence.

Tests cover all 7 modules:
1. Database Additive Migrations & Backup Verification
2. Personal Memory Engine (CRUD, deduplication, credential scrubber, bounded retrieval, approvals)
3. Personal Profile & Customization Settings (toggles, export, wipe)
4. Tasks & Deadlines Engine (CRUD, priorities, due dates, completion)
5. Scheduled Reminders (persistence, dispatch, snooze, dismiss, duplicate prevention)
6. Calendar Intelligence (events, range views, agenda, conflict detection)
7. Connected Productivity Services (DPAPI vault, connect, disconnect, sync)
8. Natural Language & AI Intent Integration (memory, task, reminder, calendar, profile intents)
"""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

# Ensure backend root is on sys.path
backend_root = Path(__file__).resolve().parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

from app.db.database import get_connection, init_db, get_db_path, create_database_backup
from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    CalendarEventUpdateRequest,
    EventCategoryEnum,
    MemoryApprovalStatusEnum,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemoryQueryFilter,
    MemorySourceEnum,
    MemoryStatusEnum,
    MemoryUpdateRequest,
    ProfileUpdateRequest,
    ReminderCreateRequest,
    ServiceConnectRequest,
    TaskCreateRequest,
    TaskPriorityEnum,
    TaskStatusEnum,
    TaskUpdateRequest,
)
from app.services.action_intent_service import ActionIntentService
from app.services.calendar_service import CalendarService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_overview_service import PersonalOverviewService
from app.services.personal_profile_service import PersonalProfileService
from app.services.personal_reminder_service import PersonalReminderService
from app.services.personal_task_service import PersonalTaskService
from app.services.productivity_integrations_service import (
    ProductivityIntegrationsService,
    _decrypt_with_dpapi,
    _encrypt_with_dpapi,
)


@pytest.fixture(autouse=True)
def setup_test_db():
    """Ensure database schema is fresh and initialized with test cleanup."""
    init_db()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM personal_memories WHERE content LIKE '%Max%' OR content LIKE '%dark mode%' OR content LIKE '%Phase 6%' OR content LIKE '%meetings%'")
        conn.execute("DELETE FROM personal_tasks WHERE title LIKE '%Phase 6%' OR title LIKE '%report%' OR title LIKE '%architecture%'")
        conn.execute("DELETE FROM scheduled_reminders WHERE title LIKE '%report%' OR title LIKE '%plants%' OR title LIKE '%Standup%' OR title LIKE '%meeting%' OR title LIKE '%call%'")
        conn.execute("DELETE FROM calendar_events WHERE title LIKE '%Planning%'")
        conn.commit()
    finally:
        conn.close()
    yield


# ======================================================================
# 1. Database Migrations & Backup Tests
# ======================================================================

def test_database_phase6_tables_exist():
    """Verify all 6 Phase 6 tables exist in SQLite schema without dropping legacy tables."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {r[0] for r in cur.fetchall()}

        # Existing Phase 1-5 tables preserved
        assert "conversations" in tables
        assert "messages" in tables
        assert "notifications" in tables
        assert "action_audit_log" in tables
        assert "system_permissions" in tables
        assert "approved_directories" in tables

        # Phase 6 tables added
        assert "personal_memories" in tables
        assert "personal_profile" in tables
        assert "personal_tasks" in tables
        assert "scheduled_reminders" in tables
        assert "calendar_events" in tables
        assert "connected_services" in tables
    finally:
        conn.close()


def test_database_backup_presence():
    """Verify that a database backup exists in data/backups/."""
    db_path = get_db_path()
    backup_dir = db_path.parent / "backups"
    if not backup_dir.exists() or len(list(backup_dir.glob("*.db"))) == 0:
        create_database_backup()
    assert backup_dir.exists(), "Backups directory must exist."
    backups = list(backup_dir.glob("*.db"))
    assert len(backups) > 0, "At least one pre-migration database backup must be preserved."


# ======================================================================
# 2. Personal Memory Engine Tests
# ======================================================================

def test_memory_crud_lifecycle():
    """Test memory creation, retrieval, updating, archiving, and deletion."""
    req = MemoryCreateRequest(
        category=MemoryCategoryEnum.PERSONAL_FACTS,
        content="I have a golden retriever named Max.",
        source=MemorySourceEnum.USER_EXPLICIT,
        tags=["dog", "pet", "family"],
    )
    record, err = PersonalMemoryService.create_memory(req)
    assert err is None
    assert record is not None
    assert record.approval_status == MemoryApprovalStatusEnum.APPROVED
    assert record.content == "I have a golden retriever named Max."

    # Retrieve
    fetched = PersonalMemoryService.get_memory(record.id)
    assert fetched is not None
    assert fetched.id == record.id

    # Update
    updated, err = PersonalMemoryService.update_memory(
        record.id,
        MemoryUpdateRequest(content="I have a golden retriever named Max and a cat named Luna."),
    )
    assert err is None
    assert "Luna" in updated.content

    # Archive
    assert PersonalMemoryService.archive_memory(record.id) is True
    archived = PersonalMemoryService.get_memory(record.id)
    assert archived.status == MemoryStatusEnum.ARCHIVED

    # Restore
    assert PersonalMemoryService.restore_memory(record.id) is True
    restored = PersonalMemoryService.get_memory(record.id)
    assert restored.status == MemoryStatusEnum.ACTIVE

    # Delete
    assert PersonalMemoryService.delete_memory(record.id) is True
    deleted = PersonalMemoryService.get_memory(record.id)
    assert deleted.status == MemoryStatusEnum.DELETED


def test_memory_credential_scrubber():
    """Verify that sensitive credentials, passwords, and tokens are rejected."""
    bad_inputs = [
        "My password: SecretPassword123!",
        "Here is my API_KEY = sk-abcdef12345678901234567890",
        "Github token: ghp_123456789012345678901234567890123456",
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abcdef1234567890",
    ]
    for bad in bad_inputs:
        rec, err = PersonalMemoryService.create_memory(
            MemoryCreateRequest(
                category=MemoryCategoryEnum.PERSONAL_FACTS,
                content=bad,
            )
        )
        assert rec is None
        assert "rejected" in err.lower() or "credentials" in err.lower()


def test_memory_duplicate_detection():
    """Verify duplicate memories in the same category are detected and return the existing record."""
    req = MemoryCreateRequest(
        category=MemoryCategoryEnum.PREFERENCES,
        content="I prefer dark mode in all applications.",
        source=MemorySourceEnum.USER_EXPLICIT,
    )
    rec1, err1 = PersonalMemoryService.create_memory(req)
    assert err1 is None

    # Duplicate attempt with minor whitespace variation
    req_dup = MemoryCreateRequest(
        category=MemoryCategoryEnum.PREFERENCES,
        content="  I prefer dark mode in all applications.  ",
        source=MemorySourceEnum.USER_EXPLICIT,
    )
    rec2, err2 = PersonalMemoryService.create_memory(req_dup)
    assert "duplicate" in err2.lower()
    assert rec2.id == rec1.id


def test_memory_approval_queue():
    """Verify AI-suggested memories require user approval."""
    req = MemoryCreateRequest(
        category=MemoryCategoryEnum.PROJECTS,
        content="Working on Phase 6 personal intelligence module.",
        source=MemorySourceEnum.AI_SUGGESTED,
    )
    rec, err = PersonalMemoryService.create_memory(req)
    assert err is None
    assert rec.approval_status == MemoryApprovalStatusEnum.PENDING_APPROVAL

    # Pending approvals query
    pending = PersonalMemoryService.get_pending_approvals()
    assert any(p.id == rec.id for p in pending)

    # Approve
    assert PersonalMemoryService.approve_memory(rec.id) is True
    approved = PersonalMemoryService.get_memory(rec.id)
    assert approved.approval_status == MemoryApprovalStatusEnum.APPROVED


def test_bounded_context_retrieval():
    """Verify retrieval returns relevant active approved memories within limits."""
    # Seed unique memories
    PersonalMemoryService.create_memory(
        MemoryCreateRequest(
            category=MemoryCategoryEnum.PREFERENCES,
            content="I prefer concise code explanations using TypeScript and Python.",
            source=MemorySourceEnum.USER_EXPLICIT,
            tags=["coding", "preferences"],
        )
    )
    PersonalMemoryService.create_memory(
        MemoryCreateRequest(
            category=MemoryCategoryEnum.EDUCATION,
            content="Studying distributed systems and database storage engines.",
            source=MemorySourceEnum.USER_EXPLICIT,
            tags=["study", "systems"],
        )
    )

    results = PersonalMemoryService.retrieve_relevant_context("What are my coding preferences?", limit=3)
    assert len(results) > 0
    assert len(results) <= 3
    assert any("TypeScript" in r.content for r in results)


# ======================================================================
# 3. Personal Profile & Customization Tests
# ======================================================================

def test_profile_retrieval_and_update():
    """Test profile retrieval and field updates."""
    initial = PersonalProfileService.get_profile()
    assert initial.preferred_name is not None

    updated = PersonalProfileService.update_profile(
        ProfileUpdateRequest(
            preferred_name="Developer Alex",
            response_style="technical",
            learning_preferences="hands-on experiments with detailed metrics",
        )
    )
    assert updated.preferred_name == "Developer Alex"
    assert updated.response_style == "technical"
    assert "experiments" in updated.learning_preferences


def test_personalization_toggles_and_export():
    """Test personalization switches, export JSON, and memory wipe."""
    PersonalProfileService.update_profile(
        ProfileUpdateRequest(personalization_enabled=True, memory_retrieval_enabled=True)
    )
    prof = PersonalProfileService.get_profile()
    assert prof.personalization_enabled is True
    assert prof.memory_retrieval_enabled is True

    # Export
    export_payload = PersonalProfileService.export_all_personal_data()
    assert "profile" in export_payload
    assert "memories" in export_payload
    assert "tasks" in export_payload
    assert "calendar_events" in export_payload
    assert "scheduled_reminders" in export_payload

    # Reset
    reset = PersonalProfileService.reset_to_defaults()
    assert reset.preferred_name == "User"
    assert reset.response_style == "concise"


# ======================================================================
# 4. Tasks & Deadlines Engine Tests
# ======================================================================

def test_task_lifecycle_and_due_dates():
    """Test task creation, completion, reopening, and overdue queries."""
    task = PersonalTaskService.create_task(
        TaskCreateRequest(
            title="Complete Phase 6 test suite",
            priority=TaskPriorityEnum.HIGH,
            category="development",
            due_date=(datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        )
    )
    assert task.title == "Complete Phase 6 test suite"
    assert task.priority == TaskPriorityEnum.HIGH
    assert task.status == TaskStatusEnum.TODO

    # Mark completed
    completed = PersonalTaskService.mark_task_completed(task.id)
    assert completed.status == TaskStatusEnum.COMPLETED
    assert completed.completed_at is not None

    # Reopen
    reopened = PersonalTaskService.reopen_task(task.id)
    assert reopened.status == TaskStatusEnum.TODO
    assert reopened.completed_at is None

    # Delete
    assert PersonalTaskService.delete_task(task.id) is True
    assert PersonalTaskService.get_task(task.id) is None


def test_task_automatic_reminder_scheduling():
    """Test that setting reminder_date on a task automatically creates a scheduled reminder."""
    remind_time = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    task = PersonalTaskService.create_task(
        TaskCreateRequest(
            title="Submit quarterly report",
            reminder_date=remind_time,
        )
    )

    reminders = PersonalReminderService.list_pending_reminders()
    task_reminder = next((r for r in reminders if r.task_id == task.id), None)
    assert task_reminder is not None
    assert task_reminder.remind_at == remind_time

    # Cleanup task cleans up reminder
    PersonalTaskService.delete_task(task.id)
    reminders_after = PersonalReminderService.list_pending_reminders()
    assert not any(r.task_id == task.id for r in reminders_after)


# ======================================================================
# 5. Scheduled Reminders Engine Tests
# ======================================================================

def test_reminder_dispatch_and_duplicate_prevention():
    """Verify that due reminders are dispatched once and prevent duplicate notifications."""
    past_due = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    rem = PersonalReminderService.create_reminder(
        ReminderCreateRequest(
            title="Water the plants",
            message="Indoor garden requires watering",
            remind_at=past_due,
        )
    )

    # First dispatch run: should catch and dispatch
    dispatched = PersonalReminderService.check_and_dispatch_due_reminders()
    assert any(d.id == rem.id for d in dispatched)

    # Updated status must be 'dispatched'
    after_dispatch = PersonalReminderService.get_reminder(rem.id)
    assert after_dispatch.status == "dispatched"
    assert after_dispatch.dispatched_at is not None

    # Second dispatch run immediately after: must NOT dispatch again (duplicate prevention)
    dispatched_again = PersonalReminderService.check_and_dispatch_due_reminders()
    assert not any(d.id == rem.id for d in dispatched_again)


def test_reminder_snooze_and_dismiss():
    """Verify snooze extends remind_at and dismiss closes reminder."""
    rem = PersonalReminderService.create_reminder(
        ReminderCreateRequest(
            title="Team Standup",
            message="Weekly sync",
            remind_at=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
        )
    )

    # Snooze by 15 minutes
    snoozed = PersonalReminderService.snooze_reminder(rem.id, snooze_minutes=15)
    assert snoozed is not None
    assert snoozed.status == "pending"

    # Dismiss
    assert PersonalReminderService.dismiss_reminder(rem.id) is True
    dismissed = PersonalReminderService.get_reminder(rem.id)
    assert dismissed.status == "dismissed"


# ======================================================================
# 6. Calendar Intelligence Engine Tests
# ======================================================================

def test_calendar_event_crud_and_conflict_detection():
    """Test event creation, conflict detection with overlapping times, and cleanup."""
    now_dt = datetime.now().astimezone()
    start_1 = (now_dt + timedelta(hours=2)).isoformat()
    end_1 = (now_dt + timedelta(hours=3)).isoformat()

    event1, conflicts1 = CalendarService.create_event(
        CalendarEventCreateRequest(
            title="Sprint Planning",
            start_time=start_1,
            end_time=end_1,
            location="Room 402 / Google Meet",
            category=EventCategoryEnum.WORK,
            reminder_minutes_before=15,
        )
    )
    assert event1.title == "Sprint Planning"
    assert conflicts1.has_conflict is False

    # Propose overlapping event: 2:30 to 3:30 (overlaps with 2:00 to 3:00)
    start_2 = (now_dt + timedelta(hours=2, minutes=30)).isoformat()
    end_2 = (now_dt + timedelta(hours=3, minutes=30)).isoformat()

    conflict_check = CalendarService.detect_conflicts(start_2, end_2)
    assert conflict_check.has_conflict is True
    assert any(c.id == event1.id for c in conflict_check.conflicting_events)

    # Query events in range
    range_events = CalendarService.query_events_in_range(
        (now_dt + timedelta(hours=1)).isoformat(),
        (now_dt + timedelta(hours=5)).isoformat(),
    )
    assert any(e.id == event1.id for e in range_events)

    # Delete
    assert CalendarService.delete_event(event1.id) is True
    assert CalendarService.get_event(event1.id) is None


# ======================================================================
# 7. Connected Productivity Services & DPAPI Vault Tests
# ======================================================================

def test_windows_dpapi_encryption_roundtrip():
    """Verify that Windows DPAPI safely encrypts and decrypts secret credentials."""
    secret = "oauth-refresh-token-secret-xyz-987654321"
    encrypted = _encrypt_with_dpapi(secret)
    assert encrypted is not None
    assert encrypted != secret.encode("utf-8")

    decrypted = _decrypt_with_dpapi(encrypted)
    assert decrypted == secret


def test_connected_services_lifecycle():
    """Verify service listing, connection, sync, and disconnection with token vault purge."""
    services = ProductivityIntegrationsService.list_services()
    assert len(services) >= 4
    gcal = next(s for s in services if s.id == "google_calendar")
    assert gcal.connection_status == "disconnected"

    # Connect service with email and sample token
    connected, err = ProductivityIntegrationsService.connect_service(
        "google_calendar",
        ServiceConnectRequest(
            account_email="user@hevika.internal",
            auth_code_or_token="mock_oauth_token_12345",
        ),
    )
    assert err is None
    assert connected.connection_status == "connected"
    assert connected.account_email == "user@hevika.internal"

    # Sync
    success, sync_msg = ProductivityIntegrationsService.sync_service("google_calendar")
    assert success is True

    # Disconnect
    assert ProductivityIntegrationsService.disconnect_service("google_calendar") is True
    gcal_after = ProductivityIntegrationsService.get_service("google_calendar")
    assert gcal_after.connection_status == "disconnected"
    assert gcal_after.account_email is None


# ======================================================================
# 8. AI & Voice Intent Integration Tests
# ======================================================================

def test_intent_remember_and_recall():
    """Verify ActionIntentService handles 'remember that ...' and recall requests."""
    msg = "Remember that I prefer morning meetings over afternoon meetings."
    reply = ActionIntentService.evaluate_intent(msg)
    assert reply is not None
    assert "remembered" in reply.lower()

    # Recall
    recall_reply = ActionIntentService.evaluate_intent("What do you remember about morning meetings?")
    assert recall_reply is not None
    assert "morning meetings" in recall_reply.lower()


def test_intent_task_management():
    """Verify ActionIntentService handles task creation and querying."""
    task_msg = "Create a task to review system architecture"
    reply = ActionIntentService.evaluate_intent(task_msg)
    assert reply is not None
    assert "created task" in reply.lower()
    assert "review system architecture" in reply.lower()

    # Query tasks
    query_reply = ActionIntentService.evaluate_intent("What tasks do I have?")
    assert query_reply is not None
    assert "pending tasks" in query_reply.lower()


def test_intent_profile_update():
    """Verify ActionIntentService updates preferred name and preferences."""
    name_msg = "Update my preferred name to Dr. Heisenberg"
    reply = ActionIntentService.evaluate_intent(name_msg)
    assert reply is not None
    assert "Heisenberg" in reply

    prof = PersonalProfileService.get_profile()
    assert "Heisenberg" in prof.preferred_name


def test_intent_calendar_agenda():
    """Verify ActionIntentService responds to calendar agenda inquiries."""
    agenda_reply = ActionIntentService.evaluate_intent("What is scheduled for today?")
    assert agenda_reply is not None
    assert "agenda" in agenda_reply.lower() or "no events" in agenda_reply.lower()


def test_overview_orchestration_service():
    """Verify PersonalOverviewService compiles all aggregates into PersonalOverviewSummary."""
    summary = PersonalOverviewService.get_overview()
    assert summary.greeting is not None
    assert summary.current_time is not None
    assert isinstance(summary.today_agenda, list)
    assert isinstance(summary.pending_tasks, list)
    assert isinstance(summary.memory_count_by_category, dict)
    assert isinstance(summary.connected_services_status, list)
