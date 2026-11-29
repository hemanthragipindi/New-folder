"""Pydantic data models for Phase 6: Personal Intelligence.

Includes models for:
- Personal Memory Engine (facts, preferences, approval queue)
- Personal Profile & Customization Settings
- Tasks & Persistent Reminders
- Calendar Events & Conflict Detection
- Connected Productivity Services
- Personal Overview Summary
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class BaseResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str = "Success"
    data: T



# ==========================================
# 1. Enums
# ==========================================

class MemoryCategoryEnum(str, Enum):
    PERSONAL_FACTS = "personal_facts"
    PREFERENCES = "preferences"
    EDUCATION = "education"
    INTERESTS = "interests"
    PROJECTS = "projects"
    CONTEXT = "context"
    CUSTOM = "custom"


class MemorySourceEnum(str, Enum):
    USER_EXPLICIT = "user_explicit"
    AI_SUGGESTED = "ai_suggested"
    PROFILE_SYNC = "profile_sync"
    CONVERSATION = "conversation"
    MOBILE_COMPANION = "mobile_companion"


class MemoryApprovalStatusEnum(str, Enum):
    APPROVED = "approved"
    PENDING_APPROVAL = "pending_approval"
    REJECTED = "rejected"


class MemoryStatusEnum(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class TaskPriorityEnum(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class TaskStatusEnum(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class EventCategoryEnum(str, Enum):
    MEETING = "meeting"
    WORK = "work"
    PERSONAL = "personal"
    STUDY = "study"
    DEADLINE = "deadline"
    EVENT = "event"


class ReminderStatusEnum(str, Enum):
    PENDING = "pending"
    DISPATCHED = "dispatched"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"


class ServiceConnectionStatusEnum(str, Enum):
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"
    ERROR = "error"
    PENDING_AUTH = "pending_auth"


# ==========================================
# 2. Memory Models
# ==========================================

class MemoryRecord(BaseModel):
    id: str
    category: MemoryCategoryEnum = MemoryCategoryEnum.PERSONAL_FACTS
    content: str
    created_at: str
    updated_at: str
    source: MemorySourceEnum = MemorySourceEnum.USER_EXPLICIT
    approval_status: MemoryApprovalStatusEnum = MemoryApprovalStatusEnum.APPROVED
    expires_at: Optional[str] = None
    status: MemoryStatusEnum = MemoryStatusEnum.ACTIVE
    tags: List[str] = Field(default_factory=list)
    confidence: float = 1.0


class MemoryCreateRequest(BaseModel):
    category: MemoryCategoryEnum = MemoryCategoryEnum.PERSONAL_FACTS
    content: str = Field(..., min_length=1, max_length=2000)
    source: MemorySourceEnum = MemorySourceEnum.USER_EXPLICIT
    approval_status: Optional[MemoryApprovalStatusEnum] = None  # None -> auto-determined (user_explicit=APPROVED, ai=PENDING)
    expires_at: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class MemoryUpdateRequest(BaseModel):
    category: Optional[MemoryCategoryEnum] = None
    content: Optional[str] = Field(None, min_length=1, max_length=2000)
    approval_status: Optional[MemoryApprovalStatusEnum] = None
    status: Optional[MemoryStatusEnum] = None
    expires_at: Optional[str] = None
    tags: Optional[List[str]] = None


class MemoryQueryFilter(BaseModel):
    query: Optional[str] = None
    category: Optional[MemoryCategoryEnum] = None
    approval_status: Optional[MemoryApprovalStatusEnum] = None
    status: Optional[MemoryStatusEnum] = MemoryStatusEnum.ACTIVE
    limit: int = 50
    offset: int = 0


# ==========================================
# 3. Profile & Preferences Models
# ==========================================

class PersonalProfile(BaseModel):
    preferred_name: str = "User"
    language: str = "en"
    response_style: str = "concise"  # concise, detailed, technical, conversational
    communication_format: str = "bullet_points"  # bullet_points, paragraphs, code_first, balanced
    learning_preferences: str = "hands-on with practical examples"
    frequently_used_apps: List[str] = Field(default_factory=lambda: ["VS Code", "Notepad", "Chrome"])
    work_study_preferences: str = "focus blocks with structured milestones"
    project_context: str = "Developing HEVIKA Windows Desktop Assistant"
    notification_preferences: Dict[str, Any] = Field(
        default_factory=lambda: {
            "task_reminders": True,
            "calendar_alerts": True,
            "daily_agenda": False,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "08:00",
        }
    )
    personalization_enabled: bool = True
    memory_retrieval_enabled: bool = True
    active_memory_categories: List[str] = Field(
        default_factory=lambda: [
            MemoryCategoryEnum.PERSONAL_FACTS.value,
            MemoryCategoryEnum.PREFERENCES.value,
            MemoryCategoryEnum.PROJECTS.value,
            MemoryCategoryEnum.EDUCATION.value,
        ]
    )
    updated_at: str


class ProfileUpdateRequest(BaseModel):
    preferred_name: Optional[str] = None
    language: Optional[str] = None
    response_style: Optional[str] = None
    communication_format: Optional[str] = None
    learning_preferences: Optional[str] = None
    frequently_used_apps: Optional[List[str]] = None
    work_study_preferences: Optional[str] = None
    project_context: Optional[str] = None
    notification_preferences: Optional[Dict[str, Any]] = None
    personalization_enabled: Optional[bool] = None
    memory_retrieval_enabled: Optional[bool] = None
    active_memory_categories: Optional[List[str]] = None


# ==========================================
# 4. Tasks & Reminders Models
# ==========================================

class TaskRecord(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    category: str = "general"
    priority: TaskPriorityEnum = TaskPriorityEnum.MEDIUM
    status: TaskStatusEnum = TaskStatusEnum.TODO
    created_at: str
    due_date: Optional[str] = None
    reminder_date: Optional[str] = None
    completed_at: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    recurrence_rule: Optional[str] = None  # daily, weekly, monthly, None


class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    category: str = "general"
    priority: TaskPriorityEnum = TaskPriorityEnum.MEDIUM
    due_date: Optional[str] = None
    reminder_date: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    recurrence_rule: Optional[str] = None


class TaskUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[TaskPriorityEnum] = None
    status: Optional[TaskStatusEnum] = None
    due_date: Optional[str] = None
    reminder_date: Optional[str] = None
    project_id: Optional[str] = None
    project_name: Optional[str] = None
    recurrence_rule: Optional[str] = None


class TaskFilter(BaseModel):
    query: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[TaskPriorityEnum] = None
    status: Optional[TaskStatusEnum] = None
    is_completed: Optional[bool] = None
    limit: int = 100
    offset: int = 0


class ScheduledReminderRecord(BaseModel):
    id: str
    task_id: Optional[str] = None
    event_id: Optional[str] = None
    title: str
    message: str
    remind_at: str
    status: ReminderStatusEnum = ReminderStatusEnum.PENDING
    recurrence_rule: Optional[str] = None
    dispatched_at: Optional[str] = None
    created_at: str


class ReminderCreateRequest(BaseModel):
    task_id: Optional[str] = None
    event_id: Optional[str] = None
    title: str = Field(..., min_length=1, max_length=255)
    message: str = Field(..., min_length=1, max_length=1000)
    remind_at: str
    recurrence_rule: Optional[str] = None


class ReminderSnoozeRequest(BaseModel):
    snooze_minutes: int = Field(default=10, ge=1, le=1440)


# ==========================================
# 5. Calendar Models
# ==========================================

class CalendarEventRecord(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    start_time: str
    end_time: str
    is_all_day: bool = False
    location: Optional[str] = None
    category: EventCategoryEnum = EventCategoryEnum.EVENT
    recurrence_rule: Optional[str] = None
    reminder_minutes_before: Optional[int] = None
    task_id: Optional[str] = None
    created_at: str
    updated_at: str


class CalendarEventCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    start_time: str
    end_time: str
    is_all_day: bool = False
    location: Optional[str] = None
    category: EventCategoryEnum = EventCategoryEnum.EVENT
    recurrence_rule: Optional[str] = None
    reminder_minutes_before: Optional[int] = None
    task_id: Optional[str] = None


class CalendarEventUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    is_all_day: Optional[bool] = None
    location: Optional[str] = None
    category: Optional[EventCategoryEnum] = None
    recurrence_rule: Optional[str] = None
    reminder_minutes_before: Optional[int] = None
    task_id: Optional[str] = None


class CalendarViewFilter(BaseModel):
    start_date: str
    end_date: str
    category: Optional[EventCategoryEnum] = None


class ConflictDetectionResult(BaseModel):
    has_conflict: bool
    conflicting_events: List[CalendarEventRecord] = Field(default_factory=list)


# ==========================================
# 6. Connected Productivity Services Models
# ==========================================

class ConnectedServiceRecord(BaseModel):
    id: str  # google_calendar, microsoft_outlook_calendar, google_gmail, microsoft_outlook_mail
    provider: str  # google, microsoft
    service_type: str  # calendar, email
    display_name: str
    connection_status: ServiceConnectionStatusEnum = ServiceConnectionStatusEnum.DISCONNECTED
    account_email: Optional[str] = None
    scopes: List[str] = Field(default_factory=list)
    last_synced_at: Optional[str] = None
    error_details: Optional[str] = None
    created_at: str
    updated_at: str


class ServiceConnectRequest(BaseModel):
    account_email: Optional[str] = None
    auth_code_or_token: Optional[str] = None


# ==========================================
# 7. Personal Overview Summary
# ==========================================

class PersonalOverviewSummary(BaseModel):
    greeting: str
    current_time: str
    today_agenda: List[CalendarEventRecord] = Field(default_factory=list)
    upcoming_events: List[CalendarEventRecord] = Field(default_factory=list)
    pending_tasks: List[TaskRecord] = Field(default_factory=list)
    overdue_tasks: List[TaskRecord] = Field(default_factory=list)
    recently_completed_tasks: List[TaskRecord] = Field(default_factory=list)
    memory_count_by_category: Dict[str, int] = Field(default_factory=dict)
    pending_memory_approvals: List[MemoryRecord] = Field(default_factory=list)
    connected_services_status: List[ConnectedServiceRecord] = Field(default_factory=list)
    personalization_enabled: bool = True
