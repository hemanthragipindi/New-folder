"""Task Management Engine Service for HEVIKA AI.

Provides comprehensive local task management:
- Task CRUD, priority levels, categories, projects
- Automatic scheduled reminder synchronization
- Overdue, upcoming, and completion tracking
- Task filtering, search, and status lifecycles
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    ReminderCreateRequest,
    TaskCreateRequest,
    TaskFilter,
    TaskPriorityEnum,
    TaskRecord,
    TaskStatusEnum,
    TaskUpdateRequest,
)
from app.services.personal_reminder_service import PersonalReminderService

logger = get_logger("hevika.services.tasks")


class PersonalTaskService:
    """Service for managing tasks, project organization, and reminder linkages."""

    @classmethod
    def create_task(cls, request: TaskCreateRequest) -> TaskRecord:
        """Create a new task and optionally schedule an attached reminder."""
        task_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO personal_tasks (
                    id, title, description, category, priority, status,
                    created_at, due_date, reminder_date, completed_at,
                    project_id, project_name, recurrence_rule
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """, (
                task_id,
                request.title.strip(),
                request.description,
                request.category.strip().lower() if request.category else "general",
                request.priority.value,
                TaskStatusEnum.TODO.value,
                now,
                request.due_date,
                request.reminder_date,
                request.project_id,
                request.project_name,
                request.recurrence_rule,
            ))
            conn.commit()

            # Schedule reminder if requested
            if request.reminder_date:
                try:
                    PersonalReminderService.create_reminder(
                        ReminderCreateRequest(
                            task_id=task_id,
                            title=f"Task: {request.title}",
                            message=request.description or f"Due date: {request.due_date or 'Today'}",
                            remind_at=request.reminder_date,
                            recurrence_rule=request.recurrence_rule,
                        )
                    )
                except Exception as e:
                    logger.error(f"Failed to auto-schedule reminder for task {task_id}: {e}")

            record = cls.get_task(task_id)
            logger.info(f"Created task {task_id}: '{request.title}' (priority={request.priority.value})")
            return record or TaskRecord(
                id=task_id,
                title=request.title.strip(),
                description=request.description,
                category=request.category,
                priority=request.priority,
                status=TaskStatusEnum.TODO,
                created_at=now,
                due_date=request.due_date,
                reminder_date=request.reminder_date,
                completed_at=None,
                project_id=request.project_id,
                project_name=request.project_name,
                recurrence_rule=request.recurrence_rule,
            )
        finally:
            conn.close()

    @classmethod
    def get_task(cls, task_id: str) -> Optional[TaskRecord]:
        """Fetch a single task record by ID."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, description, category, priority, status,
                       created_at, due_date, reminder_date, completed_at,
                       project_id, project_name, recurrence_rule
                FROM personal_tasks
                WHERE id = ?
            """, (task_id,))
            row = cur.fetchone()
            if row:
                return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def update_task(cls, task_id: str, request: TaskUpdateRequest) -> Tuple[Optional[TaskRecord], Optional[str]]:
        """Update fields of an existing task."""
        existing = cls.get_task(task_id)
        if not existing:
            return None, "Task not found."

        new_title = request.title.strip() if request.title is not None else existing.title
        new_desc = request.description if request.description is not None else existing.description
        new_cat = request.category.strip().lower() if request.category is not None else existing.category
        new_pri = request.priority.value if request.priority is not None else existing.priority.value
        new_stat = request.status.value if request.status is not None else existing.status.value
        new_due = request.due_date if request.due_date is not None else existing.due_date
        new_remind = request.reminder_date if request.reminder_date is not None else existing.reminder_date
        new_proj_id = request.project_id if request.project_id is not None else existing.project_id
        new_proj_name = request.project_name if request.project_name is not None else existing.project_name
        new_rec = request.recurrence_rule if request.recurrence_rule is not None else existing.recurrence_rule

        # Handle completion timestamp
        completed_at = existing.completed_at
        if request.status == TaskStatusEnum.COMPLETED and existing.status != TaskStatusEnum.COMPLETED:
            completed_at = datetime.now(timezone.utc).isoformat()
        elif request.status and request.status != TaskStatusEnum.COMPLETED:
            completed_at = None

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE personal_tasks
                SET title = ?, description = ?, category = ?, priority = ?,
                    status = ?, due_date = ?, reminder_date = ?, completed_at = ?,
                    project_id = ?, project_name = ?, recurrence_rule = ?
                WHERE id = ?
            """, (
                new_title,
                new_desc,
                new_cat,
                new_pri,
                new_stat,
                new_due,
                new_remind,
                completed_at,
                new_proj_id,
                new_proj_name,
                new_rec,
                task_id,
            ))
            conn.commit()

            # Reschedule reminder if reminder_date changed
            if request.reminder_date and request.reminder_date != existing.reminder_date:
                PersonalReminderService.delete_reminder_for_task(task_id)
                PersonalReminderService.create_reminder(
                    ReminderCreateRequest(
                        task_id=task_id,
                        title=f"Task: {new_title}",
                        message=new_desc or f"Due date: {new_due or 'Today'}",
                        remind_at=request.reminder_date,
                        recurrence_rule=new_rec,
                    )
                )

            logger.info(f"Updated task {task_id}: status={new_stat}")
            return cls.get_task(task_id), None
        finally:
            conn.close()

    @classmethod
    def delete_task(cls, task_id: str) -> bool:
        """Delete task and any associated scheduled reminders."""
        PersonalReminderService.delete_reminder_for_task(task_id)
        conn = get_connection()
        try:
            conn.execute("DELETE FROM personal_tasks WHERE id = ?", (task_id,))
            conn.commit()
            logger.info(f"Deleted task {task_id}")
            return True
        finally:
            conn.close()

    @classmethod
    def mark_task_completed(cls, task_id: str) -> Optional[TaskRecord]:
        """Mark task as completed."""
        rec, _ = cls.update_task(task_id, TaskUpdateRequest(status=TaskStatusEnum.COMPLETED))
        return rec

    @classmethod
    def reopen_task(cls, task_id: str) -> Optional[TaskRecord]:
        """Reopen a completed task."""
        rec, _ = cls.update_task(task_id, TaskUpdateRequest(status=TaskStatusEnum.TODO))
        return rec

    @classmethod
    def query_tasks(cls, filter_params: TaskFilter) -> List[TaskRecord]:
        """Search and filter tasks."""
        conn = get_connection()
        try:
            sql = """
                SELECT id, title, description, category, priority, status,
                       created_at, due_date, reminder_date, completed_at,
                       project_id, project_name, recurrence_rule
                FROM personal_tasks
                WHERE 1=1
            """
            params: List[Any] = []

            if filter_params.status:
                sql += " AND status = ?"
                params.append(filter_params.status.value)
            elif filter_params.is_completed is not None:
                if filter_params.is_completed:
                    sql += " AND status = 'completed'"
                else:
                    sql += " AND status != 'completed'"

            if filter_params.priority:
                sql += " AND priority = ?"
                params.append(filter_params.priority.value)

            if filter_params.category:
                sql += " AND category = ?"
                params.append(filter_params.category.lower())

            if filter_params.query:
                sql += " AND (title LIKE ? OR description LIKE ? OR project_name LIKE ?)"
                q = f"%{filter_params.query.strip()}%"
                params.extend([q, q, q])

            sql += " ORDER BY CASE priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END, created_at DESC LIMIT ? OFFSET ?"
            params.extend([filter_params.limit, filter_params.offset])

            cur = conn.cursor()
            cur.execute(sql, params)
            return [cls._row_to_record(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def get_pending_tasks(cls, limit: int = 50) -> List[TaskRecord]:
        """Fetch incomplete tasks (todo or in_progress)."""
        return cls.query_tasks(TaskFilter(is_completed=False, limit=limit))

    @classmethod
    def get_overdue_tasks(cls) -> List[TaskRecord]:
        """Fetch tasks whose due_date is in the past and status is not completed."""
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, description, category, priority, status,
                       created_at, due_date, reminder_date, completed_at,
                       project_id, project_name, recurrence_rule
                FROM personal_tasks
                WHERE status != 'completed' AND status != 'cancelled'
                  AND due_date IS NOT NULL AND due_date < ?
                ORDER BY due_date ASC
            """, (now_iso,))
            return [cls._row_to_record(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def get_upcoming_tasks(cls, days: int = 7) -> List[TaskRecord]:
        """Fetch tasks due within the next N days."""
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        future_iso = (now_dt + timedelta(days=days)).isoformat()

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, description, category, priority, status,
                       created_at, due_date, reminder_date, completed_at,
                       project_id, project_name, recurrence_rule
                FROM personal_tasks
                WHERE status != 'completed' AND status != 'cancelled'
                  AND due_date IS NOT NULL AND due_date >= ? AND due_date <= ?
                ORDER BY due_date ASC
            """, (now_iso, future_iso))
            return [cls._row_to_record(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def get_recently_completed_tasks(cls, limit: int = 10) -> List[TaskRecord]:
        """Fetch recently completed tasks."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, description, category, priority, status,
                       created_at, due_date, reminder_date, completed_at,
                       project_id, project_name, recurrence_rule
                FROM personal_tasks
                WHERE status = 'completed'
                ORDER BY completed_at DESC LIMIT ?
            """, (limit,))
            return [cls._row_to_record(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row: Any) -> TaskRecord:
        """Convert a SQLite Row into a TaskRecord Pydantic model."""
        return TaskRecord(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            category=row["category"],
            priority=TaskPriorityEnum(row["priority"]),
            status=TaskStatusEnum(row["status"]),
            created_at=row["created_at"],
            due_date=row["due_date"],
            reminder_date=row["reminder_date"],
            completed_at=row["completed_at"],
            project_id=row["project_id"],
            project_name=row["project_name"],
            recurrence_rule=row["recurrence_rule"],
        )
