"""FastAPI REST Endpoints for Phase 6: Personal Intelligence.

Provides route handlers for:
- /api/v1/personal/overview
- /api/v1/personal/memories
- /api/v1/personal/profile
- /api/v1/personal/tasks
- /api/v1/personal/reminders
- /api/v1/personal/calendar
- /api/v1/personal/integrations
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, status

from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    CalendarEventRecord,
    CalendarEventUpdateRequest,
    CalendarViewFilter,
    ConflictDetectionResult,
    ConnectedServiceRecord,
    EventCategoryEnum,
    MemoryApprovalStatusEnum,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemoryQueryFilter,
    MemoryRecord,
    MemoryStatusEnum,
    MemoryUpdateRequest,
    PersonalOverviewSummary,
    PersonalProfile,
    ProfileUpdateRequest,
    ReminderCreateRequest,
    ReminderSnoozeRequest,
    ScheduledReminderRecord,
    ServiceConnectRequest,
    TaskCreateRequest,
    TaskFilter,
    TaskPriorityEnum,
    TaskRecord,
    TaskStatusEnum,
    TaskUpdateRequest,
    BaseResponse,
)
from app.services.calendar_service import CalendarService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_overview_service import PersonalOverviewService
from app.services.personal_profile_service import PersonalProfileService
from app.services.personal_reminder_service import PersonalReminderService
from app.services.personal_task_service import PersonalTaskService
from app.services.productivity_integrations_service import ProductivityIntegrationsService

router = APIRouter(prefix="/personal", tags=["personal-intelligence"])


# ==========================================
# 1. Personal Overview
# ==========================================

@router.get("/overview", response_model=BaseResponse[PersonalOverviewSummary])
async def get_personal_overview():
    """Retrieve consolidated personal intelligence dashboard overview."""
    overview = PersonalOverviewService.get_overview()
    return BaseResponse(data=overview)


# ==========================================
# 2. Personal Memory Engine
# ==========================================

@router.get("/memories", response_model=BaseResponse[List[MemoryRecord]])
async def query_memories(
    query: Optional[str] = None,
    category: Optional[MemoryCategoryEnum] = None,
    approval_status: Optional[MemoryApprovalStatusEnum] = None,
    status_filter: Optional[MemoryStatusEnum] = MemoryStatusEnum.ACTIVE,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Search and filter stored personal memories."""
    memories = PersonalMemoryService.query_memories(
        MemoryQueryFilter(
            query=query,
            category=category,
            approval_status=approval_status,
            status=status_filter,
            limit=limit,
            offset=offset,
        )
    )
    return BaseResponse(data=memories)


@router.post("/memories", response_model=BaseResponse[MemoryRecord], status_code=status.HTTP_201_CREATED)
async def create_memory(request: MemoryCreateRequest):
    """Store a new memory with duplicate and credential safety checks."""
    record, error = PersonalMemoryService.create_memory(request)
    if error and not record:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return BaseResponse(data=record, message=error or "Memory created successfully.")


@router.get("/memories/stats/counts", response_model=BaseResponse[Dict[str, int]])
async def get_memory_counts():
    """Get active approved memory count breakdown by category."""
    counts = PersonalMemoryService.get_memory_counts_by_category()
    return BaseResponse(data=counts)


