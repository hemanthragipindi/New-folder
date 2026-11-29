"""Pydantic models and schemas for Phase 7: Autonomous Workflows."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class WorkflowStatusEnum(str, Enum):
    CREATED = "Created"
    PLANNING = "Planning"
    AWAITING_APPROVAL = "Awaiting Approval"
    READY = "Ready"
    RUNNING = "Running"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


class StepStatusEnum(str, Enum):
    PENDING = "pending"
    READY = "ready"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"


class RiskLevelEnum(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ApprovalStatusEnum(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    CONSUMED = "consumed"


class ScheduleTypeEnum(str, Enum):
    ONCE = "once"
    DAILY = "daily"
    WEEKLY = "weekly"
    CUSTOM = "custom"


class VerificationStatusEnum(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class ToolCategoryEnum(str, Enum):
    WINDOWS = "windows"
    FILES = "files"
    PERSONAL = "personal"
    NOTIFICATIONS = "notifications"
    WORKFLOW = "workflow"


class BaseResponse(BaseModel, Generic[T]):
    """Standardized response envelope."""
    success: bool = True
    message: str = "Operation completed successfully"
    data: Optional[T] = None
    error: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


# ----------------------------------------------------------------------
# Tool Registry Schemas
# ----------------------------------------------------------------------

class ToolDefinitionModel(BaseModel):
    name: str
    display_name: str
    category: ToolCategoryEnum
    description: str
    parameters_schema: Dict[str, Any]
    is_sensitive: bool = False
    required_permissions: List[str] = Field(default_factory=list)
    timeout_seconds: int = 30
    confirmation_policy: str = "auto"  # "auto" or "explicit_user_confirmation"


# ----------------------------------------------------------------------
# Workflow Steps & Execution Models
# ----------------------------------------------------------------------

class WorkflowStepModel(BaseModel):
    id: str
    workflow_id: str
    step_number: int
    title: str
    description: Optional[str] = None
    tool_name: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    dependencies: List[int] = Field(default_factory=list)
    is_sensitive: bool = False
    status: StepStatusEnum = StepStatusEnum.PENDING
    retry_count: int = 0
    max_retries: int = 2
    result: Optional[Dict[str, Any]] = None
    verification_status: VerificationStatusEnum = VerificationStatusEnum.UNVERIFIED
    verification_details: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None


class WorkflowModel(BaseModel):
    id: str
    owner_id: str = "primary_user"
    title: str
    goal: str
    status: WorkflowStatusEnum = WorkflowStatusEnum.CREATED
    plan: Optional[List[WorkflowStepModel]] = None
    context: Dict[str, Any] = Field(default_factory=dict)
    total_steps: int = 0
    completed_steps: int = 0
    failed_steps: int = 0
    requires_approval: bool = False
    created_at: str
    updated_at: str
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    final_report: Optional[str] = None


class WorkflowCreateRequest(BaseModel):
    goal: str = Field(..., min_length=3, max_length=1000, description="Natural-language goal for the autonomous assistant")
    title: Optional[str] = Field(None, max_length=100, description="Optional title; generated automatically if omitted")
    auto_start: bool = Field(False, description="Whether to begin execution immediately after planning")
    template_id: Optional[str] = Field(None, description="Optional template identifier to instantiate from")
    parameters: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Initial parameters / inputs")
    owner_id: Optional[str] = Field("primary_user", description="Authenticated owner identifier")


class WorkflowApprovalItem(BaseModel):
    id: str
    workflow_id: str
    step_id: str
    owner_id: str = "primary_user"
    action_type: str
    action_summary: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevelEnum = RiskLevelEnum.MEDIUM
    status: ApprovalStatusEnum = ApprovalStatusEnum.PENDING
    confirmation_token: str
    expires_at: str
    decision_by: Optional[str] = None
    decision_reason: Optional[str] = None
    created_at: str
    decided_at: Optional[str] = None


class WorkflowApprovalDecisionRequest(BaseModel):
    confirmation_token: str = Field(..., description="Single-use time-limited confirmation token")
    decision: str = Field(..., description="'approve', 'reject', or 'cancel'")
    reason: Optional[str] = Field(None, max_length=500, description="Optional reason or feedback")
    decided_by: Optional[str] = Field("user", description="Actor issuing decision (never AI)")


class WorkflowScheduleItem(BaseModel):
    id: str
    workflow_id: Optional[str] = None
    owner_id: str = "primary_user"
    title: str
    goal: str
    template_id: Optional[str] = None
    schedule_type: ScheduleTypeEnum
    cron_expression: Optional[str] = None
    next_run_at: str
    last_run_at: Optional[str] = None
    is_active: bool = True
    required_permissions: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class WorkflowScheduleCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=100)
    goal: str = Field(..., min_length=3, max_length=1000)
    schedule_type: ScheduleTypeEnum = ScheduleTypeEnum.DAILY
    cron_expression: Optional[str] = None
    next_run_at: Optional[str] = None
    template_id: Optional[str] = None
    auto_start: bool = True
    owner_id: Optional[str] = "primary_user"


class WorkflowTemplateItem(BaseModel):
    id: str
    title: str
    description: str
    category: str
    goal_template: str
    default_params: Dict[str, Any] = Field(default_factory=dict)
    is_builtin: bool = True
    created_at: str


class WorkflowExecutionLogItem(BaseModel):
    id: str
    workflow_id: str
    step_id: Optional[str] = None
    execution_type: str
    status: str
    input_data: Optional[Dict[str, Any]] = None
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    execution_time_ms: Optional[int] = None
    created_at: str


class WorkflowOverviewSummary(BaseModel):
    active_workflows_count: int
    pending_approvals_count: int
    completed_today_count: int
    scheduled_workflows_count: int
    recent_workflows: List[WorkflowModel]
    pending_approvals: List[WorkflowApprovalItem]
    templates: List[WorkflowTemplateItem]
    available_tools_count: int
