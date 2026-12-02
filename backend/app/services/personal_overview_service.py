"""Personal Overview Orchestration Service for HEVIKA AI.

Aggregates today's agenda, upcoming events, pending and overdue tasks,
recently completed tasks, memory statistics, pending approval queues,
and connected services into a single unified summary dashboard payload.
"""

from datetime import datetime
from typing import Dict

from app.core.logging import get_logger
from app.models.personal_intelligence import PersonalOverviewSummary
from app.services.calendar_service import CalendarService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_profile_service import PersonalProfileService
from app.services.personal_task_service import PersonalTaskService
from app.services.productivity_integrations_service import ProductivityIntegrationsService

logger = get_logger("hevika.services.overview")


class PersonalOverviewService:
    """Service providing consolidated personal intelligence summaries."""

    @classmethod
    def get_overview(cls, owner_id: str = "primary_user") -> PersonalOverviewSummary:
        """Fetch unified personal intelligence dashboard overview scoped to owner_id."""
        resolved_owner = (owner_id or "primary_user").strip() or "primary_user"
        profile = PersonalProfileService.get_profile(owner_id=resolved_owner)

        # Compute dynamic greeting based on local time
        now = datetime.now()
        hour = now.hour
        if 5 <= hour < 12:
            time_greeting = "Good morning"
        elif 12 <= hour < 17:
            time_greeting = "Good afternoon"
        elif 17 <= hour < 22:
            time_greeting = "Good evening"
        else:
            time_greeting = "Good night"

        name = profile.preferred_name or "there"
        greeting = f"{time_greeting}, {name}."

        today_agenda = CalendarService.get_today_agenda(owner_id=resolved_owner)
        upcoming_events = CalendarService.get_upcoming_events(days=7, owner_id=resolved_owner)
        pending_tasks = PersonalTaskService.get_pending_tasks(limit=20, owner_id=resolved_owner)
        overdue_tasks = PersonalTaskService.get_overdue_tasks(owner_id=resolved_owner)
        completed_tasks = PersonalTaskService.get_recently_completed_tasks(limit=5, owner_id=resolved_owner)
        memory_counts = PersonalMemoryService.get_memory_counts_by_category(owner_id=resolved_owner)
        pending_approvals = PersonalMemoryService.get_pending_approvals(limit=5, owner_id=resolved_owner)
        services = ProductivityIntegrationsService.list_services()

        return PersonalOverviewSummary(
            greeting=greeting,
            current_time=now.strftime("%A, %B %d, %Y • %I:%M %p"),
            today_agenda=today_agenda,
            upcoming_events=upcoming_events,
            pending_tasks=pending_tasks,
            overdue_tasks=overdue_tasks,
            recently_completed_tasks=completed_tasks,
            memory_count_by_category=memory_counts,
            pending_memory_approvals=pending_approvals,
            connected_services_status=services,
            personalization_enabled=profile.personalization_enabled,
        )
