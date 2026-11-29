"""Pydantic schemas and models for Windows System Intelligence (Phase 5)."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ActionStatusEnum(str, Enum):
    PENDING = "PENDING"
    PENDING_CONFIRMATION = "PENDING_CONFIRMATION"
    CONFIRMED = "CONFIRMED"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"


class NotificationTypeEnum(str, Enum):
    INFO = "info"
    WARNING = "warning"
    SUCCESS = "success"
    ERROR = "error"


# ==========================================
# Application Intelligence Models
# ==========================================
class AppItem(BaseModel):
    name: str = Field(..., description="Unique application identifier / name")
    display_name: str = Field(..., description="Human-readable application display name")
    executable_path: Optional[str] = Field(None, description="Absolute path to executable binary")
    icon_path: Optional[str] = Field(None, description="Path or uri to application icon")
    publisher: Optional[str] = Field(None, description="Application vendor or publisher")
    is_running: bool = Field(False, description="Whether the application has an active running process")
    pid: Optional[int] = Field(None, description="Primary process PID if currently running")
    memory_mb: Optional[float] = Field(None, description="Resident memory footprint in MB")
    source: str = Field("registry", description="Discovery source: registry, start_menu, or process")


class AppLaunchRequest(BaseModel):
    app_name: str = Field(..., description="Name or identifier of application to launch")
    executable_path: Optional[str] = Field(None, description="Optional explicit executable path")


class AppCloseRequest(BaseModel):
    pid: int = Field(..., description="Target process ID to close")
    process_name: str = Field(..., description="Expected process name for identity verification")
    confirmation_token: Optional[str] = Field(None, description="Confirmation token if confirmed by user")


class AppCloseConfirmResponse(BaseModel):
    status: str = Field(..., description="PENDING_CONFIRMATION | EXECUTED | REJECTED | GRACEFUL_CLOSE_FAILED | FAILED")
    message: str = Field(..., description="Explanation or prompt for user")
    requires_confirmation: bool = Field(True, description="Whether confirmation is required")
    confirmation_token: Optional[str] = Field(None, description="Secure token to confirm graceful close")
    requires_force_confirmation: bool = Field(False, description="Whether graceful close failed and force termination requires separate authorization")
    force_confirmation_token: Optional[str] = Field(None, description="Single-use token to authorize force termination")
    app_name: str = Field(..., description="Application or process display name")
    pid: int = Field(..., description="Target process ID")


class AppForceCloseRequest(BaseModel):
    pid: int = Field(..., description="Target process ID to force-terminate")
    process_name: str = Field(..., description="Expected process name for identity re-validation")
    force_confirmation_token: str = Field(..., description="Single-use force confirmation token")


class ProcessItem(BaseModel):
    pid: int = Field(..., description="Process ID")
    name: str = Field(..., description="Process image name (e.g. notepad.exe)")
    memory_mb: float = Field(..., description="Resident memory usage in MB")
    cpu_percent: Optional[float] = Field(None, description="Recent CPU usage percent if measured")
    exe_path: Optional[str] = Field(None, description="Executable path if accessible")
    is_protected: bool = Field(False, description="Whether process is a protected Windows system or HEVIKA component")


# ==========================================
# File Intelligence Models
# ==========================================
class ApprovedDirectoryItem(BaseModel):
    id: str = Field(..., description="Directory identifier")
    path: str = Field(..., description="Canonical absolute path")
    label: str = Field(..., description="Human-friendly label (e.g. Documents)")
    is_default: bool = Field(False, description="Whether this is a default Windows user directory")
    added_at: str = Field(..., description="ISO timestamp when directory was approved")


class FileItem(BaseModel):
    name: str = Field(..., description="File name with extension")
    path: str = Field(..., description="Canonical path to file")
    extension: str = Field(..., description="File extension (lowercase, e.g. .pdf)")
    size_bytes: int = Field(..., description="File size in bytes")
    size_formatted: str = Field(..., description="Human-readable size (e.g. 2.4 MB)")
    modified_at: str = Field(..., description="Last modification timestamp (ISO)")
    created_at: Optional[str] = Field(None, description="Creation timestamp (ISO)")
    is_directory: bool = Field(False, description="Whether entry is a sub-directory")


class FileSearchRequest(BaseModel):
    query: str = Field("", description="Substring or pattern to search in file names")
    extension: Optional[str] = Field(None, description="Optional extension filter (e.g. .pdf or pdf)")
    directory_id: Optional[str] = Field(None, description="Specific approved directory ID, or all if omitted")
    max_results: int = Field(50, ge=1, le=200, description="Maximum number of search results to return")


class FileOpenRequest(BaseModel):
    file_path: str = Field(..., description="Canonical path of file to open in default Windows app")


class CreateFolderRequest(BaseModel):
    parent_directory_id: Optional[str] = Field(None, description="Approved directory ID (defaults to Documents)")
    folder_name: str = Field(..., description="Name of the new folder to create")


class ReadDocumentRequest(BaseModel):
    file_path: str = Field(..., description="Canonical path to document")
    max_length: int = Field(50000, ge=100, le=500000, description="Max characters to read for preview")


class ReadDocumentResponse(BaseModel):
    file_name: str
    file_path: str
    extension: str
    size_bytes: int
    content: str
    is_truncated: bool
    total_characters: int


# ==========================================
# System Intelligence / Telemetry Models
# ==========================================
class SystemTelemetryResponse(BaseModel):
    cpu_percent: float = Field(..., description="Total system CPU utilization (0-100%)")
    ram_total_gb: float = Field(..., description="Total physical RAM in GB")
    ram_used_gb: float = Field(..., description="Used physical RAM in GB")
    ram_free_gb: float = Field(..., description="Available physical RAM in GB")
    ram_percent: float = Field(..., description="RAM utilization percentage (0-100%)")
    disk_total_gb: float = Field(..., description="System drive total capacity in GB")
    disk_used_gb: float = Field(..., description="System drive used space in GB")
    disk_free_gb: float = Field(..., description="System drive free space in GB")
    disk_percent: float = Field(..., description="System drive utilization percentage (0-100%)")
    has_battery: bool = Field(False, description="Whether machine has a battery (laptop/tablet)")
    battery_percent: Optional[int] = Field(None, description="Battery state of charge (0-100%)")
    battery_charging: Optional[bool] = Field(None, description="Whether AC power is connected")
    os_name: str = Field(..., description="Operating system name (e.g. Windows 11)")
    os_version: str = Field(..., description="OS build / kernel version")
    computer_name: str = Field(..., description="Windows hostname")
    user_name: str = Field(..., description="Current logged-in user")
    uptime_seconds: float = Field(..., description="HEVIKA service uptime in seconds")
    timestamp: str = Field(..., description="ISO UTC timestamp of measurement")


# ==========================================
# Notification Models
# ==========================================
class NotificationItem(BaseModel):
    id: str = Field(..., description="Unique notification ID")
    title: str = Field(..., description="Notification title")
    message: str = Field(..., description="Notification body message")
    source: str = Field("HEVIKA", description="Source app: HEVIKA or external app name")
    type: NotificationTypeEnum = Field(NotificationTypeEnum.INFO, description="Visual severity type")
    is_read: bool = Field(False, description="Read state")
    created_at: str = Field(..., description="Creation ISO timestamp")
    metadata_json: Optional[str] = Field(None, description="Optional extra structured attributes")


class CreateNotificationRequest(BaseModel):
    title: str = Field(..., max_length=120, description="Notification header title")
    message: str = Field(..., max_length=1000, description="Notification message body")
    type: NotificationTypeEnum = Field(NotificationTypeEnum.INFO, description="Notification category")
    source: str = Field("HEVIKA", description="Originating component")


class SystemNotificationListenerStatus(BaseModel):
    is_supported: bool = Field(False, description="Whether Windows UserNotificationListener API is supported")
    is_authorized: bool = Field(False, description="Whether user granted Windows notification access")
    status_message: str = Field(..., description="Diagnostics or explanation of listener capability")
    last_polled_at: Optional[str] = Field(None, description="Last poll timestamp")


# ==========================================
# Controlled Action Automation Models
# ==========================================
class ActionAuditItem(BaseModel):
    id: str = Field(..., description="Unique action audit entry ID")
    action_type: str = Field(..., description="Allowlisted action identifier")
    parameters_json: str = Field("{}", description="Action parameters encoded as JSON")
    status: ActionStatusEnum = Field(ActionStatusEnum.PENDING, description="Execution lifecycle status")
    result_json: Optional[str] = Field(None, description="Output payload encoded as JSON")
    error_details: Optional[str] = Field(None, description="Error message if failed or rejected")
    requires_confirmation: bool = Field(False, description="Whether action was gated by confirmation")
    is_confirmed: bool = Field(False, description="Whether user explicitly confirmed execution")
    created_at: str = Field(..., description="Execution timestamp")


class ExecuteActionRequest(BaseModel):
    action_type: str = Field(..., description="Allowlisted action type (open_app, close_app, search_files, etc.)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action arguments")
    confirmation_token: Optional[str] = Field(None, description="Confirmation token if confirming a previous request")


class ActionExecutionResult(BaseModel):
    action_id: str
    action_type: str
    status: ActionStatusEnum
    success: bool
    summary: str
    requires_confirmation: bool = False
    confirmation_token: Optional[str] = None
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# ==========================================
# Permissions & Privacy Governance Models
# ==========================================
class PermissionItem(BaseModel):
    permission_key: str = Field(..., description="Key identifier (e.g. app_control)")
    display_name: str = Field(..., description="Human-friendly permission name")
    description: str = Field(..., description="Scope of allowed operations")
    is_enabled: bool = Field(True, description="Toggle state")
    updated_at: str = Field(..., description="Last modification timestamp")


class UpdatePermissionRequest(BaseModel):
    permission_key: str = Field(..., description="Target permission to configure")
    is_enabled: bool = Field(..., description="New toggle state")


# ==========================================
# Multi-Step Workflow Automation Models
# ==========================================
class WorkflowStepRequest(BaseModel):
    step_id: str = Field(..., description="Unique step identifier within workflow")
    name: str = Field(..., description="Human-readable step title")
    action_type: str = Field(..., description="Allowlisted action type")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Parameters for action")


class WorkflowStepResult(BaseModel):
    step_id: str
    name: str
    action_type: str
    status: ActionStatusEnum
    success: bool
    summary: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


class WorkflowExecuteRequest(BaseModel):
    workflow_name: str = Field(..., description="Identifier or name of workflow")
    steps: List[WorkflowStepRequest] = Field(..., min_length=1, description="Sequential steps to execute")


class WorkflowExecutionResult(BaseModel):
    workflow_name: str
    status: str = Field(..., description="COMPLETED | FAILED | HALTED | PENDING_CONFIRMATION")
    success: bool
    total_steps: int
    completed_steps: int
    failed_step_index: Optional[int] = None
    step_results: List[WorkflowStepResult]
    summary: str

