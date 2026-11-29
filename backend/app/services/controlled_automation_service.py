"""Controlled Desktop Automation Service.

Provides a structured action execution engine, strict parameter validation,
permission enforcement, confirmation-gated execution, SQLite audit logging,
and multi-step workflow orchestration with fail-fast guarantees.
"""

import datetime
import json
import secrets
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.system_intelligence import (
    ActionAuditItem,
    ActionExecutionResult,
    ActionStatusEnum,
    ExecuteActionRequest,
    NotificationTypeEnum,
    WorkflowExecuteRequest,
    WorkflowExecutionResult,
    WorkflowStepRequest,
    WorkflowStepResult,
)
from app.services.windows_app_service import WindowsAppService
from app.services.windows_file_service import WindowsFileService
from app.services.windows_notification_service import WindowsNotificationService
from app.services.windows_system_service import WindowsSystemService

logger = get_logger("hevika.services.controlled_automation")

# Explicit Allowlist of permissible actions and their associated permission requirements
ALLOWLISTED_ACTIONS: Set[str] = {
    "open_app",
    "close_app",
    "force_close_app",
    "search_files",
    "open_file",
    "create_folder",
    "read_document",
    "get_telemetry",
    "get_hardware_info",
    "send_notification",
}

ACTION_PERMISSION_MAP: Dict[str, str] = {
    "open_app": "app_control",
    "close_app": "app_control",
    "force_close_app": "app_control",
    "search_files": "file_search",
    "open_file": "file_search",
    "read_document": "file_search",
    "create_folder": "file_create",
    "get_telemetry": "system_telemetry",
    "get_hardware_info": "system_telemetry",
    "send_notification": "notifications_send",
}


