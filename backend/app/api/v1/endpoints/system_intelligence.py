"""System Intelligence API endpoints for application discovery, process tracking, and safe operations."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.core.logging import get_logger
from app.core.security import enforce_loopback_only
from app.db.database import get_connection
from app.models.system_intelligence import (
    ActionAuditItem,
    ActionExecutionResult,
    AppCloseConfirmResponse,
    AppCloseRequest,
    AppForceCloseRequest,
    AppItem,
    AppLaunchRequest,
    ApprovedDirectoryItem,
    CreateFolderRequest,
    CreateNotificationRequest,
    ExecuteActionRequest,
    FileItem,
    FileOpenRequest,
    NotificationItem,
    PermissionItem,
    ProcessItem,
    ReadDocumentRequest,
    ReadDocumentResponse,
    SystemNotificationListenerStatus,
    SystemTelemetryResponse,
    UpdatePermissionRequest,
    WorkflowExecuteRequest,
    WorkflowExecutionResult,
)
from app.services.controlled_automation_service import ControlledAutomationService
from app.services.windows_app_service import WindowsAppService
from app.services.windows_file_service import WindowsFileService
from app.services.windows_notification_service import WindowsNotificationService
from app.services.windows_system_service import WindowsSystemService

logger = get_logger("hevika.api.system_intelligence")
router = APIRouter(dependencies=[Depends(enforce_loopback_only)])


@router.get(
    "/system/apps",
    response_model=List[AppItem],
    summary="List Discovered Windows Applications",
)
async def list_installed_apps(
    query: Optional[str] = Query(None, description="Optional search term to filter applications"),
    refresh: bool = Query(False, description="Force fresh registry and start menu re-scan"),
) -> List[AppItem]:
    """Retrieve installed applications discovered from the Windows Registry, Start Menu, and built-in tools."""
    apps = WindowsAppService.discover_installed_applications(force_refresh=refresh)
    if query:
        q = query.lower().strip()
        apps = [a for a in apps if q in a.display_name.lower() or q in a.name.lower()]
    return apps


@router.post(
    "/system/apps/launch",
    summary="Safely Launch an Application",
)
async def launch_app(req: AppLaunchRequest) -> dict:
    """Launch a recognized application safely without arbitrary shell commands."""
    outcome = WindowsAppService.launch_application_detailed(
        app_name_or_query=req.app_name,
        executable_path=req.executable_path,
    )
    if not outcome.success:
        raise HTTPException(status_code=outcome.status_code, detail=outcome.message)
    return {
        "success": True,
        "message": outcome.message,
        "requires_elevation": outcome.requires_elevation,
    }


@router.get(
    "/system/processes",
    response_model=List[ProcessItem],
    summary="Enumerate Running Processes",
)
async def list_processes(
    exclude_protected: bool = Query(False, description="Filter out protected Windows core components"),
) -> List[ProcessItem]:
    """List actively running processes with PID, image name, and memory footprint."""
    processes = WindowsAppService.list_running_processes()
    if exclude_protected:
        processes = [p for p in processes if not p.is_protected]
    return processes


@router.post(
    "/system/apps/close/request",
    response_model=AppCloseConfirmResponse,
    summary="Request Application Close (Generates Confirmation Token)",
)
async def request_app_close(req: AppCloseRequest) -> AppCloseConfirmResponse:
    """Validate process close request and generate a single-use confirmation token."""
    response = WindowsAppService.request_close_confirmation(
        pid=req.pid,
        process_name=req.process_name,
    )
    return response


@router.post(
    "/system/apps/close/confirm",
    response_model=AppCloseConfirmResponse,
    summary="Confirm Graceful Application Closure",
)
async def confirm_app_close(req: AppCloseRequest) -> AppCloseConfirmResponse:
    """Authorize and execute graceful application closure via WM_CLOSE with a confirmation token.
    
    If the application ignores or blocks graceful close, returns GRACEFUL_CLOSE_FAILED
    with a separate force-termination token.
    """
    if not req.confirmation_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing confirmation_token. You must request confirmation before closing an application.",
        )

    res = WindowsAppService.confirm_and_close_application(
        pid=req.pid,
        process_name=req.process_name,
        confirmation_token=req.confirmation_token,
    )
    return res


@router.post(
    "/system/apps/close/force",
    summary="Authorize and Force Terminate Application Process",
)
async def force_terminate_app(req: AppForceCloseRequest) -> dict:
    """Execute force termination of a process handle ONLY after secondary explicit user authorization."""
    success, message = WindowsAppService.confirm_force_terminate_application(
        pid=req.pid,
        process_name=req.process_name,
        force_confirmation_token=req.force_confirmation_token,
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return {"success": True, "message": message}


@router.get(
    "/system/permissions",
    response_model=List[PermissionItem],
    summary="List Security & Privacy Permissions",
)
async def list_permissions() -> List[PermissionItem]:
    """Retrieve all configurable HEVIKA system permissions."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        rows = cursor.execute(
            "SELECT permission_key, display_name, description, is_enabled, updated_at FROM system_permissions ORDER BY permission_key"
        ).fetchall()
        return [
            PermissionItem(
                permission_key=r["permission_key"],
                display_name=r["display_name"],
                description=r["description"],
                is_enabled=bool(r["is_enabled"]),
                updated_at=r["updated_at"],
            )
            for r in rows
        ]
    finally:
        conn.close()


