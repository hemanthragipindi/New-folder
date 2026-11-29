"""Workflow Scheduler Service for HEVIKA Autonomous Workflows (Phase 7).

Manages recurring and one-time scheduled workflows.
Revalidates permissions before execution, avoids duplicate runs, and integrates
with Windows notifications.
"""

from datetime import datetime, timedelta, timezone
import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.workflow_engine import (
    ScheduleTypeEnum,
    WorkflowModel,
    WorkflowScheduleCreateRequest,
    WorkflowScheduleItem,
    WorkflowStatusEnum,
)
from app.services.agent_orchestrator_service import AgentOrchestratorService
from app.services.workflow_planner_service import WorkflowPlannerService

logger = get_logger("hevika.services.workflow_scheduler")


class WorkflowSchedulerService:
    """Manages scheduled and recurring autonomous workflows."""

    @classmethod
    def create_schedule(cls, req: WorkflowScheduleCreateRequest) -> WorkflowScheduleItem:
        """Register a new recurring or one-time workflow schedule."""
        schedule_id = f"sch_{uuid.uuid4().hex[:12]}"
        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()

        # Compute next run time if not provided
        if req.next_run_at:
            next_run_str = req.next_run_at
        else:
            if req.schedule_type == ScheduleTypeEnum.DAILY:
                next_run_str = (now_dt + timedelta(days=1)).isoformat()
            elif req.schedule_type == ScheduleTypeEnum.WEEKLY:
                next_run_str = (now_dt + timedelta(weeks=1)).isoformat()
            else:
                next_run_str = (now_dt + timedelta(hours=1)).isoformat()

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO workflow_schedules (
                    id, workflow_id, title, goal, template_id, schedule_type,
                    cron_expression, next_run_at, is_active, required_permissions_json,
                    created_at, updated_at
                ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, 1, '["autonomous_workflows"]', ?, ?)
            """, (
                schedule_id,
                req.title,
                req.goal,
                req.template_id,
                req.schedule_type.value,
                req.cron_expression,
                next_run_str,
                now_str,
                now_str,
            ))
            conn.commit()

            return WorkflowScheduleItem(
                id=schedule_id,
                title=req.title,
                goal=req.goal,
                template_id=req.template_id,
                schedule_type=req.schedule_type,
                cron_expression=req.cron_expression,
                next_run_at=next_run_str,
                last_run_at=None,
                is_active=True,
                required_permissions=["autonomous_workflows"],
                created_at=now_str,
                updated_at=now_str,
            )
        finally:
            conn.close()

    @classmethod
    def list_schedules(cls) -> List[WorkflowScheduleItem]:
        """List all active and inactive workflow schedules."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workflow_schedules ORDER BY next_run_at ASC")
            rows = cur.fetchall()
            return [cls._row_to_item(r) for r in rows]
        finally:
            conn.close()

    @classmethod
    def toggle_schedule(cls, schedule_id: str, is_active: Optional[bool] = None) -> Optional[WorkflowScheduleItem]:
        """Enable or disable a schedule."""
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT is_active FROM workflow_schedules WHERE id = ?", (schedule_id,))
            row = cur.fetchone()
            if not row:
                return None

            new_state = 1 if (is_active if is_active is not None else (row[0] == 0)) else 0
            conn.execute(
                "UPDATE workflow_schedules SET is_active = ?, updated_at = ? WHERE id = ?",
                (new_state, now_str, schedule_id),
            )
            conn.commit()

            cur.execute("SELECT * FROM workflow_schedules WHERE id = ?", (schedule_id,))
            return cls._row_to_item(cur.fetchone())
        finally:
            conn.close()

    @classmethod
    def delete_schedule(cls, schedule_id: str) -> bool:
        """Remove a schedule record."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM workflow_schedules WHERE id = ?", (schedule_id,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @classmethod
    def check_and_dispatch_due_schedules(cls) -> List[Dict[str, Any]]:
        """Identify due schedules, instantiate new workflows, and dispatch execution."""
        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()
        dispatched: List[Dict[str, Any]] = []

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT * FROM workflow_schedules
                WHERE is_active = 1 AND next_run_at <= ?
                ORDER BY next_run_at ASC
            """, (now_str,))
            due_rows = cur.fetchall()

            for r in due_rows:
                sch = cls._row_to_item(r)

                # Revalidate permissions before execution
                perm_ok = cls._check_schedule_permissions(conn, sch.required_permissions)
                if not perm_ok:
                    logger.warning(f"Schedule '{sch.title}' skipped: missing required system permission.")
                    continue

                # Instantiate new workflow plan
                wf = WorkflowPlannerService.create_and_plan_workflow(
                    goal=sch.goal,
                    title=f"[Scheduled] {sch.title}",
                    template_id=sch.template_id,
                )

                # Execute workflow
                executed_wf = AgentOrchestratorService.run_workflow(wf.id)

                # Advance next run time
                next_run_str = cls._compute_next_run(sch.schedule_type, now_dt)
                new_active = 1 if sch.schedule_type != ScheduleTypeEnum.ONCE else 0

                conn.execute("""
                    UPDATE workflow_schedules
                    SET workflow_id = ?, last_run_at = ?, next_run_at = ?, is_active = ?, updated_at = ?
                    WHERE id = ?
                """, (
                    wf.id,
                    now_str,
                    next_run_str,
                    new_active,
                    now_str,
                    sch.id,
                ))
                conn.commit()

                dispatched.append({
                    "schedule_id": sch.id,
                    "title": sch.title,
                    "workflow_id": wf.id,
                    "status": executed_wf.status.value,
                    "next_run_at": next_run_str,
                })

            return dispatched
        finally:
            conn.close()

    @classmethod
    def _compute_next_run(cls, sched_type: ScheduleTypeEnum, current_dt: datetime) -> str:
        if sched_type == ScheduleTypeEnum.DAILY:
            return (current_dt + timedelta(days=1)).isoformat()
        elif sched_type == ScheduleTypeEnum.WEEKLY:
            return (current_dt + timedelta(weeks=1)).isoformat()
        else:
            return (current_dt + timedelta(days=365)).isoformat()

    @classmethod
    def _check_schedule_permissions(cls, conn: Any, perms: List[str]) -> bool:
        if not perms:
            return True
        cur = conn.cursor()
        placeholders = ",".join(["?"] * len(perms))
        cur.execute(
            f"SELECT count(*) FROM system_permissions WHERE permission_key IN ({placeholders}) AND is_enabled = 1",
            perms,
        )
        return cur.fetchone()[0] == len(perms)

    @classmethod
    def _row_to_item(cls, row: Any) -> WorkflowScheduleItem:
        return WorkflowScheduleItem(
            id=row["id"],
            workflow_id=row["workflow_id"],
            title=row["title"],
            goal=row["goal"],
            template_id=row["template_id"],
            schedule_type=ScheduleTypeEnum(row["schedule_type"]),
            cron_expression=row["cron_expression"],
            next_run_at=row["next_run_at"],
            last_run_at=row["last_run_at"],
            is_active=bool(row["is_active"]),
            required_permissions=json.loads(row["required_permissions_json"]) if row["required_permissions_json"] else [],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