class ControlledAutomationService:
    """Orchestrates structured desktop actions with strict security gates."""

    _pending_action_tokens: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def get_permission_status(cls, permission_key: str) -> bool:
        """Verify whether an action's governing permission is enabled."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            row = cursor.execute(
                "SELECT is_enabled FROM system_permissions WHERE permission_key = ?",
                (permission_key,),
            ).fetchone()
            if row:
                return bool(row["is_enabled"])
            return True
        finally:
            conn.close()

    @classmethod
    def execute_action(cls, req: ExecuteActionRequest) -> ActionExecutionResult:
        """Execute a single allowlisted action with parameter validation and audit logging."""
        action_id = f"act_{uuid.uuid4().hex[:12]}"
        action_type = req.action_type.strip().lower()

        # 1. Allowlist Verification
        if action_type not in ALLOWLISTED_ACTIONS:
            msg = f"Security violation: Action '{action_type}' is not in the HEVIKA authorized allowlist."
            logger.warning(msg)
            cls._record_audit_log(action_id, action_type, req.parameters, ActionStatusEnum.REJECTED, error=msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.REJECTED,
                success=False,
                summary=msg,
                error=msg,
            )

        # 2. Permission Verification
        required_perm = ACTION_PERMISSION_MAP.get(action_type)
        if required_perm and not cls.get_permission_status(required_perm):
            msg = f"Action rejected: Required permission '{required_perm}' is currently disabled in system settings."
            logger.warning(msg)
            cls._record_audit_log(action_id, action_type, req.parameters, ActionStatusEnum.REJECTED, error=msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.REJECTED,
                success=False,
                summary=msg,
                error=msg,
            )

        # 3. Dispatch to Specific Handler
        try:
            return cls._dispatch_action(action_id, action_type, req.parameters, req.confirmation_token)
        except Exception as e:
            err_msg = f"Execution error during action '{action_type}': {e}"
            logger.error(err_msg)
            cls._record_audit_log(action_id, action_type, req.parameters, ActionStatusEnum.FAILED, error=err_msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.FAILED,
                success=False,
                summary=err_msg,
                error=err_msg,
            )

    @classmethod
    def _dispatch_action(
        cls,
        action_id: str,
        action_type: str,
        params: Dict[str, Any],
        confirmation_token: Optional[str] = None,
    ) -> ActionExecutionResult:
        """Routes action to appropriate validated implementation."""
        start_time = time.time()

        # ----------------------------------------------------
        # 1. open_app
        # ----------------------------------------------------
        if action_type == "open_app":
            app_name = params.get("app_name")
            if not app_name or not isinstance(app_name, str):
                return cls._fail(action_id, action_type, params, "Missing or invalid 'app_name' parameter.")
            exe_path = params.get("executable_path")
            success, msg = WindowsAppService.launch_application(app_name, exe_path)
            status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
            cls._record_audit_log(action_id, action_type, params, status, result={"message": msg}, error=None if success else msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=status,
                success=success,
                summary=msg,
                data={"launched": success, "app_name": app_name},
                error=None if success else msg,
            )

        # ----------------------------------------------------
        # 2. close_app (Confirmation-gated)
        # ----------------------------------------------------
        elif action_type == "close_app":
            pid = params.get("pid")
            process_name = params.get("process_name")
            if not isinstance(pid, int) or not process_name:
                return cls._fail(action_id, action_type, params, "Missing or invalid 'pid' (int) or 'process_name' (str).")

            # Check if confirmation token provided
            if not confirmation_token:
                # Generate confirmation token
                conf = WindowsAppService.request_close_confirmation(pid, process_name)
                if conf.status == "PENDING_CONFIRMATION":
                    cls._record_audit_log(
                        action_id,
                        action_type,
                        params,
                        ActionStatusEnum.PENDING_CONFIRMATION,
                        requires_confirmation=True,
                    )
                    return ActionExecutionResult(
                        action_id=action_id,
                        action_type=action_type,
                        status=ActionStatusEnum.PENDING_CONFIRMATION,
                        success=False,
                        summary=conf.message,
                        requires_confirmation=True,
                        confirmation_token=conf.confirmation_token,
                        data={"pid": pid, "process_name": process_name, "status": conf.status},
                    )
                else:
                    status = ActionStatusEnum.REJECTED if conf.status == "REJECTED" else ActionStatusEnum.FAILED
                    cls._record_audit_log(action_id, action_type, params, status, error=conf.message)
                    return ActionExecutionResult(
                        action_id=action_id,
                        action_type=action_type,
                        status=status,
                        success=False,
                        summary=conf.message,
                        requires_confirmation=False,
                        data={"pid": pid, "process_name": process_name, "status": conf.status},
                        error=conf.message,
                    )
            else:
                # Execute confirmed graceful close
                res = WindowsAppService.confirm_and_close_application(pid, process_name, confirmation_token)
                success = res.status == "EXECUTED"
                status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
                cls._record_audit_log(
                    action_id,
                    action_type,
                    params,
                    status,
                    result={"message": res.message, "status": res.status},
                    error=None if success else res.message,
                    is_confirmed=True,
                )
                return ActionExecutionResult(
                    action_id=action_id,
                    action_type=action_type,
                    status=status,
                    success=success,
                    summary=res.message,
                    requires_confirmation=res.requires_force_confirmation,
                    confirmation_token=res.force_confirmation_token,
                    data={"status": res.status},
                    error=None if success else res.message,
                )

        # ----------------------------------------------------
        # 3. force_close_app (Requires force confirmation token)
        # ----------------------------------------------------
        elif action_type == "force_close_app":
            pid = params.get("pid")
            process_name = params.get("process_name")
            force_token = params.get("force_confirmation_token") or confirmation_token
            if not isinstance(pid, int) or not process_name or not force_token:
                return cls._fail(action_id, action_type, params, "force_close_app requires 'pid', 'process_name', and 'force_confirmation_token'.")

            success, msg = WindowsAppService.confirm_force_terminate_application(pid, process_name, force_token)
            status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
            cls._record_audit_log(
                action_id,
                action_type,
                params,
                status,
                result={"message": msg},
                error=None if success else msg,
                is_confirmed=True,
            )
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=status,
                success=success,
                summary=msg,
                error=None if success else msg,
            )

        # ----------------------------------------------------
        # 4. search_files
        # ----------------------------------------------------
        elif action_type == "search_files":
            query = str(params.get("query", ""))
            extension = params.get("extension")
            dir_id = params.get("directory_id")
            max_results = min(int(params.get("max_results", 20)), 100)

            files = WindowsFileService.search_files(
                query=query,
                extension=extension,
                directory_id=dir_id,
                max_results=max_results,
            )
            summary = f"Found {len(files)} matching file(s)."
            cls._record_audit_log(action_id, action_type, params, ActionStatusEnum.EXECUTED, result={"count": len(files)})
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.EXECUTED,
                success=True,
                summary=summary,
                data={"files": [f.model_dump() for f in files], "count": len(files)},
            )

        # ----------------------------------------------------
        # 5. open_file
        # ----------------------------------------------------
        elif action_type == "open_file":
            file_path = params.get("file_path")
            if not file_path:
                return cls._fail(action_id, action_type, params, "Missing 'file_path' parameter.")
            success, msg = WindowsFileService.open_file_in_default_app(str(file_path))
            status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
            cls._record_audit_log(action_id, action_type, params, status, result={"message": msg}, error=None if success else msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=status,
                success=success,
                summary=msg,
                error=None if success else msg,
            )

        # ----------------------------------------------------
        # 6. create_folder
        # ----------------------------------------------------
        elif action_type == "create_folder":
            folder_name = params.get("folder_name")
            parent_id = params.get("parent_directory_id")
            if not folder_name:
                return cls._fail(action_id, action_type, params, "Missing 'folder_name' parameter.")
            success, msg = WindowsFileService.create_folder(str(folder_name), parent_id)
            status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
            cls._record_audit_log(action_id, action_type, params, status, result={"message": msg}, error=None if success else msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=status,
                success=success,
                summary=msg,
                data={"folder_name": folder_name},
                error=None if success else msg,
            )

        # ----------------------------------------------------
        # 7. read_document
        # ----------------------------------------------------
        elif action_type == "read_document":
            file_path = params.get("file_path")
            if not file_path:
                return cls._fail(action_id, action_type, params, "Missing 'file_path' parameter.")
            max_len = int(params.get("max_length", 20000))
            try:
                doc = WindowsFileService.read_document_preview(str(file_path), max_len)
                cls._record_audit_log(action_id, action_type, params, ActionStatusEnum.EXECUTED, result={"chars": doc.total_characters})
                return ActionExecutionResult(
                    action_id=action_id,
                    action_type=action_type,
                    status=ActionStatusEnum.EXECUTED,
                    success=True,
                    summary=f"Read preview of '{doc.file_name}' ({doc.total_characters} characters).",
                    data=doc.model_dump(),
                )
            except Exception as e:
                return cls._fail(action_id, action_type, params, str(e))

        # ----------------------------------------------------
        # 8. get_telemetry
        # ----------------------------------------------------
        elif action_type == "get_telemetry":
            refresh = bool(params.get("refresh", False))
            telemetry = WindowsSystemService.get_system_telemetry(force_refresh=refresh)
            summary = f"CPU: {telemetry.cpu_percent}%, RAM: {telemetry.ram_used_gb}/{telemetry.ram_total_gb} GB ({telemetry.ram_percent}%)"
            cls._record_audit_log(action_id, action_type, params, ActionStatusEnum.EXECUTED, result={"cpu": telemetry.cpu_percent, "ram_percent": telemetry.ram_percent})
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.EXECUTED,
                success=True,
                summary=summary,
                data=telemetry.model_dump(),
            )

        # ----------------------------------------------------
        # 9. get_hardware_info
        # ----------------------------------------------------
        elif action_type == "get_hardware_info":
            hw = WindowsSystemService.get_detailed_hardware_metrics()
            summary = f"Processor: {hw['cpu_model']} ({hw['logical_processors']} cores), {len(hw['drives'])} disk partition(s)"
            cls._record_audit_log(action_id, action_type, params, ActionStatusEnum.EXECUTED, result={"drives_count": len(hw['drives'])})
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=ActionStatusEnum.EXECUTED,
                success=True,
                summary=summary,
                data=hw,
            )

        # ----------------------------------------------------
        # 10. send_notification
        # ----------------------------------------------------
        elif action_type == "send_notification":
            title = str(params.get("title", "HEVIKA Alert"))
            msg = str(params.get("message", ""))
            ntype_raw = params.get("type", "info")
            ntype = NotificationTypeEnum(ntype_raw) if ntype_raw in NotificationTypeEnum._value2member_map_ else NotificationTypeEnum.INFO
            success, result_msg, notif_item = WindowsNotificationService.send_notification(
                title=title,
                message=msg,
                notification_type=ntype,
                source="ControlledAutomation",
            )
            status = ActionStatusEnum.EXECUTED if success else ActionStatusEnum.FAILED
            cls._record_audit_log(action_id, action_type, params, status, result={"notification_id": notif_item.id}, error=None if success else result_msg)
            return ActionExecutionResult(
                action_id=action_id,
                action_type=action_type,
                status=status,
                success=success,
                summary=result_msg,
                data=notif_item.model_dump(),
                error=None if success else result_msg,
            )

        return cls._fail(action_id, action_type, params, f"Unhandled action type '{action_type}'.")

    @classmethod
    def _fail(cls, action_id: str, action_type: str, params: Dict[str, Any], error_msg: str) -> ActionExecutionResult:
        """Helper to record failure and build failure result."""
        cls._record_audit_log(action_id, action_type, params, ActionStatusEnum.FAILED, error=error_msg)
        return ActionExecutionResult(
            action_id=action_id,
            action_type=action_type,
            status=ActionStatusEnum.FAILED,
            success=False,
            summary=error_msg,
            error=error_msg,
        )

    @classmethod
    def _record_audit_log(
        cls,
        action_id: str,
        action_type: str,
        params: Dict[str, Any],
        status: ActionStatusEnum,
        result: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None,
        requires_confirmation: bool = False,
        is_confirmed: bool = False,
    ) -> None:
        """Record action entry into SQLite action_audit_log."""
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        conn = get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO action_audit_log (
                    id, action_type, parameters_json, status, result_json,
                    error_details, requires_confirmation, is_confirmed, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action_id,
                    action_type,
                    json.dumps(params),
                    status.value,
                    json.dumps(result) if result else None,
                    error,
                    1 if requires_confirmation else 0,
                    1 if is_confirmed else 0,
                    now_iso,
                ),
            )
            conn.commit()
        except Exception as e:
            logger.error(f"Failed to record action audit log: {e}")
        finally:
            conn.close()

    @classmethod
    def get_audit_history(
        cls, limit: int = 50, status_filter: Optional[str] = None
    ) -> List[ActionAuditItem]:
        """Fetch past executed actions from audit log table."""
        conn = get_connection()
        try:
            cursor = conn.cursor()
            query = """
                SELECT id, action_type, parameters_json, status, result_json, error_details,
                       requires_confirmation, is_confirmed, created_at
                FROM action_audit_log
            """
            params = []
            if status_filter and isinstance(status_filter, str):
                query += " WHERE status = ?"
                params.append(status_filter.strip().upper())
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(min(max(1, limit), 200))

            rows = cursor.execute(query, params).fetchall()
            return [
                ActionAuditItem(
                    id=r["id"],
                    action_type=r["action_type"],
                    parameters_json=r["parameters_json"],
                    status=ActionStatusEnum(r["status"]) if r["status"] in ActionStatusEnum._value2member_map_ else ActionStatusEnum.PENDING,
                    result_json=r["result_json"],
                    error_details=r["error_details"],
                    requires_confirmation=bool(r["requires_confirmation"]),
                    is_confirmed=bool(r["is_confirmed"]),
                    created_at=r["created_at"],
                )
                for r in rows
            ]
        finally:
            conn.close()

    # ====================================================
    # Multi-Step Workflow Execution Engine
    # ====================================================
    @classmethod
    def execute_workflow(cls, req: WorkflowExecuteRequest) -> WorkflowExecutionResult:
        """Executes a multi-step sequence with independent step validation and fail-fast semantics.
        
        If any step fails, execution halts immediately and subsequent steps are skipped.
        If a step requires confirmation, the workflow halts in PENDING_CONFIRMATION state.
        """
        step_results: List[WorkflowStepResult] = []
        total_steps = len(req.steps)
        completed_steps = 0

        logger.info(f"Initiating workflow '{req.workflow_name}' with {total_steps} step(s).")

        for idx, step in enumerate(req.steps):
            # Execute step
            action_req = ExecuteActionRequest(
                action_type=step.action_type,
                parameters=step.parameters,
            )
            result = cls.execute_action(action_req)

            step_res = WorkflowStepResult(
                step_id=step.step_id,
                name=step.name,
                action_type=step.action_type,
                status=result.status,
                success=result.success,
                summary=result.summary,
                data=result.data,
                error=result.error,
            )
            step_results.append(step_res)

            # Check if step requires confirmation
            if result.requires_confirmation:
                logger.warning(f"Workflow '{req.workflow_name}' halted at step {idx + 1} ({step.name}): Confirmation required.")
                return WorkflowExecutionResult(
                    workflow_name=req.workflow_name,
                    status="PENDING_CONFIRMATION",
                    success=False,
                    total_steps=total_steps,
                    completed_steps=completed_steps,
                    failed_step_index=idx,
                    step_results=step_results,
                    summary=f"Workflow paused at step '{step.name}': Explicit user confirmation is required.",
                )

            # Check if step failed
            if not result.success:
                logger.warning(f"Workflow '{req.workflow_name}' failed at step {idx + 1} ({step.name}): {result.error}")
                return WorkflowExecutionResult(
                    workflow_name=req.workflow_name,
                    status="FAILED",
                    success=False,
                    total_steps=total_steps,
                    completed_steps=completed_steps,
                    failed_step_index=idx,
                    step_results=step_results,
                    summary=f"Workflow failed at step {idx + 1} ('{step.name}'): {result.error}. Subsequent steps halted.",
                )

            completed_steps += 1

        summary = f"Successfully completed all {completed_steps} step(s) of workflow '{req.workflow_name}'."
        logger.info(summary)
        return WorkflowExecutionResult(
            workflow_name=req.workflow_name,
            status="COMPLETED",
            success=True,
            total_steps=total_steps,
            completed_steps=completed_steps,
            failed_step_index=None,
            step_results=step_results,
            summary=summary,
        )