@router.put(
    "/system/permissions/{key}",
    response_model=PermissionItem,
    summary="Update a Security Permission State",
)
async def update_permission(key: str, req: UpdatePermissionRequest) -> PermissionItem:
    """Enable or disable a specific system permission."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat()
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE system_permissions 
            SET is_enabled = ?, updated_at = ?
            WHERE permission_key = ?
        """,
            (1 if req.is_enabled else 0, now, key),
        )
        conn.commit()

        row = cursor.execute(
            "SELECT permission_key, display_name, description, is_enabled, updated_at FROM system_permissions WHERE permission_key = ?",
            (key,),
        ).fetchone()

        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Permission '{key}' not found.")

        return PermissionItem(
            permission_key=row["permission_key"],
            display_name=row["display_name"],
            description=row["description"],
            is_enabled=bool(row["is_enabled"]),
            updated_at=row["updated_at"],
        )
    finally:
        conn.close()


# ==========================================
# Module 3: File Intelligence Endpoints
# ==========================================

@router.get(
    "/system/files/directories",
    response_model=List[ApprovedDirectoryItem],
    summary="List Approved User Directories",
)
async def list_approved_directories() -> List[ApprovedDirectoryItem]:
    """Retrieve all user-approved directories for file intelligence operations."""
    return WindowsFileService.list_approved_directories()


@router.get(
    "/system/files/search",
    response_model=List[FileItem],
    summary="Search Files in Approved Directories",
)
async def search_files(
    query: str = Query("", description="Search term in file names"),
    extension: Optional[str] = Query(None, description="Optional extension filter (e.g. .pdf or pdf)"),
    directory_id: Optional[str] = Query(None, description="Filter by approved directory ID"),
    max_results: int = Query(50, ge=1, le=100, description="Max results (bounded to 100)"),
) -> List[FileItem]:
    """Search files inside approved user directories with extension filtering and bounded recursion."""
    if not WindowsFileService.get_permission_status("file_search"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="File search permission ('file_search') is currently disabled in system settings.",
        )
    return WindowsFileService.search_files(
        query=query,
        extension=extension,
        directory_id=directory_id,
        max_results=max_results,
    )


@router.post(
    "/system/files/open",
    summary="Safely Open File in Default Windows Application",
)
async def open_file(req: FileOpenRequest) -> dict:
    """Launch a user document in its default Windows viewer/editor with path and extension validation."""
    success, message = WindowsFileService.open_file_in_default_app(file_path=req.file_path)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return {"success": True, "message": message}


