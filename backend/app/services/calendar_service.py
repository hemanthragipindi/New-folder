"""Calendar Intelligence Engine Service for HEVIKA AI.

Provides local-first calendar and scheduling capabilities:
- Timezone-aware event scheduling and management
- Month, week, and day range views
- Today's agenda and upcoming event queries
- Conflict detection between overlapping schedules
- Automatic reminder scheduling via PersonalReminderService
- Task integration linkage
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    CalendarEventRecord,
    CalendarEventUpdateRequest,
    CalendarViewFilter,
    ConflictDetectionResult,
    EventCategoryEnum,
    ReminderCreateRequest,
)
from app.services.personal_reminder_service import PersonalReminderService

logger = get_logger("hevika.services.calendar")


class CalendarService:
    """Service for managing calendar events, schedules, agendas, and conflict detection."""

    @staticmethod
    def _record_sync(entity_id: str, operation: str, data: dict, owner_id: str = "primary_user") -> None:
        try:
            from app.models.cross_device import SyncEntityTypeEnum, SyncOperationEnum
            from app.services.cross_device_sync_service import CrossDeviceSyncService
            CrossDeviceSyncService.record_change(
                entity_type=SyncEntityTypeEnum.CALENDAR_EVENT,
                entity_id=entity_id,
                operation=SyncOperationEnum(operation),
                data=data,
                source_device_id="desktop",
                owner_id=owner_id or "primary_user",
            )
        except Exception:
            pass

    @classmethod
    def create_event(cls, request: CalendarEventCreateRequest, owner_id: str = "primary_user") -> Tuple[CalendarEventRecord, ConflictDetectionResult]:
        """Create a new owner-scoped calendar event with conflict detection and optional reminder."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        event_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        conflicts = cls.detect_conflicts(request.start_time, request.end_time, owner_id=resolved_owner)

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO calendar_events (
                    id, title, description, start_time, end_time, is_all_day,
                    location, category, recurrence_rule, reminder_minutes_before,
                    task_id, created_at, updated_at, owner_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event_id,
                request.title.strip(),
                request.description,
                request.start_time,
                request.end_time,
                1 if request.is_all_day else 0,
                request.location,
                request.category.value,
                request.recurrence_rule,
                request.reminder_minutes_before,
                request.task_id,
                now,
                now,
                resolved_owner,
            ))
            conn.commit()

            if request.reminder_minutes_before and request.reminder_minutes_before > 0:
                try:
                    start_dt = datetime.fromisoformat(request.start_time.replace("Z", "+00:00"))
                    remind_dt = start_dt - timedelta(minutes=request.reminder_minutes_before)
                    PersonalReminderService.create_reminder(
                        ReminderCreateRequest(
                            event_id=event_id,
                            title=f"Upcoming Event: {request.title}",
                            message=f"Starts in {request.reminder_minutes_before}m at {request.start_time}" + (f" ({request.location})" if request.location else ""),
                            remind_at=remind_dt.isoformat(),
                            recurrence_rule=request.recurrence_rule,
                        ),
                        owner_id=resolved_owner,
                    )
                except Exception as e:
                    logger.error(f"Failed to auto-schedule reminder for event {event_id}: {e}")

            record = cls.get_event(event_id, owner_id=resolved_owner) or CalendarEventRecord(
                id=event_id,
                title=request.title.strip(),
                description=request.description,
                start_time=request.start_time,
                end_time=request.end_time,
                is_all_day=request.is_all_day,
                location=request.location,
                category=request.category,
                recurrence_rule=request.recurrence_rule,
                reminder_minutes_before=request.reminder_minutes_before,
                task_id=request.task_id,
                created_at=now,
                updated_at=now,
            )
            cls._record_sync(event_id, "insert", record.model_dump(), owner_id=resolved_owner)
            logger.info(f"Created calendar event {event_id}: '{request.title}' ({request.start_time} - {request.end_time})")
            return record, conflicts
        finally:
            conn.close()

    @classmethod
    def get_event(cls, event_id: str, owner_id: str = "primary_user") -> Optional[CalendarEventRecord]:
        """Fetch an owned event by ID."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, description, start_time, end_time, is_all_day,
                       location, category, recurrence_rule, reminder_minutes_before,
                       task_id, created_at, updated_at
                FROM calendar_events
                WHERE id = ? AND owner_id = ?
            """, (event_id, resolved_owner))
            row = cur.fetchone()
            if row:
                return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def update_event(cls, event_id: str, request: CalendarEventUpdateRequest, owner_id: str = "primary_user") -> Tuple[Optional[CalendarEventRecord], Optional[str]]:
        """Update fields of an existing owned calendar event."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        existing = cls.get_event(event_id, owner_id=resolved_owner)
        if not existing:
            return None, "Event not found."

        new_title = request.title.strip() if request.title is not None else existing.title
        new_desc = request.description if request.description is not None else existing.description
        new_start = request.start_time if request.start_time is not None else existing.start_time
        new_end = request.end_time if request.end_time is not None else existing.end_time
        new_all_day = request.is_all_day if request.is_all_day is not None else existing.is_all_day
        new_loc = request.location if request.location is not None else existing.location
        new_cat = request.category.value if request.category is not None else existing.category.value
        new_rec = request.recurrence_rule if request.recurrence_rule is not None else existing.recurrence_rule
        new_remind = request.reminder_minutes_before if request.reminder_minutes_before is not None else existing.reminder_minutes_before
        new_task = request.task_id if request.task_id is not None else existing.task_id
        now = datetime.now(timezone.utc).isoformat()

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE calendar_events
                SET title = ?, description = ?, start_time = ?, end_time = ?,
                    is_all_day = ?, location = ?, category = ?, recurrence_rule = ?,
                    reminder_minutes_before = ?, task_id = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?
            """, (
                new_title,
                new_desc,
                new_start,
                new_end,
                1 if new_all_day else 0,
                new_loc,
                new_cat,
                new_rec,
                new_remind,
                new_task,
                now,
                event_id,
                resolved_owner,
            ))
            conn.commit()

            if request.start_time or request.reminder_minutes_before is not None:
                PersonalReminderService.delete_reminder_for_event(event_id, owner_id=resolved_owner)
                if new_remind and new_remind > 0:
                    try:
                        start_dt = datetime.fromisoformat(new_start.replace("Z", "+00:00"))
                        remind_dt = start_dt - timedelta(minutes=new_remind)
                        PersonalReminderService.create_reminder(
                            ReminderCreateRequest(
                                event_id=event_id,
                                title=f"Upcoming Event: {new_title}",
                                message=f"Starts in {new_remind}m at {new_start}" + (f" ({new_loc})" if new_loc else ""),
                                remind_at=remind_dt.isoformat(),
                                recurrence_rule=new_rec,
                            ),
                            owner_id=resolved_owner,
                        )
                    except Exception as e:
                        logger.error(f"Failed to reschedule reminder for event {event_id}: {e}")

            updated = cls.get_event(event_id, owner_id=resolved_owner)
            if updated:
                cls._record_sync(event_id, "update", updated.model_dump(), owner_id=resolved_owner)
            logger.info(f"Updated calendar event {event_id}")
            return updated, None
        finally:
            conn.close()

    @classmethod
    def delete_event(cls, event_id: str, owner_id: str = "primary_user") -> bool:
        """Delete an owned calendar event and its scheduled reminders."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        PersonalReminderService.delete_reminder_for_event(event_id, owner_id=resolved_owner)
        conn = get_connection()
        try:
            cur = conn.execute("DELETE FROM calendar_events WHERE id = ? AND owner_id = ?", (event_id, resolved_owner))
            conn.commit()
            deleted = cur.rowcount > 0
            if deleted:
                cls._record_sync(event_id, "delete", {"id": event_id}, owner_id=resolved_owner)
            logger.info(f"Deleted calendar event {event_id}")
            return deleted
        finally:
            conn.close()

    @classmethod
    def query_events_in_range(
        cls,
        start_range: str,
        end_range: str,
        category: Optional[EventCategoryEnum] = None,
        owner_id: str = "primary_user",
    ) -> List[CalendarEventRecord]:
        """Fetch all owned events intersecting a given date-time window."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        conn = get_connection()
        try:
            sql = """
                SELECT id, title, description, start_time, end_time, is_all_day,
                       location, category, recurrence_rule, reminder_minutes_before,
                       task_id, created_at, updated_at
                FROM calendar_events
                WHERE owner_id = ? AND end_time >= ? AND start_time <= ?
            """
            params: List[Any] = [resolved_owner, start_range, end_range]

            if category:
                sql += " AND category = ?"
                params.append(category.value)

            sql += " ORDER BY start_time ASC"

            cur = conn.cursor()
            cur.execute(sql, params)
            return [cls._row_to_record(r) for r in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def get_today_agenda(cls, owner_id: str = "primary_user") -> List[CalendarEventRecord]:
        """Fetch events scheduled for today (local day bounds) for owner_id."""
        now = datetime.now()
        start_of_day = datetime(now.year, now.month, now.day, 0, 0, 0).astimezone().isoformat()
        end_of_day = datetime(now.year, now.month, now.day, 23, 59, 59).astimezone().isoformat()
        return cls.query_events_in_range(start_of_day, end_of_day, owner_id=owner_id)

    @classmethod
    def get_upcoming_events(cls, days: int = 7, owner_id: str = "primary_user") -> List[CalendarEventRecord]:
        """Fetch upcoming events for the next N days for owner_id."""
        now_dt = datetime.now().astimezone()
        now_iso = now_dt.isoformat()
        future_iso = (now_dt + timedelta(days=days)).isoformat()
        return cls.query_events_in_range(now_iso, future_iso, owner_id=owner_id)

    @classmethod
    def detect_conflicts(
        cls,
        start_time: str,
        end_time: str,
        exclude_event_id: Optional[str] = None,
        owner_id: str = "primary_user",
    ) -> ConflictDetectionResult:
        """Detect any overlapping owned events for the proposed time interval."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        conn = get_connection()
        try:
            sql = """
                SELECT id, title, description, start_time, end_time, is_all_day,
                       location, category, recurrence_rule, reminder_minutes_before,
                       task_id, created_at, updated_at
                FROM calendar_events
                WHERE owner_id = ? AND start_time < ? AND end_time > ?
            """
            params = [resolved_owner, end_time, start_time]

            if exclude_event_id:
                sql += " AND id != ?"
                params.append(exclude_event_id)

            cur = conn.cursor()
            cur.execute(sql, params)
            conflicts = [cls._row_to_record(r) for r in cur.fetchall()]
            return ConflictDetectionResult(
                has_conflict=len(conflicts) > 0,
                conflicting_events=conflicts,
            )
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row: Any) -> CalendarEventRecord:
        """Convert a SQLite Row into a CalendarEventRecord Pydantic model."""
        return CalendarEventRecord(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            start_time=row["start_time"],
            end_time=row["end_time"],
            is_all_day=bool(row["is_all_day"]),
            location=row["location"],
            category=EventCategoryEnum(row["category"]),
            recurrence_rule=row["recurrence_rule"],
            reminder_minutes_before=row["reminder_minutes_before"],
            task_id=row["task_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
