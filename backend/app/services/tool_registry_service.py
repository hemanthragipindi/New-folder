"""Unified Tool Registry Service for HEVIKA Autonomous Workflows (Phase 7).

Wraps all existing Phase 5 and Phase 6 capabilities: Windows intelligence,
file inspection, personal memory, tasks, calendar, and notifications.
Enforces parameter validation, permission checks, timeouts, and audit logging.
"""

from datetime import datetime, timezone
import json
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemorySourceEnum,
    TaskCreateRequest,
    TaskPriorityEnum,
    TaskUpdateRequest,
)
from app.models.workflow_engine import ToolCategoryEnum, ToolDefinitionModel
from app.services.calendar_service import CalendarService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_profile_service import PersonalProfileService
from app.services.personal_reminder_service import PersonalReminderService
from app.services.personal_task_service import PersonalTaskService
from app.services.windows_app_service import WindowsAppService
from app.services.windows_file_service import WindowsFileService
from app.services.windows_notification_service import WindowsNotificationService
from app.services.windows_system_service import WindowsSystemService

logger = get_logger("hevika.services.tool_registry")


class ToolExecutionError(Exception):
    """Custom exception raised when tool execution fails."""
    pass


class ToolRegistryService:
    """Central registry and controlled dispatcher for all executable tools."""

    _tools: Dict[str, ToolDefinitionModel] = {}
    _handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
    _initialized: bool = False

    @classmethod
    def _ensure_initialized(cls) -> None:
        if cls._initialized:
            return
        cls._register_all_tools()
        cls._initialized = True

    @classmethod
    def _register_tool(
        cls,
        name: str,
        display_name: str,
        category: ToolCategoryEnum,
        description: str,
        parameters_schema: Dict[str, Any],
        handler: Callable[[Dict[str, Any]], Any],
        is_sensitive: bool = False,
        required_permissions: Optional[List[str]] = None,
        timeout_seconds: int = 30,
        confirmation_policy: str = "auto",
    ) -> None:
        tool_def = ToolDefinitionModel(
            name=name,
            display_name=display_name,
            category=category,
            description=description,
            parameters_schema=parameters_schema,
            is_sensitive=is_sensitive,
            required_permissions=required_permissions or [],
            timeout_seconds=timeout_seconds,
            confirmation_policy=confirmation_policy,
        )
        cls._tools[name] = tool_def
        cls._handlers[name] = handler

    @classmethod
    def _register_all_tools(cls) -> None:
        # ==============================================================
        # Category A: Windows System Intelligence
        # ==============================================================
        cls._register_tool(
            name="discover_apps",
            display_name="Discover Installed Applications",
            category=ToolCategoryEnum.WINDOWS,
            description="Scans the Windows Registry and Start Menu for registered software.",
            parameters_schema={"query": {"type": "string", "optional": True}},
            handler=lambda params: [
                a.dict() if hasattr(a, "dict") else a
                for a in WindowsAppService.discover_installed_applications(force_refresh=params.get("force_refresh", False))
                if not params.get("query") or params["query"].lower() in a.display_name.lower() or params["query"].lower() in a.name.lower()
            ][: params.get("limit", 50)],
            required_permissions=["app_control"],
        )

        cls._register_tool(
            name="launch_app",
            display_name="Safely Launch Application",
            category=ToolCategoryEnum.WINDOWS,
            description="Launches an approved application executable or built-in accessory without shell execution.",
            parameters_schema={"app_name": {"type": "string", "required": True}},
            handler=cls._tool_launch_app,
            required_permissions=["app_control"],
        )

        cls._register_tool(
            name="close_app",
            display_name="Request Application Closure",
            category=ToolCategoryEnum.WINDOWS,
            description="Requests graceful closure (WM_CLOSE) for an active user application process.",
            parameters_schema={
                "pid": {"type": "integer", "required": True},
                "process_name": {"type": "string", "required": True},
            },
            handler=cls._tool_close_app,
            is_sensitive=True,
            required_permissions=["app_control"],
            confirmation_policy="explicit_user_confirmation",
        )

        cls._register_tool(
            name="get_system_telemetry",
            display_name="Inspect System Telemetry",
            category=ToolCategoryEnum.WINDOWS,
            description="Reads real-time Windows CPU utilization, RAM usage, primary disk capacity, and battery status.",
            parameters_schema={},
            handler=lambda params: WindowsSystemService.get_system_telemetry(force_refresh=True).dict(),
            required_permissions=["system_telemetry"],
        )

        cls._register_tool(
            name="get_hardware_info",
            display_name="Retrieve Hardware Information",
            category=ToolCategoryEnum.WINDOWS,
            description="Retrieves multi-drive capacities, CPU processor architecture, and host metrics.",
            parameters_schema={},
            handler=lambda params: WindowsSystemService.get_detailed_hardware_metrics(),
            required_permissions=["system_telemetry"],
        )

        # ==============================================================
        # Category B: File & Storage Intelligence
        # ==============================================================
        cls._register_tool(
            name="search_files",
            display_name="Search Approved Files & Documents",
            category=ToolCategoryEnum.FILES,
            description="Safely searches filenames in approved directories (Downloads, Documents, Desktop) with extension filtering.",
            parameters_schema={
                "query": {"type": "string", "optional": True},
                "directory": {"type": "string", "optional": True, "default": "downloads"},
                "extensions": {"type": "list[string]", "optional": True},
                "min_size_mb": {"type": "number", "optional": True},
            },
            handler=cls._tool_search_files,
            required_permissions=["file_search"],
        )

        cls._register_tool(
            name="read_document",
            display_name="Read Supported Document Content",
            category=ToolCategoryEnum.FILES,
            description="Extracts sanitized plain text from approved documents (TXT, MD, PDF, DOCX, CSV).",
            parameters_schema={
                "relative_path": {"type": "string", "required": True},
                "directory": {"type": "string", "optional": True, "default": "documents"},
                "max_chars": {"type": "integer", "optional": True, "default": 10000},
            },
            handler=cls._tool_read_document,
            required_permissions=["file_search"],
        )

        cls._register_tool(
            name="create_folder",
            display_name="Create Approved Folder",
            category=ToolCategoryEnum.FILES,
            description="Creates a new organized directory inside an approved user workspace folder.",
            parameters_schema={
                "folder_name": {"type": "string", "required": True},
                "parent_directory": {"type": "string", "optional": True, "default": "documents"},
            },
            handler=cls._tool_create_folder,
            is_sensitive=True,
            required_permissions=["file_create"],
            confirmation_policy="explicit_user_confirmation",
        )

        cls._register_tool(
            name="open_file",
            display_name="Open File with Windows Default App",
            category=ToolCategoryEnum.FILES,
            description="Opens a designated file in an approved directory using the Windows default registered application.",
            parameters_schema={
                "relative_path": {"type": "string", "required": True},
                "directory": {"type": "string", "optional": True, "default": "documents"},
            },
            handler=cls._tool_open_file,
            required_permissions=["file_search"],
        )

        # ==============================================================
        # Category C: Personal Intelligence
        # ==============================================================
        cls._register_tool(
            name="retrieve_memories",
            display_name="Recall Approved Personal Memories",
            category=ToolCategoryEnum.PERSONAL,
            description="Retrieves relevant personal facts, preferences, and project contexts from local SQLite memory.",
            parameters_schema={
                "query": {"type": "string", "required": True},
                "limit": {"type": "integer", "optional": True, "default": 5},
            },
            handler=lambda params: [
                m.dict() for m in PersonalMemoryService.retrieve_relevant_context(
                    query=params["query"], limit=params.get("limit", 5)
                )
            ],
            required_permissions=["personal_memory"],
        )

        cls._register_tool(
            name="create_memory",
            display_name="Store New Personal Memory",
            category=ToolCategoryEnum.PERSONAL,
            description="Saves a user fact or preference locally with automatic credential scrubbing.",
            parameters_schema={
                "content": {"type": "string", "required": True},
                "category": {"type": "string", "optional": True, "default": "personal_facts"},
                "tags": {"type": "list[string]", "optional": True},
            },
            handler=cls._tool_create_memory,
            required_permissions=["personal_memory"],
        )

        cls._register_tool(
            name="retrieve_tasks",
            display_name="List Personal Tasks",
            category=ToolCategoryEnum.PERSONAL,
            description="Lists pending, overdue, or completed tasks with priorities and deadlines.",
            parameters_schema={
                "status": {"type": "string", "optional": True},
                "priority": {"type": "string", "optional": True},
            },
            handler=lambda params: [
                t.dict() for t in PersonalTaskService.get_pending_tasks(
                    limit=params.get("limit", 50)
                )
            ],
            required_permissions=["personal_tasks"],
        )

        cls._register_tool(
            name="create_task",
            display_name="Create Personal Task",
            category=ToolCategoryEnum.PERSONAL,
            description="Creates a new task item with deadline and priority, optionally scheduling an alert reminder.",
            parameters_schema={
                "title": {"type": "string", "required": True},
                "description": {"type": "string", "optional": True},
                "priority": {"type": "string", "optional": True, "default": "medium"},
                "due_date": {"type": "string", "optional": True},
                "reminder_date": {"type": "string", "optional": True},
            },
            handler=cls._tool_create_task,
            required_permissions=["personal_tasks"],
        )

        cls._register_tool(
            name="retrieve_calendar",
            display_name="Inspect Calendar Agenda & Events",
            category=ToolCategoryEnum.PERSONAL,
            description="Retrieves scheduled events for today or across a specified date range.",
            parameters_schema={
                "start_time": {"type": "string", "optional": True},
                "end_time": {"type": "string", "optional": True},
                "today_only": {"type": "boolean", "optional": True, "default": False},
            },
            handler=cls._tool_retrieve_calendar,
            required_permissions=["personal_calendar"],
        )

        cls._register_tool(
            name="create_calendar_event",
            display_name="Schedule Calendar Event",
            category=ToolCategoryEnum.PERSONAL,
            description="Schedules a new meeting or event with start/end time and automatic conflict detection.",
            parameters_schema={
                "title": {"type": "string", "required": True},
                "start_time": {"type": "string", "required": True},
                "end_time": {"type": "string", "required": True},
                "description": {"type": "string", "optional": True},
                "location": {"type": "string", "optional": True},
            },
            handler=cls._tool_create_calendar_event,
            required_permissions=["personal_calendar"],
        )

        cls._register_tool(
            name="get_user_profile",
            display_name="Retrieve Personal Profile & Settings",
            category=ToolCategoryEnum.PERSONAL,
            description="Reads personal preferences, preferred name, communication format, and study habits.",
            parameters_schema={},
            handler=lambda params: PersonalProfileService.get_profile().dict(),
            required_permissions=["personal_memory"],
        )

        # ==============================================================
        # Category D: Notifications & Alerts
        # ==============================================================
        cls._register_tool(
            name="send_notification",
            display_name="Send Windows Toast Notification",
            category=ToolCategoryEnum.NOTIFICATIONS,
            description="Displays an immediate native Windows alert banner with sound and message content.",
            parameters_schema={
                "title": {"type": "string", "required": True},
                "message": {"type": "string", "required": True},
                "type": {"type": "string", "optional": True, "default": "info"},
            },
            handler=cls._tool_send_notification,
            required_permissions=["notifications_send"],
        )

        cls._register_tool(
            name="schedule_reminder",
            display_name="Schedule Future Reminder Alert",
            category=ToolCategoryEnum.NOTIFICATIONS,
            description="Queues a scheduled Windows reminder alert to fire at a specified future timestamp.",
            parameters_schema={
                "title": {"type": "string", "required": True},
                "message": {"type": "string", "required": True},
                "trigger_at": {"type": "string", "required": True},
            },
            handler=cls._tool_schedule_reminder,
            required_permissions=["personal_tasks"],
        )

    # ------------------------------------------------------------------
    # Tool Handler Implementations
    # ------------------------------------------------------------------

    @classmethod
    def _tool_launch_app(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        app_name = params.get("app_name") or params.get("name")
        if not app_name:
            raise ToolExecutionError("Parameter 'app_name' is required.")
        ok, msg = WindowsAppService.launch_application(app_name)
        return {"success": ok, "message": msg, "target": app_name}

    @classmethod
    def _tool_close_app(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        pid = params.get("pid")
        proc_name = params.get("process_name")
        if not pid or not proc_name:
            raise ToolExecutionError("Both 'pid' and 'process_name' are required to close an application.")
        
        from app.services.windows_app_service import PROTECTED_PROCESSES
        clean_name = str(proc_name).lower().strip()
        if clean_name in PROTECTED_PROCESSES or int(pid) <= 4:
            raise ToolExecutionError(f"Security violation: Process '{proc_name}' (PID: {pid}) is a protected system component.")

        res = WindowsAppService.request_close_confirmation(pid=int(pid), process_name=str(proc_name))
        return res.dict() if hasattr(res, "dict") else res

    @staticmethod
    def _resolve_approved_target(directory_id: Optional[str], relative_or_path: str) -> str:
        from pathlib import Path
        candidate = str(relative_or_path or "").strip()
        p = Path(candidate)
        if p.is_absolute():
            return str(p)
        approved = WindowsFileService.list_approved_directories()
        target_dir = next((d for d in approved if d.id == (directory_id or "documents")), None)
        if not target_dir and approved:
            target_dir = approved[0]
        if target_dir:
            return str(Path(target_dir.path) / p)
        return candidate

    @classmethod
    def _tool_schedule_reminder(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        from app.models.personal_intelligence import ReminderCreateRequest
        reminder = PersonalReminderService.create_reminder(
            ReminderCreateRequest(
                title=params["title"],
                message=params["message"],
                remind_at=params["trigger_at"],
            )
        )
        return reminder.model_dump() if hasattr(reminder, "model_dump") else reminder.dict()

    @classmethod
    def _tool_search_files(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        directory = params.get("directory", "downloads")
        query = params.get("query") or ""
        extensions = params.get("extensions") or []
        min_size_mb = params.get("min_size_mb")
        single_ext = extensions[0] if isinstance(extensions, list) and len(extensions) == 1 else None

        files = WindowsFileService.search_files(
            query=query,
            extension=single_ext,
            directory_id=directory,
            max_results=params.get("limit", 50),
        )
        if isinstance(extensions, list) and len(extensions) > 1:
            norm_exts = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in extensions}
            files = [f for f in files if (f.extension or "").lower() in norm_exts]
        if min_size_mb:
            min_bytes = int(float(min_size_mb) * 1024 * 1024)
            files = [f for f in files if (f.size_bytes or 0) >= min_bytes]

        return {
            "count": len(files),
            "directory": directory,
            "files": [f.model_dump() if hasattr(f, "model_dump") else f for f in files],
        }

    @classmethod
    def _tool_read_document(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        rel_path = params.get("relative_path") or params.get("path")
        directory = params.get("directory", "documents")
        if not rel_path:
            raise ToolExecutionError("Parameter 'relative_path' is required.")
        target_path = cls._resolve_approved_target(directory, rel_path)
        doc = WindowsFileService.read_document_preview(
            file_path=target_path,
            max_chars=params.get("max_chars", 10000),
        )
        return doc.model_dump() if hasattr(doc, "model_dump") else doc

    @classmethod
    def _tool_send_notification(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        title = params.get("title", "HEVIKA AI")
        message = params.get("message", "")
        ok, msg, notif = WindowsNotificationService.send_notification(title=title, message=message)
        return {"success": ok, "message": msg, "id": notif.id}

    @classmethod
    def _tool_create_folder(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("folder_name") or params.get("name")
        parent = params.get("parent_directory", "documents")
        if not name:
            raise ToolExecutionError("Parameter 'folder_name' is required.")
        ok, msg = WindowsFileService.create_folder(folder_name=name, parent_directory_id=parent)
        if not ok:
            raise ToolExecutionError(msg)
        return {"success": ok, "message": msg, "folder_name": name, "parent_directory": parent}

    @classmethod
    def _tool_open_file(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        rel_path = params.get("relative_path") or params.get("path")
        directory = params.get("directory", "documents")
        if not rel_path:
            raise ToolExecutionError("Parameter 'relative_path' is required.")
        target_path = cls._resolve_approved_target(directory, rel_path)
        ok, msg = WindowsFileService.open_file_in_default_app(file_path=target_path)
        if not ok:
            raise ToolExecutionError(msg)
        return {"success": ok, "message": msg, "target": rel_path}

    @classmethod
    def _tool_create_memory(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        content = params.get("content")
        if not content:
            raise ToolExecutionError("Parameter 'content' is required.")
        cat = params.get("category", "personal_facts")
        try:
            category_enum = MemoryCategoryEnum(cat)
        except Exception:
            category_enum = MemoryCategoryEnum.PERSONAL_FACTS

        req = MemoryCreateRequest(
            category=category_enum,
            content=content,
            source=MemorySourceEnum.AI_SUGGESTED,
            tags=params.get("tags", []),
        )
        mem, duplicate = PersonalMemoryService.create_memory(req)
        return {
            "created": mem is not None,
            "memory": (mem.model_dump() if hasattr(mem, "model_dump") else mem.dict()) if mem else None,
            "duplicate_warning": duplicate,
        }

    @classmethod
    def _tool_create_task(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        title = params.get("title")
        if not title:
            raise ToolExecutionError("Parameter 'title' is required.")
        prio = params.get("priority", "medium")
        try:
            prio_enum = TaskPriorityEnum(prio.lower())
        except Exception:
            prio_enum = TaskPriorityEnum.MEDIUM

        req = TaskCreateRequest(
            title=title,
            description=params.get("description"),
            priority=prio_enum,
            due_date=params.get("due_date"),
            reminder_date=params.get("reminder_date"),
        )
        task = PersonalTaskService.create_task(req)
        return task.dict() if hasattr(task, "dict") else task

    @classmethod
    def _tool_retrieve_calendar(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        if params.get("today_only", False) or not params.get("start_time"):
            events = CalendarService.get_today_agenda()
            return {"view": "today_agenda", "count": len(events), "events": [e.dict() for e in events]}
        else:
            events = CalendarService.query_events_in_range(
                start_range=params["start_time"], end_range=params.get("end_time") or params["start_time"]
            )
            return {"view": "range", "count": len(events), "events": [e.dict() for e in events]}

    @classmethod
    def _tool_create_calendar_event(cls, params: Dict[str, Any]) -> Dict[str, Any]:
        title = params.get("title")
        start = params.get("start_time")
        end = params.get("end_time")
        if not title or not start or not end:
            raise ToolExecutionError("'title', 'start_time', and 'end_time' are required.")
        req = CalendarEventCreateRequest(
            title=title,
            start_time=start,
            end_time=end,
            description=params.get("description"),
            location=params.get("location"),
        )
        event, conflict = CalendarService.create_event(req)
        return {
            "created": True,
            "event": event.dict(),
            "has_conflict": conflict.has_conflict,
            "conflict_message": conflict.conflict_summary,
        }

    # ------------------------------------------------------------------
    # Public Execution & Inspection APIs
    # ------------------------------------------------------------------

    @classmethod
    def list_tools(cls) -> List[ToolDefinitionModel]:
        """Return metadata for all registered tools."""
        cls._ensure_initialized()
        return list(cls._tools.values())

    @classmethod
    def get_tool(cls, name: str) -> Optional[ToolDefinitionModel]:
        """Lookup tool definition by name."""
        cls._ensure_initialized()
        return cls._tools.get(name)

    @classmethod
    def check_permissions(cls, tool_name: str) -> Tuple[bool, List[str]]:
        """Verify that all required permissions for a tool are enabled in SQLite."""
        tool = cls.get_tool(tool_name)
        if not tool or not tool.required_permissions:
            return True, []

        conn = get_connection()
        try:
            cur = conn.cursor()
            placeholders = ",".join(["?"] * len(tool.required_permissions))
            cur.execute(
                f"SELECT permission_key FROM system_permissions WHERE permission_key IN ({placeholders}) AND is_enabled = 1",
                tool.required_permissions,
            )
            enabled = {r[0] for r in cur.fetchall()}
            missing = [p for p in tool.required_permissions if p not in enabled]
            return len(missing) == 0, missing
        finally:
            conn.close()

    @classmethod
    def _validate_parameters(cls, tool_def: ToolDefinitionModel, parameters: Dict[str, Any]) -> None:
        """Strictly validate runtime parameters against tool's declared parameter schema."""
        schema = tool_def.parameters_schema or {}

        # 1. Check required parameters
        for param_name, field_spec in schema.items():
            is_required = field_spec.get("required", False)
            if is_required:
                if param_name not in parameters or parameters[param_name] is None:
                    raise ToolExecutionError(
                        f"Validation failure for tool '{tool_def.name}': Required parameter '{param_name}' is missing."
                    )
                if field_spec.get("type") == "string" and isinstance(parameters[param_name], str) and not parameters[param_name].strip():
                    raise ToolExecutionError(
                        f"Validation failure for tool '{tool_def.name}': Required parameter '{param_name}' cannot be empty."
                    )

        # 2. Check for unexpected parameters
        allowed_keys = set(schema.keys()).union({"force_refresh", "limit", "app_name", "name", "relative_path", "path", "folder_name"})
        for k in parameters.keys():
            if k not in allowed_keys:
                raise ToolExecutionError(
                    f"Validation failure for tool '{tool_def.name}': Unexpected parameter '{k}' is not permitted."
                )

        # 3. Check types and security bounds (both schema fields and alias path keys)
        path_param_names = ("relative_path", "path", "folder_name", "file_name", "directory", "parent_directory")
        for param_name, val in parameters.items():
            if val is None:
                continue
            if param_name in path_param_names:
                if not isinstance(val, str):
                    raise ToolExecutionError(
                        f"Validation failure for tool '{tool_def.name}': Path parameter '{param_name}' must be a string."
                    )
                if ".." in val or val.startswith(("/", "\\")) or (len(val) >= 2 and val[1] == ":"):
                    raise ToolExecutionError(
                        f"Security rejection for tool '{tool_def.name}': Path traversal or absolute path detected in '{param_name}'."
                    )
            if param_name in schema:
                expected_type = schema[param_name].get("type")
                if expected_type == "string":
                    if not isinstance(val, str):
                        raise ToolExecutionError(
                            f"Validation failure for tool '{tool_def.name}': Parameter '{param_name}' must be a string."
                        )
                elif expected_type == "integer":
                    if not isinstance(val, int) or isinstance(val, bool):
                        raise ToolExecutionError(
                            f"Validation failure for tool '{tool_def.name}': Parameter '{param_name}' must be an integer."
                        )
                elif expected_type == "number":
                    if not isinstance(val, (int, float)) or isinstance(val, bool):
                        raise ToolExecutionError(
                            f"Validation failure for tool '{tool_def.name}': Parameter '{param_name}' must be a numeric value."
                        )
                elif expected_type == "boolean":
                    if not isinstance(val, bool):
                        raise ToolExecutionError(
                            f"Validation failure for tool '{tool_def.name}': Parameter '{param_name}' must be a boolean."
                        )
                elif expected_type == "list[string]":
                    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                        raise ToolExecutionError(
                            f"Validation failure for tool '{tool_def.name}': Parameter '{param_name}' must be a list of strings."
                        )

    @classmethod
    def execute_tool(cls, tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool with deterministic validation, permission checks, and timing."""
        cls._ensure_initialized()
        tool = cls.get_tool(tool_name)
        if not tool:
            raise ToolExecutionError(f"Tool '{tool_name}' is not in the approved tool registry.")

        # Check permissions
        has_perm, missing = cls.check_permissions(tool_name)
        if not has_perm:
            raise ToolExecutionError(
                f"Permission denied for tool '{tool_name}'. Required permission(s) disabled: {', '.join(missing)}"
            )

        # Strictly validate parameters against schema
        cls._validate_parameters(tool, parameters)

        handler = cls._handlers.get(tool_name)
        if not handler:
            raise ToolExecutionError(f"Handler not found for tool '{tool_name}'.")

        t0 = time.time()
        try:
            import concurrent.futures
            executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            future = executor.submit(handler, parameters)
            try:
                result = future.result(timeout=float(tool.timeout_seconds or 30))
            except concurrent.futures.TimeoutError:
                executor.shutdown(wait=False, cancel_futures=True)
                raise ToolExecutionError(
                    f"Tool '{tool_name}' timed out after {tool.timeout_seconds}s."
                )
            else:
                executor.shutdown(wait=False)
            elapsed_ms = int((time.time() - t0) * 1000)
            return {
                "success": True,
                "tool_name": tool_name,
                "result": result,
                "execution_time_ms": elapsed_ms,
            }
        except ToolExecutionError:
            raise
        except Exception as e:
            logger.error(f"Error executing tool '{tool_name}': {e}", exc_info=True)
            elapsed_ms = int((time.time() - t0) * 1000)
            raise ToolExecutionError(f"Tool '{tool_name}' failed during execution: {str(e)}")
