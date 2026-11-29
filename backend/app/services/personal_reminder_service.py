"""Persistent Scheduled Reminder Engine for HEVIKA AI.

Coordinates persistent reminders in SQLite, dispatches native Windows toast
notifications via WindowsNotificationService, prevents duplicates, and supports
snooze and dismiss operations.
"""

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    ReminderCreateRequest,
    ReminderStatusEnum,
    ScheduledReminderRecord,
)
from app.services.windows_notification_service import WindowsNotificationService

logger = get_logger("hevika.services.reminders")


class PersonalReminderService:
    """Service for persistent scheduled reminder lifecycle and notification dispatch."""

    _lock = threading.Lock()

    @classmethod
    def create_reminder(cls, request: ReminderCreateRequest) -> ScheduledReminderRecord:
        """Create a persistent reminder record."""
        now = datetime.now(timezone.utc).isoformat()
        reminder_id = str(uuid.uuid4())

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO scheduled_reminders (
                    id, task_id, event_id, title, message, remind_at,
                    status, recurrence_rule, dispatched_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
            """, (
                reminder_id,
                request.task_id,
                request.event_id,
                request.title,
                request.message,
                request.remind_at,
                ReminderStatusEnum.PENDING.value,
                request.recurrence_rule,
                now,
            ))
            conn.commit()
            logger.info(f"Created scheduled reminder {reminder_id} for {request.remind_at}")
            return ScheduledReminderRecord(
                id=reminder_id,
                task_id=request.task_id,
                event_id=request.event_id,
                title=request.title,
                message=request.message,
                remind_at=request.remind_at,
                status=ReminderStatusEnum.PENDING,
                recurrence_rule=request.recurrence_rule,
                dispatched_at=None,
                created_at=now,
            )
        finally:
            conn.close()

    @classmethod
    def get_reminder(cls, reminder_id: str) -> Optional[ScheduledReminderRecord]:
        """Fetch reminder by ID."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, task_id, event_id, title, message, remind_at,
                       status, recurrence_rule, dispatched_at, created_at
                FROM scheduled_reminders
                WHERE id = ?
            """, (reminder_id,))
            row = cur.fetchone()
            if row:
                return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def list_pending_reminders(cls) -> List[ScheduledReminderRecord]:
        """List all pending active reminders."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, task_id, event_id, title, message, remind_at,
                       status, recurrence_rule, dispatched_at, created_at
                FROM scheduled_reminders
                WHERE status = 'pending'
                ORDER BY remind_at ASC
            """)
            return [cls._row_to_record(r) for r in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def snooze_reminder(cls, reminder_id: str, snooze_minutes: int = 10) -> Optional[ScheduledReminderRecord]:
        """Snooze a reminder by extending its remind_at timestamp."""
        existing = cls.get_reminder(reminder_id)
        if not existing:
            return None

        # Calculate new remind_at
        now_dt = datetime.now(timezone.utc)
        new_remind_dt = now_dt + timedelta(minutes=snooze_minutes)
        new_remind_at = new_remind_dt.isoformat()

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE scheduled_reminders
                SET remind_at = ?, status = 'pending'
                WHERE id = ?
            """, (new_remind_at, reminder_id))
            conn.commit()
            logger.info(f"Snoozed reminder {reminder_id} by {snooze_minutes} minutes to {new_remind_at}")
            return cls.get_reminder(reminder_id)
        finally:
            conn.close()

    @classmethod
    def dismiss_reminder(cls, reminder_id: str) -> bool:
        """Mark a reminder as dismissed."""
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE scheduled_reminders
                SET status = 'dismissed'
                WHERE id = ?
            """, (reminder_id,))
            conn.commit()
            logger.info(f"Dismissed reminder {reminder_id}")
            return True
        finally:
            conn.close()

    @classmethod
    def delete_reminder_for_task(cls, task_id: str) -> None:
        """Delete pending reminders associated with a deleted task."""
        conn = get_connection()
        try:
            conn.execute("DELETE FROM scheduled_reminders WHERE task_id = ?", (task_id,))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def delete_reminder_for_event(cls, event_id: str) -> None:
        """Delete pending reminders associated with a deleted calendar event."""
        conn = get_connection()
        try:
            conn.execute("DELETE FROM scheduled_reminders WHERE event_id = ?", (event_id,))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def check_and_dispatch_due_reminders(cls) -> List[ScheduledReminderRecord]:
        """Check for reminders that have reached their scheduled time and dispatch native toasts.
        
        Handles:
        - Application restart recovery
        - Sleep/wake catchup
        - Duplicate prevention via status transition to 'dispatched'
        - Recurrence scheduling (daily, weekly, monthly)
        """
        with cls._lock:
            now_iso = datetime.now(timezone.utc).isoformat()
            dispatched_records: List[ScheduledReminderRecord] = []

            conn = get_connection()
            try:
                cur = conn.cursor()
                cur.execute("""
                    SELECT id, task_id, event_id, title, message, remind_at,
                           status, recurrence_rule, dispatched_at, created_at
                    FROM scheduled_reminders
                    WHERE status = 'pending' AND remind_at <= ?
                    ORDER BY remind_at ASC
                """, (now_iso,))
                due_rows = cur.fetchall()

                for row in due_rows:
                    r_id = row["id"]
                    title = row["title"]
                    message = row["message"]
                    rule = row["recurrence_rule"]

                    # Mark dispatched first to prevent concurrent execution
                    conn.execute("""
                        UPDATE scheduled_reminders
                        SET status = 'dispatched', dispatched_at = ?
                        WHERE id = ?
                    """, (now_iso, r_id))
                    conn.commit()

                    # Dispatch native Windows toast
                    try:
                        WindowsNotificationService.send_toast_notification(
                            title=f"Reminder: {title}",
                            message=message,
                            notification_type="reminder",
                            metadata={"reminder_id": r_id, "task_id": row["task_id"], "event_id": row["event_id"]},
                        )
                    except Exception as e:
                        logger.error(f"Failed to dispatch toast notification for reminder {r_id}: {e}")

                    # Handle recurrence rule if configured
                    if rule:
                        cls._schedule_next_recurrence(row, conn)

                    dispatched_records.append(cls._row_to_record(row))

                return dispatched_records
            finally:
                conn.close()

    @classmethod
    def _schedule_next_recurrence(cls, row: Any, conn: Any) -> None:
        """Calculate and schedule next recurring reminder occurrence."""
        rule = (row["recurrence_rule"] or "").lower()
        try:
            remind_dt = datetime.fromisoformat(row["remind_at"].replace("Z", "+00:00"))
        except Exception:
            remind_dt = datetime.now(timezone.utc)

        if rule == "daily":
            next_dt = remind_dt + timedelta(days=1)
        elif rule == "weekly":
            next_dt = remind_dt + timedelta(weeks=1)
        elif rule == "monthly":
            next_dt = remind_dt + timedelta(days=30)
        else:
            return

        next_iso = next_dt.isoformat()
        new_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        conn.execute("""
            INSERT INTO scheduled_reminders (
                id, task_id, event_id, title, message, remind_at,
                status, recurrence_rule, dispatched_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, NULL, ?)
        """, (
            new_id,
            row["task_id"],
            row["event_id"],
            row["title"],
            row["message"],
            next_iso,
            row["recurrence_rule"],
            now,
        ))
        conn.commit()
        logger.info(f"Scheduled next recurring reminder {new_id} ({rule}) for {next_iso}")

    @staticmethod
    def _row_to_record(row: Any) -> ScheduledReminderRecord:
        """Convert a SQLite Row into a ScheduledReminderRecord Pydantic model."""
        return ScheduledReminderRecord(
            id=row["id"],
            task_id=row["task_id"],
            event_id=row["event_id"],
            title=row["title"],
            message=row["message"],
            remind_at=row["remind_at"],
            status=ReminderStatusEnum(row["status"]),
            recurrence_rule=row["recurrence_rule"],
            dispatched_at=row["dispatched_at"],
            created_at=row["created_at"],
        )
