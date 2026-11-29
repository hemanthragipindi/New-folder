"""Two-Way Delta Synchronization Engine for HEVIKA Phase 9.

Synchronizes conversations, personal memories, tasks, reminders, calendar events,
and autonomous workflow states between Windows Desktop and companion mobile devices.
Features:
- Append-only sync change log for incremental pull.
- Batch offline push with Last-Write-Wins conflict resolution.
- Remote workflow monitoring and cryptographic single-use approvals.
- High-efficiency delta payloads minimizing mobile battery and bandwidth usage.
"""

from datetime import datetime, timezone
import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.cross_device import (
    SyncChangeItem,
    SyncEntityTypeEnum,
    SyncOperationEnum,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
)
from app.services.workflow_approval_service import WorkflowApprovalService

logger = get_logger("hevika.services.cross_device_sync")


class CrossDeviceSyncService:
    """Orchestrates bi-directional delta synchronization between desktop and mobile."""

    @classmethod
    def record_change(
        cls,
        entity_type: SyncEntityTypeEnum,
        entity_id: str,
        operation: SyncOperationEnum,
        data: Dict[str, Any],
        source_device_id: str = "desktop",
    ) -> str:
        """Record an entity mutation to the sync change log."""
        log_id = f"sync_{uuid.uuid4().hex[:12]}"
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO sync_change_log (
                    id, entity_type, entity_id, operation, data_json, timestamp, source_device_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                log_id,
                entity_type.value if hasattr(entity_type, "value") else str(entity_type),
                entity_id,
                operation.value if hasattr(operation, "value") else str(operation),
                json.dumps(data),
                now_str,
                source_device_id,
            ))
            conn.commit()
            return log_id
        finally:
            conn.close()

    @classmethod
    def pull_changes(
        cls,
        since_timestamp: Optional[str] = None,
        limit: int = 100,
        device_id: Optional[str] = None,
    ) -> SyncPullResponse:
        """Retrieve incremental changes recorded after since_timestamp."""
        now_str = datetime.now(timezone.utc).isoformat()
        since = since_timestamp or "1970-01-01T00:00:00"
        conn = get_connection()
        changes: List[SyncChangeItem] = []
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, entity_type, entity_id, operation, data_json, timestamp, source_device_id
                FROM sync_change_log
                WHERE timestamp > ?
                ORDER BY timestamp ASC
                LIMIT ?
            """, (since, limit + 1))
            rows = cur.fetchall()

            has_more = len(rows) > limit
            target_rows = rows[:limit]

            latest_cursor = since
            for r in target_rows:
                # Exclude echo mutations originally pushed by the requesting device
                if device_id and r["source_device_id"] == device_id:
                    latest_cursor = r["timestamp"]
                    continue

                changes.append(SyncChangeItem(
                    id=r["id"],
                    entity_type=SyncEntityTypeEnum(r["entity_type"]),
                    entity_id=r["entity_id"],
                    operation=SyncOperationEnum(r["operation"]),
                    data=json.loads(r["data_json"] or "{}"),
                    timestamp=r["timestamp"],
                    source_device_id=r["source_device_id"],
                ))
                latest_cursor = r["timestamp"]

            return SyncPullResponse(
                changes=changes,
                cursor=latest_cursor,
                server_time=now_str,
                has_more=has_more,
            )
        finally:
            conn.close()

    @classmethod
    def push_changes(cls, request: SyncPushRequest) -> SyncPushResponse:
        """Apply a batch of mutations uploaded from mobile companion."""
        device_id = request.device_id
        applied_count = 0
        failed_count = 0
        errors: List[str] = []
        latest_cursor = datetime.now(timezone.utc).isoformat()

        conn = get_connection()
        try:
            for item in request.changes:
                try:
                    success = cls._apply_single_change(conn, item, device_id)
                    if success:
                        applied_count += 1
                        latest_cursor = item.timestamp
                    else:
                        failed_count += 1
                except Exception as ex:
                    logger.error(f"Failed applying sync item {item.entity_type}:{item.entity_id}: {ex}")
                    failed_count += 1
                    errors.append(f"{item.entity_id}: {str(ex)}")

            conn.commit()
        finally:
            conn.close()

        return SyncPushResponse(
            applied_count=applied_count,
            failed_count=failed_count,
            cursor=latest_cursor,
            errors=errors,
        )

    @classmethod
    def _apply_single_change(
        cls,
        conn: Any,
        item: SyncChangeItem,
        source_device_id: str,
    ) -> bool:
        """Apply a single entity change to SQLite tables with conflict resolution."""
        etype = item.entity_type
        op = item.operation
        data = item.data or {}
        eid = item.entity_id
        now_str = item.timestamp or datetime.now(timezone.utc).isoformat()

        # 1. Personal Tasks
        if etype == SyncEntityTypeEnum.TASK:
            if op == SyncOperationEnum.DELETE:
                conn.execute("DELETE FROM personal_tasks WHERE id = ?", (eid,))
            else:
                conn.execute("""
                    INSERT INTO personal_tasks (
                        id, title, description, category, priority, status,
                        created_at, due_date, reminder_date, completed_at,
                        project_id, project_name, recurrence_rule
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        description = excluded.description,
                        category = excluded.category,
                        priority = excluded.priority,
                        status = excluded.status,
                        due_date = excluded.due_date,
                        reminder_date = excluded.reminder_date,
                        completed_at = excluded.completed_at,
                        project_id = excluded.project_id,
                        project_name = excluded.project_name,
                        recurrence_rule = excluded.recurrence_rule
                    WHERE personal_tasks.created_at <= excluded.created_at
                """, (
                    eid,
                    data.get("title", "Untitled Task"),
                    data.get("description"),
                    data.get("category", "general"),
                    data.get("priority", "medium"),
                    data.get("status", "todo"),
                    data.get("created_at", now_str),
                    data.get("due_date"),
                    data.get("reminder_date"),
                    data.get("completed_at"),
                    data.get("project_id"),
                    data.get("project_name"),
                    data.get("recurrence_rule"),
                ))

        # 2. Scheduled Reminders
        elif etype == SyncEntityTypeEnum.REMINDER:
            if op == SyncOperationEnum.DELETE:
                conn.execute("DELETE FROM scheduled_reminders WHERE id = ?", (eid,))
            else:
                conn.execute("""
                    INSERT INTO scheduled_reminders (
                        id, task_id, event_id, title, message, remind_at, status, recurrence_rule, dispatched_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        message = excluded.message,
                        remind_at = excluded.remind_at,
                        status = excluded.status,
                        dispatched_at = excluded.dispatched_at
                """, (
                    eid,
                    data.get("task_id"),
                    data.get("event_id"),
                    data.get("title", "Reminder"),
                    data.get("message", ""),
                    data.get("remind_at", now_str),
                    data.get("status", "pending"),
                    data.get("recurrence_rule"),
                    data.get("dispatched_at"),
                    data.get("created_at", now_str),
                ))

        # 3. Calendar Events
        elif etype == SyncEntityTypeEnum.CALENDAR_EVENT:
            if op == SyncOperationEnum.DELETE:
                conn.execute("DELETE FROM calendar_events WHERE id = ?", (eid,))
            else:
                conn.execute("""
                    INSERT INTO calendar_events (
                        id, title, description, start_time, end_time, is_all_day,
                        location, category, recurrence_rule, reminder_minutes_before,
                        task_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        description = excluded.description,
                        start_time = excluded.start_time,
                        end_time = excluded.end_time,
                        is_all_day = excluded.is_all_day,
                        location = excluded.location,
                        category = excluded.category,
                        updated_at = excluded.updated_at
                    WHERE calendar_events.updated_at <= excluded.updated_at
                """, (
                    eid,
                    data.get("title", "Event"),
                    data.get("description"),
                    data.get("start_time", now_str),
                    data.get("end_time", now_str),
                    1 if data.get("is_all_day") else 0,
                    data.get("location"),
                    data.get("category", "event"),
                    data.get("recurrence_rule"),
                    data.get("reminder_minutes_before", 15),
                    data.get("task_id"),
                    data.get("created_at", now_str),
                    now_str,
                ))

        # 4. Personal Memories
        elif etype == SyncEntityTypeEnum.PERSONAL_MEMORY:
            if op == SyncOperationEnum.DELETE:
                conn.execute("DELETE FROM personal_memories WHERE id = ?", (eid,))
            else:
                conn.execute("""
                    INSERT INTO personal_memories (
                        id, category, content, created_at, updated_at, source,
                        approval_status, expires_at, status, tags_json, confidence
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        category = excluded.category,
                        content = excluded.content,
                        updated_at = excluded.updated_at,
                        approval_status = excluded.approval_status,
                        status = excluded.status,
                        tags_json = excluded.tags_json
                    WHERE personal_memories.updated_at <= excluded.updated_at
                """, (
                    eid,
                    data.get("category", "general"),
                    data.get("content", ""),
                    data.get("created_at", now_str),
                    now_str,
                    data.get("source", "mobile_companion"),
                    data.get("approval_status", "approved"),
                    data.get("expires_at"),
                    data.get("status", "active"),
                    json.dumps(data.get("tags", [])),
                    data.get("confidence", 1.0),
                ))

        # 5. Conversations
        elif etype == SyncEntityTypeEnum.CONVERSATION:
            if op == SyncOperationEnum.DELETE:
                conn.execute("DELETE FROM conversations WHERE id = ?", (eid,))
            else:
                conn.execute("""
                    INSERT INTO conversations (id, title, model, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        title = excluded.title,
                        updated_at = excluded.updated_at
                    WHERE conversations.updated_at <= excluded.updated_at
                """, (
                    eid,
                    data.get("title", "Mobile Conversation"),
                    data.get("model", "llama3.2:latest"),
                    data.get("created_at", now_str),
                    now_str,
                ))

        # 6. Messages
        elif etype == SyncEntityTypeEnum.MESSAGE:
            if op != SyncOperationEnum.DELETE:
                cid = data.get("conversation_id", "default")
                # Ensure conversation exists
                conn.execute("""
                    INSERT OR IGNORE INTO conversations (id, title, model, created_at, updated_at)
                    VALUES (?, 'Mobile Chat', 'llama3.2:latest', ?, ?)
                """, (cid, now_str, now_str))

                conn.execute("""
                    INSERT INTO messages (id, conversation_id, role, content, created_at, tokens)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        content = excluded.content
                """, (
                    eid,
                    cid,
                    data.get("role", "user"),
                    data.get("content", ""),
                    data.get("created_at", now_str),
                    data.get("tokens", 0),
                ))

        # Record to sync change log so other subscribers get the update
        log_id = f"sync_{uuid.uuid4().hex[:12]}"
        conn.execute("""
            INSERT INTO sync_change_log (
                id, entity_type, entity_id, operation, data_json, timestamp, source_device_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            log_id,
            etype.value if hasattr(etype, "value") else str(etype),
            eid,
            op.value if hasattr(op, "value") else str(op),
            json.dumps(data),
            now_str,
            source_device_id,
        ))
        return True

    @classmethod
    def get_workflows_for_mobile(cls, limit: int = 15) -> Dict[str, Any]:
        """Fetch active workflows and pending approvals formatted for mobile companion."""
        conn = get_connection()
        workflows = []
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, title, goal, status, total_steps, completed_steps,
                       failed_steps, requires_approval, created_at, updated_at
                FROM workflows
                ORDER BY updated_at DESC
                LIMIT ?
            """, (limit,))
            w_rows = cur.fetchall()
            for r in w_rows:
                workflows.append({
                    "id": r["id"],
                    "title": r["title"],
                    "goal": r["goal"],
                    "status": r["status"],
                    "total_steps": r["total_steps"],
                    "completed_steps": r["completed_steps"],
                    "failed_steps": r["failed_steps"],
                    "requires_approval": bool(r["requires_approval"]),
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                })

            # Fetch pending approvals using WorkflowApprovalService
            pending_approvals = WorkflowApprovalService.list_pending_approvals()
            approvals_data = [
                {
                    "id": a.id,
                    "workflow_id": a.workflow_id,
                    "step_id": a.step_id,
                    "action_type": a.action_type,
                    "action_summary": a.action_summary,
                    "parameters": a.parameters,
                    "risk_level": a.risk_level.value if hasattr(a.risk_level, "value") else str(a.risk_level),
                    "confirmation_token": a.confirmation_token,
                    "expires_at": a.expires_at,
                    "created_at": a.created_at,
                }
                for a in pending_approvals
            ]

            return {
                "workflows": workflows,
                "pending_approvals": approvals_data,
            }
        finally:
            conn.close()

    @classmethod
    def remote_workflow_decision(
        cls,
        device_id: str,
        approval_id: str,
        confirmation_token: str,
        approved: bool,
        reason: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Submit a remote approval or rejection decision from Android device."""
        decision = "approve" if approved else "reject"
        decided_by = f"mobile_companion:{device_id}"
        success, message, _ = WorkflowApprovalService.decide_approval(
            token=confirmation_token,
            decision=decision,
            decided_by=decided_by,
            reason=reason or "Remote decision via Android companion",
        )
        return success, message
