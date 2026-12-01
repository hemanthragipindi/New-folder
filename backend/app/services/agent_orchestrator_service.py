"""Central Agent Orchestrator Service for HEVIKA Autonomous Workflows (Phase 7).

Coordinates goal ingestion, workflow state transitions, dependency-aware step execution,
human approval gating, idempotency verification, transient error recovery, and final reporting.
"""

from datetime import datetime, timezone
import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.workflow_engine import (
    ApprovalStatusEnum,
    RiskLevelEnum,
    StepStatusEnum,
    VerificationStatusEnum,
    WorkflowExecutionLogItem,
    WorkflowModel,
    WorkflowOverviewSummary,
    WorkflowStatusEnum,
    WorkflowStepModel,
    WorkflowTemplateItem,
)
from app.services.tool_registry_service import ToolExecutionError, ToolRegistryService
from app.services.workflow_approval_service import WorkflowApprovalService
from app.services.workflow_planner_service import WorkflowPlannerService
from app.services.workflow_verification_service import WorkflowVerificationService

logger = get_logger("hevika.services.agent_orchestrator")


class AgentOrchestratorService:
    """Master workflow orchestrator managing state, approvals, tool dispatch, and verification."""

    @classmethod
    def get_workflow(cls, workflow_id: str, owner_id: Optional[str] = None) -> Optional[WorkflowModel]:
        """Retrieve full workflow model including all steps with optional owner isolation."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            query = "SELECT * FROM workflows WHERE id = ?"
            params = [workflow_id]
            if owner_id:
                query += " AND owner_id = ?"
                params.append(owner_id)
            cur.execute(query, params)
            row = cur.fetchone()
            if not row:
                return None

            wf = cls._row_to_workflow(row)

            # Retrieve steps
            cur.execute(
                "SELECT * FROM workflow_steps WHERE workflow_id = ? ORDER BY step_number ASC",
                (workflow_id,),
            )
            step_rows = cur.fetchall()
            wf.plan = [cls._row_to_step(sr) for sr in step_rows]
            return wf
        finally:
            conn.close()

    @classmethod
    def list_workflows(
        cls, status: Optional[str] = None, owner_id: Optional[str] = None, limit: int = 50
    ) -> List[WorkflowModel]:
        """List workflows with optional status and owner filtering."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            query = "SELECT * FROM workflows"
            conditions = []
            params = []
            if status:
                conditions.append("status = ?")
                params.append(status)
            if owner_id:
                conditions.append("owner_id = ?")
                params.append(owner_id)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

            query += " ORDER BY updated_at DESC LIMIT ?"
            params.append(limit)

            cur.execute(query, params)
            rows = cur.fetchall()
            return [cls._row_to_workflow(r) for r in rows]
        finally:
            conn.close()

    @classmethod
    def run_workflow(cls, workflow_id: str, expected_owner_id: Optional[str] = None) -> WorkflowModel:
        """Run or resume a workflow, executing pending steps sequentially until complete or gated.
        
        Enforces:
        - Owner authorization validation
        - Concurrency collision protection (rejects concurrent run calls on active workflows)
        - Atomic approval consumption and replay defense
        - Dependency verification and execution idempotency
        """
        wf = cls.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")

        if expected_owner_id and wf.owner_id != expected_owner_id:
            raise ValueError(f"Security rejection: Workflow '{workflow_id}' belongs to owner '{wf.owner_id}', not '{expected_owner_id}'.")

        if wf.status in (WorkflowStatusEnum.COMPLETED, WorkflowStatusEnum.CANCELLED):
            return wf

        if wf.status == WorkflowStatusEnum.RUNNING:
            raise ValueError(f"Workflow '{workflow_id}' is already actively running. Concurrent execution prevented.")

        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE workflows
                SET status = 'Running', updated_at = ?
                WHERE id = ? AND status IN ('Created', 'Ready', 'Paused', 'Awaiting Approval')
            """, (now_str, workflow_id))
            conn.commit()
            if cur.rowcount == 0:
                cur.execute("SELECT status FROM workflows WHERE id = ?", (workflow_id,))
                st_row = cur.fetchone()
                if st_row and st_row[0] == WorkflowStatusEnum.RUNNING.value:
                    raise ValueError(f"Workflow '{workflow_id}' is already actively running. Concurrent execution prevented.")
        finally:
            conn.close()

        steps = wf.plan or []
        step_results_map: Dict[int, Dict[str, Any]] = {}

        # Pre-populate already completed steps
        for s in steps:
            if s.status == StepStatusEnum.COMPLETED and s.result:
                step_results_map[s.step_number] = s.result

        for step in steps:
            if step.status == StepStatusEnum.COMPLETED:
                continue

            if step.status == StepStatusEnum.CANCELLED:
                continue

            # Check dependencies
            if step.dependencies:
                dep_failed = any(
                    s.status in (StepStatusEnum.FAILED, StepStatusEnum.CANCELLED)
                    for s in steps if s.step_number in step.dependencies
                )
                if dep_failed:
                    cls._update_step_status(
                        step.id,
                        StepStatusEnum.CANCELLED,
                        error_msg="Cancelled due to failed prerequisite dependency.",
                    )
                    cls._update_workflow_status(
                        workflow_id,
                        WorkflowStatusEnum.FAILED,
                        error_msg=f"Step '{step.title}' failed: prerequisite dependency failed.",
                    )
                    return cls.get_workflow(workflow_id)

            # Check human approval requirement
            if step.is_sensitive:
                approval = cls._get_step_approval(workflow_id, step.id)
                if not approval or approval.status != ApprovalStatusEnum.APPROVED:
                    if approval and approval.status == ApprovalStatusEnum.CONSUMED:
                        cls._update_step_status(
                            step.id,
                            StepStatusEnum.FAILED,
                            error_msg="Security rejection: Approval token already consumed. Replay prevented.",
                        )
                        cls._update_workflow_status(
                            workflow_id,
                            WorkflowStatusEnum.FAILED,
                            error_msg="Security rejection: Attempted to replay consumed approval token.",
                        )
                        return cls.get_workflow(workflow_id)

                    if approval and approval.status == ApprovalStatusEnum.EXPIRED:
                        cls._update_step_status(
                            step.id,
                            StepStatusEnum.FAILED,
                            error_msg="Security rejection: Confirmation token expired.",
                        )
                        cls._update_workflow_status(
                            workflow_id,
                            WorkflowStatusEnum.FAILED,
                            error_msg="Security rejection: Approval confirmation token expired.",
                        )
                        return cls.get_workflow(workflow_id)

                    if approval and approval.status in (ApprovalStatusEnum.REJECTED, ApprovalStatusEnum.CANCELLED):
                        cls._update_step_status(
                            step.id,
                            StepStatusEnum.CANCELLED,
                            error_msg=f"Step cancelled: User {approval.status.value} the approval request.",
                        )
                        cls._update_workflow_status(
                            workflow_id,
                            WorkflowStatusEnum.CANCELLED,
                            error_msg=f"Workflow cancelled: Action approval was {approval.status.value}.",
                        )
                        return cls.get_workflow(workflow_id)

                    # Need approval: create approval request if none exists
                    if not approval:
                        approval = WorkflowApprovalService.create_approval_request(
                            workflow_id=workflow_id,
                            step_id=step.id,
                            action_type=step.tool_name,
                            action_summary=f"Requires user confirmation: {step.title}",
                            parameters=step.parameters,
                            risk_level=RiskLevelEnum.HIGH if "close" in step.tool_name else RiskLevelEnum.MEDIUM,
                            owner_id=wf.owner_id,
                        )

                    cls._update_step_status(step.id, StepStatusEnum.AWAITING_APPROVAL)
                    cls._update_workflow_status(workflow_id, WorkflowStatusEnum.AWAITING_APPROVAL)
                    logger.info(f"Workflow {workflow_id} paused at step {step.step_number} awaiting human approval.")
                    return cls.get_workflow(workflow_id)

                # Approval exists and is APPROVED -> Atomically verify and consume the token!
                ok, reason = WorkflowApprovalService.consume_approval_for_step(
                    workflow_id=workflow_id,
                    step_id=step.id,
                    token=approval.confirmation_token,
                    live_parameters=step.parameters,
                    expected_owner_id=wf.owner_id,
                )
                if not ok:
                    cls._update_step_status(
                        step.id,
                        StepStatusEnum.FAILED,
                        error_msg=reason,
                    )
                    cls._update_workflow_status(
                        workflow_id,
                        WorkflowStatusEnum.FAILED,
                        error_msg=f"Security violation on step {step.step_number}: {reason}",
                    )
                    return cls.get_workflow(workflow_id)

            # Check idempotency cache (do not repeat completed tools after restart)
            idempotency_key = f"{workflow_id}:{step.id}"
            cached_result = cls._get_cached_tool_result(idempotency_key)
            if cached_result:
                step_results_map[step.step_number] = cached_result
                cls._update_step_status(step.id, StepStatusEnum.COMPLETED, result=cached_result)
                continue

            # Execute the step with transient retry recovery
            cls._update_step_status(step.id, StepStatusEnum.RUNNING)
            exec_success, result_data, error_msg = cls._execute_step_with_recovery(
                workflow_id=workflow_id,
                step=step,
                context_results=step_results_map,
            )

            if not exec_success:
                cls._update_step_status(step.id, StepStatusEnum.FAILED, error_msg=error_msg)
                cls._update_workflow_status(
                    workflow_id,
                    WorkflowStatusEnum.FAILED,
                    error_msg=f"Step {step.step_number} ('{step.title}') failed: {error_msg}",
                )
                return cls.get_workflow(workflow_id)

            # Step succeeded: run verification
            verif_status, verif_details = WorkflowVerificationService.verify_step(
                tool_name=step.tool_name,
                parameters=step.parameters,
                result=result_data,
            )

            # Store result in idempotency cache
            cls._store_cached_tool_result(workflow_id, step.id, step.tool_name, idempotency_key, result_data)

            # Update step as completed
            cls._update_step_status(
                step_id=step.id,
                status=StepStatusEnum.COMPLETED,
                result=result_data,
                verif_status=verif_status,
                verif_details=verif_details,
            )
            step_results_map[step.step_number] = result_data

        # All steps completed successfully: finalize workflow
        final_report = cls._generate_completion_report(workflow_id, steps, step_results_map)
        cls._finalize_workflow(workflow_id, WorkflowStatusEnum.COMPLETED, final_report)
        return cls.get_workflow(workflow_id)

    @classmethod
    def pause_workflow(cls, workflow_id: str, reason: Optional[str] = None) -> Optional[WorkflowModel]:
        """Pause a running workflow."""
        wf = cls.get_workflow(workflow_id)
        if not wf or wf.status not in (WorkflowStatusEnum.RUNNING, WorkflowStatusEnum.READY):
            return wf
        cls._update_workflow_status(workflow_id, WorkflowStatusEnum.PAUSED)
        if reason:
            conn = get_connection()
            try:
                conn.execute("UPDATE workflows SET error_message = ? WHERE id = ?", (reason, workflow_id))
                conn.commit()
            finally:
                conn.close()
        return cls.get_workflow(workflow_id)

    @classmethod
    def resume_workflow(cls, workflow_id: str) -> WorkflowModel:
        """Resume a paused or awaiting approval workflow after decisions."""
        wf = cls.get_workflow(workflow_id)
        if not wf:
            raise ValueError(f"Workflow '{workflow_id}' not found.")
        return cls.run_workflow(workflow_id)

    @classmethod
    def cancel_workflow(cls, workflow_id: str, reason: str = "User cancelled") -> Optional[WorkflowModel]:
        """Cancel a workflow and all its pending steps/approvals."""
        wf = cls.get_workflow(workflow_id)
        if not wf or wf.status in (WorkflowStatusEnum.COMPLETED, WorkflowStatusEnum.CANCELLED):
            return wf

        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE workflows SET status = 'Cancelled', error_message = ?, completed_at = ?, updated_at = ? WHERE id = ?",
                (reason, now_str, now_str, workflow_id),
            )
            conn.execute(
                "UPDATE workflow_steps SET status = 'cancelled' WHERE workflow_id = ? AND status IN ('pending', 'ready', 'awaiting_approval', 'running')",
                (workflow_id,),
            )
            conn.execute(
                "UPDATE workflow_approvals SET status = 'cancelled' WHERE workflow_id = ? AND status = 'pending'",
                (workflow_id,),
            )
            conn.commit()
            return cls.get_workflow(workflow_id)
        finally:
            conn.close()

    @classmethod
    def get_overview(cls) -> WorkflowOverviewSummary:
        """Compile consolidated overview metrics for the Autonomous Workflow Dashboard."""
        conn = get_connection()
        try:
            cur = conn.cursor()

            # Active workflows
            cur.execute("SELECT count(*) FROM workflows WHERE status IN ('Running', 'Ready', 'Awaiting Approval', 'Planning')")
            active_count = cur.fetchone()[0]

            # Pending approvals
            cur.execute("SELECT count(*) FROM workflow_approvals WHERE status = 'pending'")
            approvals_count = cur.fetchone()[0]

            # Completed today
            today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            cur.execute(
                "SELECT count(*) FROM workflows WHERE status = 'Completed' AND completed_at LIKE ?",
                (f"{today_prefix}%",),
            )
            completed_today = cur.fetchone()[0]

            # Active schedules
            cur.execute("SELECT count(*) FROM workflow_schedules WHERE is_active = 1")
            scheduled_count = cur.fetchone()[0]

            # Recent workflows
            cur.execute("SELECT * FROM workflows ORDER BY updated_at DESC LIMIT 6")
            recent_rows = cur.fetchall()
            recent_wfs = [cls._row_to_workflow(r) for r in recent_rows]

            # Pending approval items
            pending_approvals = WorkflowApprovalService.list_pending_approvals()

            # Templates
            cur.execute("SELECT * FROM workflow_templates ORDER BY created_at ASC")
            tmpl_rows = cur.fetchall()
            templates = [
                WorkflowTemplateItem(
                    id=r["id"],
                    title=r["title"],
                    description=r["description"],
                    category=r["category"],
                    goal_template=r["goal_template"],
                    default_params=json.loads(r["default_params_json"]) if r["default_params_json"] else {},
                    is_builtin=bool(r["is_builtin"]),
                    created_at=r["created_at"],
                )
                for r in tmpl_rows
            ]

            tools_count = len(ToolRegistryService.list_tools())

            return WorkflowOverviewSummary(
                active_workflows_count=active_count,
                pending_approvals_count=approvals_count,
                completed_today_count=completed_today,
                scheduled_workflows_count=scheduled_count,
                recent_workflows=recent_wfs,
                pending_approvals=pending_approvals,
                templates=templates,
                available_tools_count=tools_count,
            )
        finally:
            conn.close()

    # ------------------------------------------------------------------
    # Internal Step Execution & Recovery Helpers
    # ------------------------------------------------------------------

    @classmethod
    def _execute_step_with_recovery(
        cls,
        workflow_id: str,
        step: WorkflowStepModel,
        context_results: Dict[int, Dict[str, Any]],
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """Execute a step, injecting context from dependencies and recovering from transient faults."""
        params = dict(step.parameters)

        # Context interpolation from dependencies if specified
        for dep_num in step.dependencies:
            if dep_num in context_results:
                dep_res = context_results[dep_num]
                # If dependency was a file search and this step needs relative path
                if "files" in dep_res and "relative_path" in step.parameters and step.parameters["relative_path"] == "$first_file":
                    files_list = dep_res["files"]
                    if files_list:
                        params["relative_path"] = files_list[0].get("relative_path", "")

        attempts = 0
        max_attempts = step.max_retries + 1
        last_error = None

        while attempts < max_attempts:
            attempts += 1
            t0 = time.time()
            try:
                # Log execution start
                cls._log_execution(
                    workflow_id=workflow_id,
                    step_id=step.id,
                    exec_type="retry" if attempts > 1 else "step",
                    status="running",
                    input_data=params,
                )

                tool_res = ToolRegistryService.execute_tool(step.tool_name, params)
                elapsed_ms = int((time.time() - t0) * 1000)

                # Log execution success
                cls._log_execution(
                    workflow_id=workflow_id,
                    step_id=step.id,
                    exec_type="step",
                    status="success",
                    output_data=tool_res,
                    elapsed_ms=elapsed_ms,
                )
                return True, tool_res.get("result", {}), None
            except ToolExecutionError as e:
                last_error = str(e)
                elapsed_ms = int((time.time() - t0) * 1000)
                cls._log_execution(
                    workflow_id=workflow_id,
                    step_id=step.id,
                    exec_type="step",
                    status="failed",
                    error_msg=last_error,
                    elapsed_ms=elapsed_ms,
                )

                # Never retry destructive operations (e.g. close_app, folder creation)
                if step.is_sensitive:
                    logger.warning(f"Sensitive step {step.step_number} failed. Disallowing automatic retry.")
                    break

                if attempts < max_attempts:
                    logger.info(f"Transient error on step {step.step_number}: {e}. Retrying ({attempts}/{step.max_retries})...")
                    time.sleep(0.5)

        return False, {}, last_error

    @classmethod
    def _get_step_approval(cls, workflow_id: str, step_id: str) -> Optional[Any]:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT * FROM workflow_approvals
                WHERE workflow_id = ? AND step_id = ?
                ORDER BY created_at DESC LIMIT 1
            """, (workflow_id, step_id))
            row = cur.fetchone()
            return WorkflowApprovalService._row_to_item(row) if row else None
        finally:
            conn.close()

    @classmethod
    def _get_cached_tool_result(cls, idempotency_key: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT output_json FROM workflow_tool_results WHERE idempotency_key = ?", (idempotency_key,))
            row = cur.fetchone()
            return json.loads(row[0]) if row and row[0] else None
        finally:
            conn.close()

    @classmethod
    def _store_cached_tool_result(
        cls, workflow_id: str, step_id: str, tool_name: str, idempotency_key: str, result: Dict[str, Any]
    ) -> None:
        conn = get_connection()
        try:
            now_str = datetime.now(timezone.utc).isoformat()
            res_id = f"res_{uuid.uuid4().hex[:12]}"
            conn.execute("""
                INSERT INTO workflow_tool_results (
                    id, workflow_id, step_id, tool_name, idempotency_key, output_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    output_json = excluded.output_json,
                    created_at = excluded.created_at
            """, (res_id, workflow_id, step_id, tool_name, idempotency_key, json.dumps(result), now_str))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def _update_workflow_status(
        cls, workflow_id: str, status: WorkflowStatusEnum, error_msg: Optional[str] = None
    ) -> None:
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE workflows
                SET status = ?, error_message = ?, updated_at = ?
                WHERE id = ?
            """, (status.value, error_msg, now_str, workflow_id))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def _update_step_status(
        cls,
        step_id: str,
        status: StepStatusEnum,
        result: Optional[Dict[str, Any]] = None,
        verif_status: Optional[VerificationStatusEnum] = None,
        verif_details: Optional[str] = None,
        error_msg: Optional[str] = None,
    ) -> None:
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE workflow_steps
                SET status = ?, result_json = ?, verification_status = ?,
                    verification_details = ?, error_message = ?,
                    completed_at = CASE WHEN ? = 'completed' THEN ? ELSE completed_at END
                WHERE id = ?
            """, (
                status.value,
                json.dumps(result) if result else None,
                verif_status.value if verif_status else "unverified",
                verif_details,
                error_msg,
                status.value,
                now_str,
                step_id,
            ))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def _finalize_workflow(cls, workflow_id: str, status: WorkflowStatusEnum, report: str) -> None:
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM workflow_steps WHERE workflow_id = ? AND status = 'completed'", (workflow_id,))
            completed_count = cur.fetchone()[0]

            conn.execute("""
                UPDATE workflows
                SET status = ?, completed_steps = ?, completed_at = ?, final_report = ?, updated_at = ?
                WHERE id = ?
            """, (status.value, completed_count, now_str, report, now_str, workflow_id))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def _log_execution(
        cls,
        workflow_id: str,
        step_id: str,
        exec_type: str,
        status: str,
        input_data: Optional[Dict[str, Any]] = None,
        output_data: Optional[Dict[str, Any]] = None,
        error_msg: Optional[str] = None,
        elapsed_ms: Optional[int] = None,
    ) -> None:
        conn = get_connection()
        try:
            exec_id = f"exec_{uuid.uuid4().hex[:12]}"
            now_str = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                INSERT INTO workflow_executions (
                    id, workflow_id, step_id, execution_type, status,
                    input_json, output_json, error_message, execution_time_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                exec_id,
                workflow_id,
                step_id,
                exec_type,
                status,
                json.dumps(input_data) if input_data else None,
                json.dumps(output_data) if output_data else None,
                error_msg,
                elapsed_ms,
                now_str,
            ))
            conn.commit()
        finally:
            conn.close()

    @classmethod
    def _generate_completion_report(
        cls, workflow_id: str, steps: List[WorkflowStepModel], results: Dict[int, Dict[str, Any]]
    ) -> str:
        lines = [
            f"# HEVIKA Workflow Execution Report",
            f"**Workflow ID**: `{workflow_id}`",
            f"**Execution Timestamp**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"**Total Steps Completed**: {len(steps)}/{len(steps)}",
            "",
            "## Executed Steps & Verifications",
        ]

        for s in steps:
            status_symbol = "✓" if s.status == StepStatusEnum.COMPLETED else "✗"
            verif_note = f" (Verification: {s.verification_status.value})" if s.verification_status else ""
            lines.append(f"{s.step_number}. **{s.title}** [{status_symbol}]{verif_note}")
            lines.append(f"   - Tool: `{s.tool_name}`")
            if s.verification_details:
                lines.append(f"   - Outcome: {s.verification_details}")

        lines.append("")
        lines.append("All requested workflow steps completed under user-governed security policies.")
        return "\n".join(lines)

    @classmethod
    def _row_to_workflow(cls, row: Any) -> WorkflowModel:
        plan_list = None
        if row["plan_json"]:
            try:
                raw_plan = json.loads(row["plan_json"])
                plan_list = [WorkflowStepModel(**p) for p in raw_plan]
            except Exception:
                pass

        row_keys = row.keys() if hasattr(row, "keys") else []
        return WorkflowModel(
            id=row["id"],
            owner_id=row["owner_id"] if "owner_id" in row_keys else "primary_user",
            title=row["title"],
            goal=row["goal"],
            status=WorkflowStatusEnum(row["status"]),
            plan=plan_list,
            context=json.loads(row["context_json"]) if row["context_json"] else {},
            total_steps=row["total_steps"],
            completed_steps=row["completed_steps"],
            failed_steps=row["failed_steps"],
            requires_approval=bool(row["requires_approval"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            completed_at=row["completed_at"],
            error_message=row["error_message"],
            final_report=row["final_report"],
        )

    @classmethod
    def _row_to_step(cls, row: Any) -> WorkflowStepModel:
        return WorkflowStepModel(
            id=row["id"],
            workflow_id=row["workflow_id"],
            step_number=row["step_number"],
            title=row["title"],
            description=row["description"],
            tool_name=row["tool_name"],
            parameters=json.loads(row["parameters_json"]) if row["parameters_json"] else {},
            dependencies=json.loads(row["dependencies_json"]) if row["dependencies_json"] else [],
            is_sensitive=bool(row["is_sensitive"]),
            status=StepStatusEnum(row["status"]),
            retry_count=row["retry_count"],
            max_retries=row["max_retries"],
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            verification_status=VerificationStatusEnum(row["verification_status"]),
            verification_details=row["verification_details"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            error_message=row["error_message"],
        )