@router.post(
    "/system/files/create_folder",
    summary="Create Folder in Approved Directory",
)
async def create_folder(req: CreateFolderRequest) -> dict:
    """Create a new folder inside an approved directory with safety checks."""
    if not WindowsFileService.get_permission_status("file_create"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Folder creation permission ('file_create') is currently disabled in system settings.",
        )
    success, message = WindowsFileService.create_folder(
        folder_name=req.folder_name,
        parent_directory_id=req.parent_directory_id,
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return {"success": True, "message": message}


@router.post(
    "/system/files/read",
    response_model=ReadDocumentResponse,
    summary="Read Document Preview",
)
async def read_document(req: ReadDocumentRequest) -> ReadDocumentResponse:
    """Safely extract and preview text from supported document formats."""
    try:
        return WindowsFileService.read_document_preview(
            file_path=req.file_path,
            max_chars=req.max_length,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


# ==========================================
# Module 4: System Intelligence Endpoints
# ==========================================

@router.get(
    "/system/telemetry",
    response_model=SystemTelemetryResponse,
    summary="Get Real-Time Windows System Telemetry",
)
async def get_system_telemetry(
    refresh: bool = Query(False, description="Force fresh measurement bypassing rate-limit cache"),
) -> SystemTelemetryResponse:
    """Retrieve real measurements of CPU, RAM, primary disk, battery, and OS version."""
    if not WindowsSystemService.get_permission_status("system_telemetry"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System telemetry permission ('system_telemetry') is currently disabled.",
        )
    return WindowsSystemService.get_system_telemetry(force_refresh=refresh)


@router.get(
    "/system/telemetry/detailed",
    summary="Get Detailed Hardware and Multi-Drive Telemetry",
)
async def get_detailed_hardware_metrics() -> Dict[str, Any]:
    """Retrieve comprehensive hardware status: all drives, CPU model, logical cores, and network."""
    if not WindowsSystemService.get_permission_status("system_telemetry"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System telemetry permission ('system_telemetry') is currently disabled.",
        )
    return WindowsSystemService.get_detailed_hardware_metrics()


# ==========================================
# Module 5: Windows Notification Endpoints
# ==========================================

@router.get(
    "/system/notifications",
    response_model=List[NotificationItem],
    summary="List Notification History",
)
async def list_notifications(
    limit: int = Query(50, ge=1, le=200, description="Max notifications to retrieve"),
    unread_only: bool = Query(False, description="Filter for unread notifications only"),
) -> List[NotificationItem]:
    """Retrieve persistent notification history from SQLite."""
    return WindowsNotificationService.list_notifications(limit=limit, unread_only=unread_only)


@router.post(
    "/system/notifications",
    summary="Send Native Windows Toast Notification",
)
async def send_notification(req: CreateNotificationRequest) -> dict:
    """Dispatch a native Windows toast notification and record it in persistent history."""
    success, message, item = WindowsNotificationService.send_notification(
        title=req.title,
        message=req.message,
        notification_type=req.type,
        source=req.source,
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)
    return {"success": True, "message": message, "notification": item.model_dump()}


@router.put(
    "/system/notifications/{notification_id}/read",
    summary="Mark Notification as Read",
)
async def mark_notification_read(notification_id: str) -> dict:
    """Mark a specific notification as read."""
    updated = WindowsNotificationService.mark_as_read(notification_id)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"success": True, "message": "Notification marked as read."}


@router.put(
    "/system/notifications/read-all",
    summary="Mark All Notifications as Read",
)
async def mark_all_notifications_read() -> dict:
    """Mark all stored notifications as read."""
    count = WindowsNotificationService.mark_all_as_read()
    return {"success": True, "marked_count": count}


@router.delete(
    "/system/notifications/{notification_id}",
    summary="Delete a Notification",
)
async def delete_notification(notification_id: str) -> dict:
    """Delete a single notification from history."""
    deleted = WindowsNotificationService.clear_notification(notification_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"success": True, "message": "Notification deleted."}


@router.delete(
    "/system/notifications",
    summary="Clear All Notification History",
)
async def clear_all_notifications() -> dict:
    """Clear all notifications from database history."""
    count = WindowsNotificationService.clear_all_notifications()
    return {"success": True, "cleared_count": count}


@router.get(
    "/system/notifications/listener/status",
    response_model=SystemNotificationListenerStatus,
    summary="Check Windows Notification Listener Capability",
)
async def get_listener_status() -> SystemNotificationListenerStatus:
    """Check availability and opt-in status of external notification listening."""
    return WindowsNotificationService.check_listener_status()


# ==========================================
# Module 6: Controlled Desktop Automation Endpoints
# ==========================================

@router.post(
    "/system/actions/execute",
    response_model=ActionExecutionResult,
    summary="Execute an Allowlisted Desktop Action",
)
async def execute_action(req: ExecuteActionRequest) -> ActionExecutionResult:
    """Execute a single structured allowlisted action with parameter validation and audit logging."""
    return ControlledAutomationService.execute_action(req)


@router.get(
    "/system/actions/history",
    response_model=List[ActionAuditItem],
    summary="Get Desktop Action Audit History",
)
async def get_action_history(
    limit: int = Query(50, ge=1, le=200, description="Max audit records to retrieve"),
    status_filter: Optional[str] = Query(None, description="Optional filter by status (EXECUTED, FAILED, REJECTED, etc.)"),
) -> List[ActionAuditItem]:
    """Retrieve immutable audit trail of all automated desktop actions."""
    return ControlledAutomationService.get_audit_history(limit=limit, status_filter=status_filter)


@router.post(
    "/system/workflows/execute",
    response_model=WorkflowExecutionResult,
    summary="Execute a Multi-Step Workflow with Fail-Fast Semantics",
)
async def execute_workflow(req: WorkflowExecuteRequest) -> WorkflowExecutionResult:
    """Sequentially execute a multi-step declarative workflow. Halts immediately upon step failure."""
    return ControlledAutomationService.execute_workflow(req)


class IntentEvaluateRequest(BaseModel):
    message: str


@router.post(
    "/system/actions/evaluate",
    dependencies=[Depends(enforce_loopback_only)],
    summary="Evaluate & Execute Approved Local Windows Intent (Loopback Only)",
)
async def evaluate_local_intent(req: IntentEvaluateRequest) -> Dict[str, Any]:
    """Check if prompt maps to an allowlisted local Windows action and execute it locally."""
    from app.services.action_intent_service import ActionIntentService
    reply = ActionIntentService.evaluate_intent(req.message)
    return {"matched": bool(reply), "reply": reply}