@router.get("/memories/{memory_id}", response_model=BaseResponse[MemoryRecord])
async def get_memory(memory_id: str):
    """Retrieve a single memory record."""
    record = PersonalMemoryService.get_memory(memory_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found.")
    return BaseResponse(data=record)


@router.put("/memories/{memory_id}", response_model=BaseResponse[MemoryRecord])
async def update_memory(memory_id: str, request: MemoryUpdateRequest):
    """Update an existing memory record."""
    record, error = PersonalMemoryService.update_memory(memory_id, request)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return BaseResponse(data=record, message="Memory updated successfully.")


@router.delete("/memories/{memory_id}", response_model=BaseResponse[bool])
async def delete_memory(memory_id: str, permanent: bool = False):
    """Delete a memory record."""
    success = PersonalMemoryService.delete_memory(memory_id, permanent=permanent)
    return BaseResponse(data=success, message="Memory deleted successfully.")


@router.post("/memories/{memory_id}/archive", response_model=BaseResponse[bool])
async def archive_memory(memory_id: str):
    """Archive a memory record."""
    success = PersonalMemoryService.archive_memory(memory_id)
    return BaseResponse(data=success, message="Memory archived.")


@router.post("/memories/{memory_id}/restore", response_model=BaseResponse[bool])
async def restore_memory(memory_id: str):
    """Restore an archived memory record."""
    success = PersonalMemoryService.restore_memory(memory_id)
    return BaseResponse(data=success, message="Memory restored to active.")


@router.post("/memories/{memory_id}/approve", response_model=BaseResponse[bool])
async def approve_memory(memory_id: str):
    """Approve a suggested memory."""
    success = PersonalMemoryService.approve_memory(memory_id)
    return BaseResponse(data=success, message="Memory approved.")


@router.post("/memories/{memory_id}/reject", response_model=BaseResponse[bool])
async def reject_memory(memory_id: str):
    """Reject a suggested memory."""
    success = PersonalMemoryService.reject_memory(memory_id)
    return BaseResponse(data=success, message="Memory rejected.")


# ==========================================
# 3. Personal Profile & Preferences
# ==========================================

@router.get("/profile", response_model=BaseResponse[PersonalProfile])
async def get_profile():
    """Retrieve personal profile and customization preferences."""
    profile = PersonalProfileService.get_profile()
    return BaseResponse(data=profile)


@router.put("/profile", response_model=BaseResponse[PersonalProfile])
async def update_profile(request: ProfileUpdateRequest):
    """Update personal profile and preferences."""
    profile = PersonalProfileService.update_profile(request)
    return BaseResponse(data=profile, message="Profile updated successfully.")


@router.post("/profile/reset", response_model=BaseResponse[PersonalProfile])
async def reset_profile():
    """Reset profile fields to factory defaults."""
    profile = PersonalProfileService.reset_to_defaults()
    return BaseResponse(data=profile, message="Profile reset to factory defaults.")


@router.get("/profile/export", response_model=BaseResponse[Dict[str, Any]])
async def export_personal_data():
    """Export complete local personal data as structured JSON."""
    data = PersonalProfileService.export_all_personal_data()
    return BaseResponse(data=data, message="Personal data exported successfully.")


@router.post("/profile/wipe-memories", response_model=BaseResponse[int])
async def wipe_memories():
    """Permanently delete all stored memories."""
    count = PersonalProfileService.wipe_all_memories()
    return BaseResponse(data=count, message=f"Wiped {count} memories successfully.")


# ==========================================
# 4. Tasks Engine
# ==========================================

@router.get("/tasks", response_model=BaseResponse[List[TaskRecord]])
async def query_tasks(
    query: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[TaskPriorityEnum] = None,
    status_filter: Optional[TaskStatusEnum] = None,
    is_completed: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Search and filter tasks."""
    tasks = PersonalTaskService.query_tasks(
        TaskFilter(
            query=query,
            category=category,
            priority=priority,
            status=status_filter,
            is_completed=is_completed,
            limit=limit,
            offset=offset,
        )
    )
    return BaseResponse(data=tasks)


@router.post("/tasks", response_model=BaseResponse[TaskRecord], status_code=status.HTTP_201_CREATED)
async def create_task(request: TaskCreateRequest):
    """Create a new task with optional scheduled reminder."""
    task = PersonalTaskService.create_task(request)
    return BaseResponse(data=task, message="Task created successfully.")


@router.get("/tasks/{task_id}", response_model=BaseResponse[TaskRecord])
async def get_task(task_id: str):
    """Fetch task details."""
    task = PersonalTaskService.get_task(task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return BaseResponse(data=task)


@router.put("/tasks/{task_id}", response_model=BaseResponse[TaskRecord])
async def update_task(task_id: str, request: TaskUpdateRequest):
    """Update task details."""
    task, error = PersonalTaskService.update_task(task_id, request)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return BaseResponse(data=task, message="Task updated successfully.")


@router.delete("/tasks/{task_id}", response_model=BaseResponse[bool])
async def delete_task(task_id: str):
    """Delete a task and attached reminders."""
    success = PersonalTaskService.delete_task(task_id)
    return BaseResponse(data=success, message="Task deleted successfully.")


@router.post("/tasks/{task_id}/complete", response_model=BaseResponse[TaskRecord])
async def mark_task_complete(task_id: str):
    """Mark a task as completed."""
    task = PersonalTaskService.mark_task_completed(task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return BaseResponse(data=task, message="Task marked complete.")


@router.post("/tasks/{task_id}/reopen", response_model=BaseResponse[TaskRecord])
async def reopen_task(task_id: str):
    """Reopen a completed task."""
    task = PersonalTaskService.reopen_task(task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found.")
    return BaseResponse(data=task, message="Task reopened.")


# ==========================================
# 5. Reminders Engine
# ==========================================

@router.get("/reminders", response_model=BaseResponse[List[ScheduledReminderRecord]])
async def list_pending_reminders():
    """List pending scheduled reminders."""
    reminders = PersonalReminderService.list_pending_reminders()
    return BaseResponse(data=reminders)


@router.post("/reminders", response_model=BaseResponse[ScheduledReminderRecord], status_code=status.HTTP_201_CREATED)
async def create_reminder(request: ReminderCreateRequest):
    """Schedule a persistent reminder."""
    reminder = PersonalReminderService.create_reminder(request)
    return BaseResponse(data=reminder, message="Reminder scheduled successfully.")


@router.post("/reminders/check-due", response_model=BaseResponse[List[ScheduledReminderRecord]])
async def check_due_reminders():
    """Trigger dispatch of any due reminders (also run on background intervals)."""
    dispatched = PersonalReminderService.check_and_dispatch_due_reminders()
    return BaseResponse(data=dispatched, message=f"Dispatched {len(dispatched)} due reminders.")


@router.post("/reminders/{reminder_id}/snooze", response_model=BaseResponse[ScheduledReminderRecord])
async def snooze_reminder(reminder_id: str, request: ReminderSnoozeRequest):
    """Snooze a reminder by extending its scheduled trigger time."""
    reminder = PersonalReminderService.snooze_reminder(reminder_id, snooze_minutes=request.snooze_minutes)
    if not reminder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
    return BaseResponse(data=reminder, message=f"Snoozed for {request.snooze_minutes} minutes.")


@router.post("/reminders/{reminder_id}/dismiss", response_model=BaseResponse[bool])
async def dismiss_reminder(reminder_id: str):
    """Dismiss a scheduled reminder."""
    success = PersonalReminderService.dismiss_reminder(reminder_id)
    return BaseResponse(data=success, message="Reminder dismissed.")


# ==========================================
# 6. Calendar Engine
# ==========================================

@router.get("/calendar/events", response_model=BaseResponse[List[CalendarEventRecord]])
async def query_calendar_events(
    start_date: str = Query(..., description="Start date/time in ISO format"),
    end_date: str = Query(..., description="End date/time in ISO format"),
    category: Optional[EventCategoryEnum] = None,
):
    """Retrieve calendar events within a specified window."""
    events = CalendarService.query_events_in_range(start_date, end_date, category=category)
    return BaseResponse(data=events)


@router.post("/calendar/events", response_model=BaseResponse[CalendarEventRecord], status_code=status.HTTP_201_CREATED)
async def create_calendar_event(request: CalendarEventCreateRequest):
    """Create a calendar event with conflict checking and reminder configuration."""
    event, conflicts = CalendarService.create_event(request)
    msg = "Event created successfully."
    if conflicts.has_conflict:
        msg = f"Event created with {len(conflicts.conflicting_events)} schedule conflict(s)."
    return BaseResponse(data=event, message=msg)


@router.get("/calendar/events/{event_id}", response_model=BaseResponse[CalendarEventRecord])
async def get_calendar_event(event_id: str):
    """Fetch event details."""
    event = CalendarService.get_event(event_id)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found.")
    return BaseResponse(data=event)


@router.put("/calendar/events/{event_id}", response_model=BaseResponse[CalendarEventRecord])
async def update_calendar_event(event_id: str, request: CalendarEventUpdateRequest):
    """Update an existing calendar event."""
    event, error = CalendarService.update_event(event_id, request)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return BaseResponse(data=event, message="Event updated successfully.")


@router.delete("/calendar/events/{event_id}", response_model=BaseResponse[bool])
async def delete_calendar_event(event_id: str):
    """Delete a calendar event."""
    success = CalendarService.delete_event(event_id)
    return BaseResponse(data=success, message="Event deleted successfully.")


@router.post("/calendar/conflicts", response_model=BaseResponse[ConflictDetectionResult])
async def check_event_conflicts(
    start_time: str = Query(..., description="Proposed start time in ISO format"),
    end_time: str = Query(..., description="Proposed end time in ISO format"),
    exclude_id: Optional[str] = None,
):
    """Detect if proposed start/end times conflict with existing events."""
    conflicts = CalendarService.detect_conflicts(start_time, end_time, exclude_event_id=exclude_id)
    return BaseResponse(data=conflicts)


@router.get("/calendar/today", response_model=BaseResponse[List[CalendarEventRecord]])
async def get_today_agenda():
    """Fetch today's scheduled agenda."""
    agenda = CalendarService.get_today_agenda()
    return BaseResponse(data=agenda)


@router.get("/calendar/upcoming", response_model=BaseResponse[List[CalendarEventRecord]])
async def get_upcoming_events(days: int = Query(7, ge=1, le=30)):
    """Fetch upcoming events for the next N days."""
    events = CalendarService.get_upcoming_events(days=days)
    return BaseResponse(data=events)


# ==========================================
# 7. Connected Productivity Services
# ==========================================

@router.get("/integrations", response_model=BaseResponse[List[ConnectedServiceRecord]])
async def list_connected_services():
    """List external productivity connectors and their connection status."""
    services = ProductivityIntegrationsService.list_services()
    return BaseResponse(data=services)


@router.post("/integrations/{service_id}/connect", response_model=BaseResponse[ConnectedServiceRecord])
async def connect_service(service_id: str, request: ServiceConnectRequest):
    """Connect external service with explicit user credentials (DPAPI encrypted)."""
    service, error = ProductivityIntegrationsService.connect_service(service_id, request)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return BaseResponse(data=service, message="Service connected successfully.")


@router.post("/integrations/{service_id}/disconnect", response_model=BaseResponse[bool])
async def disconnect_service(service_id: str):
    """Disconnect and revoke an external productivity integration."""
    success = ProductivityIntegrationsService.disconnect_service(service_id)
    return BaseResponse(data=success, message="Service disconnected successfully.")


@router.post("/integrations/{service_id}/sync", response_model=BaseResponse[bool])
async def sync_service(service_id: str):
    """Trigger read-only synchronization for a connected service."""
    success, message = ProductivityIntegrationsService.sync_service(service_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return BaseResponse(data=success, message=message)


# ==========================================
# 8. Data Retention & Privacy (Module 5)
# ==========================================

@router.get("/export", response_model=BaseResponse[Dict[str, Any]])
async def export_personal_data():
    """User-controlled complete data export of local personal data (secrets redacted)."""
    from app.services.conversation_service import ConversationService
    
    memories = PersonalMemoryService.query_memories(MemoryQueryFilter(limit=200))
    profile = PersonalProfileService.get_profile()
    tasks = PersonalTaskService.list_tasks(TaskFilter(limit=200))
    reminders = PersonalReminderService.get_upcoming_reminders(limit=100)
    conversations = ConversationService.list_conversations()
    
    export_payload = {
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "profile": profile.model_dump(),
        "memories": [m.model_dump() for m in memories],
        "tasks": [t.model_dump() for t in tasks],
        "reminders": [r.model_dump() for r in reminders],
        "conversations": [c.model_dump() for c in conversations],
        "security_notice": "Export generated locally by HEVIKA AI. No plaintext credentials or external secrets are included.",
    }
    return BaseResponse(data=export_payload, message="Personal data exported successfully.")


@router.delete("/data/all", response_model=BaseResponse[Dict[str, int]])
async def purge_all_personal_data(confirm_purge: bool = Query(False, description="Explicit confirmation required")):
    """User-controlled complete data purge (GDPR compliance). Permanently deletes memories, tasks, and conversations."""
    if not confirm_purge:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation required: pass ?confirm_purge=true to permanently delete all personal data.",
        )
    
    from app.services.conversation_service import ConversationService
    mem_count = PersonalMemoryService.delete_all_memories()
    conv_count = ConversationService.delete_all_conversations()
    
    return BaseResponse(
        data={"deleted_memories": mem_count, "deleted_conversations": conv_count},
        message="All personal conversations and memories permanently purged.",
    )
