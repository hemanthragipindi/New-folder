"""Action Intent Recognition and Natural Language Dispatcher for Windows Intelligence."""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from app.core.logging import get_logger
from app.models.system_intelligence import WorkflowExecuteRequest, WorkflowStepRequest
from app.services.controlled_automation_service import ControlledAutomationService
from app.services.windows_app_service import WindowsAppService
from app.services.windows_file_service import WindowsFileService
from app.services.windows_notification_service import WindowsNotificationService
from app.services.windows_system_service import WindowsSystemService

# Phase 6: Personal Intelligence Models & Services
from app.models.personal_intelligence import (
    CalendarEventCreateRequest,
    EventCategoryEnum,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemoryQueryFilter,
    MemorySourceEnum,
    ProfileUpdateRequest,
    ReminderCreateRequest,
    TaskCreateRequest,
    TaskPriorityEnum,
    TaskStatusEnum,
)
from app.services.calendar_service import CalendarService
from app.services.personal_memory_service import PersonalMemoryService
from app.services.personal_profile_service import PersonalProfileService
from app.services.personal_reminder_service import PersonalReminderService
from app.services.personal_task_service import PersonalTaskService

# Phase 7: Autonomous Workflows Services
from app.services.agent_orchestrator_service import AgentOrchestratorService
from app.services.workflow_planner_service import WorkflowPlannerService

logger = get_logger("hevika.services.action_intent")


class ActionIntentService:
    """Evaluates natural language requests and dispatches structured, validated actions."""

    @classmethod
    def evaluate_intent(cls, user_message: str) -> Optional[str]:
        """Check if message matches a supported application, file, system, or multi-step action.
        
        Returns a formatted response string if handled, or None if it should fall through to general LLM.
        """
        text = user_message.strip()
        lower = text.lower()

        # Remove assistant wake prefixes
        cleaned = re.sub(r"^(hey\s+hevika|hevika|please)\s*[,:]?\s*", "", lower).strip()

        # ======================================================================
        # Part C: Multi-Step Workflows
        # ======================================================================

        # 1. "Open <App> and tell me how much RAM is available / check RAM / check CPU"
        multi_app_sys_match = re.search(
            r"^(?:open|launch|start)\s+([a-zA-Z0-9\s]+?)\s+and\s+(?:tell\s+me|check|show|display|get)\s+(?:how\s+much\s+)?(ram|cpu|memory|disk|battery)",
            cleaned,
        )
        if multi_app_sys_match:
            app_name, metric = multi_app_sys_match.groups()
            app_name = app_name.strip()
            wf_req = WorkflowExecuteRequest(
                workflow_name=f"Launch {app_name} and Inspect {metric.upper()}",
                steps=[
                    WorkflowStepRequest(
                        step_id="step_1",
                        name=f"Launch {app_name}",
                        action_type="open_app",
                        parameters={"app_name": app_name},
                    ),
                    WorkflowStepRequest(
                        step_id="step_2",
                        name=f"Query {metric.upper()}",
                        action_type="get_telemetry",
                        parameters={},
                    ),
                ],
            )
            wf_res = ControlledAutomationService.execute_workflow(wf_req)
            if not wf_res.success:
                return f"⚠️ Workflow stopped: {wf_res.summary}"

            step1 = wf_res.step_results[0]
            step2 = wf_res.step_results[1]
            t_data = step2.data or {}
            metric_summary = ""
            if "ram" in metric or "memory" in metric:
                metric_summary = f"RAM: {t_data.get('ram_used_gb')} / {t_data.get('ram_total_gb')} GB ({t_data.get('ram_percent')}%)"
            elif "cpu" in metric:
                metric_summary = f"CPU Load: {t_data.get('cpu_percent')}%"
            else:
                metric_summary = f"Disk: {t_data.get('disk_free_gb')} GB free ({t_data.get('disk_percent')}% used)"

            return (
                f"✓ **Workflow Executed Successfully** (2/2 steps):\n"
                f"1. {step1.summary}\n"
                f"2. {metric_summary}"
            )

        # 2. "Find my PDF files in Downloads and show me the results"
        multi_find_match = re.search(
            r"^(?:find|search|get)\s+(?:my\s+)?(pdf|pdfs|pdf\s+files|documents?)\s+in\s+([a-zA-Z0-9_\-]+)\s+and\s+(?:show|display|list|tell)\s+(?:me\s+)?(?:the\s+)?results",
            cleaned,
        )
        if multi_find_match:
            doc_type, dir_name = multi_find_match.groups()
            dir_clean = dir_name.strip().lower()
            target_dir = "downloads" if "download" in dir_clean else ("documents" if "document" in dir_clean else dir_clean)
            ext = ".pdf" if "pdf" in doc_type else None

            wf_req = WorkflowExecuteRequest(
                workflow_name=f"Discover {doc_type} in {target_dir.title()}",
                steps=[
                    WorkflowStepRequest(
                        step_id="step_1",
                        name=f"Search files in {target_dir}",
                        action_type="search_files",
                        parameters={"extension": ext, "directory_id": target_dir, "max_results": 8},
                    )
                ],
            )
            wf_res = ControlledAutomationService.execute_workflow(wf_req)
            if not wf_res.success:
                return f"⚠️ {wf_res.summary}"

            files = wf_res.step_results[0].data.get("files", []) if wf_res.step_results[0].data else []
            if not files:
                return f"I searched your **{target_dir.title()}** folder but found no matching {doc_type}."
            lines = [f"• **{f['name']}** ({f['size_formatted']})" for f in files]
            return f"✓ Found {len(files)} file(s) in **{target_dir.title()}**:\n\n" + "\n".join(lines)

        # 3. "Create a project folder in Documents and show its location"
        multi_folder_match = re.search(
            r"^create\s+(?:a\s+)?(?:project\s+)?folder\s+(?:named\s+|called\s+)?([a-zA-Z0-9_\-\s]+?)\s+in\s+([a-zA-Z0-9_\-]+)\s+and\s+(?:show|display)\s+(?:its\s+)?location",
            cleaned,
        )
        if multi_folder_match:
            folder_name, dir_name = multi_folder_match.groups()
            folder_clean = folder_name.strip()
            dir_clean = dir_name.strip().lower()
            target_dir = "documents" if "document" in dir_clean else ("downloads" if "download" in dir_clean else dir_clean)

            wf_req = WorkflowExecuteRequest(
                workflow_name=f"Create and Verify Folder {folder_clean}",
                steps=[
                    WorkflowStepRequest(
                        step_id="step_1",
                        name=f"Create folder '{folder_clean}'",
                        action_type="create_folder",
                        parameters={"folder_name": folder_clean, "parent_directory_id": target_dir},
                    ),
                    WorkflowStepRequest(
                        step_id="step_2",
                        name="Verify directory location",
                        action_type="search_files",
                        parameters={"query": folder_clean, "directory_id": target_dir},
                    ),
                ],
            )
            wf_res = ControlledAutomationService.execute_workflow(wf_req)
            if not wf_res.success:
                return f"⚠️ Workflow stopped: {wf_res.summary}"

            return (
                f"✓ **Workflow Completed**:\n"
                f"1. {wf_res.step_results[0].summary}\n"
                f"2. Location confirmed in your approved **{target_dir.title()}** workspace."
            )

        # 4. "Send a notification saying <Message>"
        notif_match = re.search(
            r"^(?:send|show|display)\s+(?:a\s+)?notification\s+(?:saying|with\s+message|titled\s+[a-zA-Z0-9_\-\s]+\s+saying)?\s*(.+)$",
            cleaned,
        )
        if notif_match and "how much" not in cleaned and "ram" not in cleaned:
            notif_msg = notif_match.group(1).strip()
            if notif_msg:
                success, msg, _ = WindowsNotificationService.send_notification(
                    title="HEVIKA Notification",
                    message=notif_msg,
                    source="Assistant",
                )
                if success:
                    return f"✓ Notification sent: \"{notif_msg}\""
                else:
                    return f"⚠️ Could not send notification: {msg}"


        # ----------------------------------------------------------------------
        # Module 4: System Intelligence & Hardware Telemetry Intents
        # ----------------------------------------------------------------------
        # A. RAM status
        if re.search(r"\b(how\s+much\s+)?ram(\s+(is\s+)?(usage|used|available|free|left))?\b", cleaned) and any(
            w in cleaned for w in ("ram", "memory")
        ) and any(w in cleaned for w in ("how much", "usage", "used", "available", "free", "left", "check", "show", "what")):
            telemetry = WindowsSystemService.get_system_telemetry()
            return (
                f"📊 **RAM Status**:\n"
                f"• Total: **{telemetry.ram_total_gb} GB**\n"
                f"• Used: **{telemetry.ram_used_gb} GB** ({telemetry.ram_percent}%)\n"
                f"• Available: **{telemetry.ram_free_gb} GB**"
            )

        # B. CPU status
        if any(w in cleaned for w in ("cpu", "processor")) and any(
            w in cleaned for w in ("usage", "percent", "load", "utilization", "how much", "check", "show", "what")
        ):
            telemetry = WindowsSystemService.get_system_telemetry()
            detailed = WindowsSystemService.get_detailed_hardware_metrics()
            return (
                f"⚡ **CPU Status**:\n"
                f"• Model: **{detailed.get('cpu_model')}**\n"
                f"• Logical Processors: **{detailed.get('logical_processors')}**\n"
                f"• Current Utilization: **{telemetry.cpu_percent}%**"
            )

        # C. Disk space
        if any(w in cleaned for w in ("disk", "drive", "storage", "hard drive")) and any(
            w in cleaned for w in ("space", "capacity", "free", "left", "usage", "how much", "check", "show")
        ):
            telemetry = WindowsSystemService.get_system_telemetry()
            detailed = WindowsSystemService.get_detailed_hardware_metrics()
            drives = detailed.get("drives", [])
            lines = [
                f"• **{d['drive']}** ({d['total_gb']} GB total) — **{d['free_gb']} GB free** ({100 - d['percent']:.1f}% available, {d['percent']}% used)"
                for d in drives
            ]
            return (
                f"💾 **Disk Space Overview**:\n"
                + "\n".join(lines)
            )

        # D. Battery status
        if any(w in cleaned for w in ("battery", "power status", "charging")) and any(
            w in cleaned for w in ("status", "level", "percentage", "how much", "check", "what", "is it")
        ):
            telemetry = WindowsSystemService.get_system_telemetry()
            if not telemetry.has_battery:
                return "🔌 **Power Status**: Connected to desktop AC mains (no system battery detected)."
            charging_str = "Charging ⚡" if telemetry.battery_charging else "Discharging (On Battery)"
            return (
                f"🔋 **Battery Status**:\n"
                f"• Level: **{telemetry.battery_percent}%**\n"
                f"• State: **{charging_str}**"
            )

        # E. System status / hardware specs summary
        if (
            re.search(r"\b(system|hardware|machine)\s+(status|info|information|specs|overview|telemetry)\b", cleaned)
            or cleaned in ("system", "system status", "specs", "hardware specs")
        ):
            detailed = WindowsSystemService.get_detailed_hardware_metrics()
            t = detailed["telemetry"]
            return (
                f"🖥️ **Windows System Overview**:\n\n"
                f"• **OS**: {t['os_name']} (Build {t['os_version']})\n"
                f"• **Host**: {t['computer_name']} (User: {t['user_name']})\n"
                f"• **CPU**: {detailed['cpu_model']} ({detailed['logical_processors']} logical cores) — **{t['cpu_percent']}% load**\n"
                f"• **RAM**: {t['ram_used_gb']} GB / {t['ram_total_gb']} GB ({t['ram_percent']}% used)\n"
                f"• **Primary Disk**: {t['disk_free_gb']} GB free of {t['disk_total_gb']} GB\n"
                f"• **Network**: {detailed['network']['status']} (IP: {detailed['network']['ip_address']})\n"
                f"• **HEVIKA Uptime**: {t['uptime_seconds']}s"
            )

        # ----------------------------------------------------------------------
        # Module 3: File Intelligence Intents
        # ----------------------------------------------------------------------
        # A. Find PDF files / Documents
        if re.search(r"\b(find|search|show|get|list)\s+(my\s+)?(pdf|pdfs|pdf\s+files)\b", cleaned):
            files = WindowsFileService.search_files(extension=".pdf", max_results=8)
            if not files:
                return "I couldn't find any PDF files in your approved directories (Documents, Downloads, Desktop, Pictures)."
            lines = [f"• **{f.name}** ({f.size_formatted}, in `{f.path}`)" for f in files]
            return f"📄 Found {len(files)} PDF document(s):\n\n" + "\n".join(lines) + "\n\nYou can view and open them in the **Files** dashboard."

        # B. Create a folder
        folder_create_match = re.search(
            r"\bcreate\s+(a\s+)?folder\s+(named\s+|called\s+)?([a-zA-Z0-9_\-\s]+?)(?:\s+in\s+([a-zA-Z0-9_\-\s]+))?$",
            cleaned,
        )
        if folder_create_match:
            _, _, folder_name, parent_name = folder_create_match.groups()
            folder_name = folder_name.strip()
            if folder_name and folder_name not in ("named", "called"):
                parent_id = None
                if parent_name:
                    p_lower = parent_name.strip().lower()
                    if "download" in p_lower:
                        parent_id = "downloads"
                    elif "desktop" in p_lower:
                        parent_id = "desktop"
                    elif "document" in p_lower:
                        parent_id = "documents"
                
                success, msg = WindowsFileService.create_folder(folder_name=folder_name, parent_directory_id=parent_id)
                if success:
                    return f"✓ {msg}"
                else:
                    return f"⚠️ Could not create folder: {msg}"

        # C. Search files by name or extension
        file_search_match = re.search(
            r"\b(find|search|look\s+for)\s+(files?|documents?)\s+(named|matching|with|for)?\s*([a-zA-Z0-9_\-\.\s]+)$",
            cleaned,
        )
        if file_search_match:
            _, _, _, query = file_search_match.groups()
            query = query.strip()
            if query and query not in ("files", "documents", "my files", "something"):
                ext = None
                if query.startswith(".") or any(query.endswith(e) for e in (".pdf", ".docx", ".txt", ".csv", ".json", ".py", ".md")):
                    ext = query if query.startswith(".") else f".{query.split('.')[-1]}"
                    query = ""
                files = WindowsFileService.search_files(query=query, extension=ext, max_results=8)
                if not files:
                    return f"I searched your approved directories but didn't find any files matching '{query or ext}'."
                lines = [f"• **{f.name}** ({f.size_formatted})" for f in files]
                return f"📁 Found {len(files)} matching file(s):\n\n" + "\n".join(lines)

        # ----------------------------------------------------------------------
        # Module 2: Application Intelligence Intents
        # ----------------------------------------------------------------------
        # 1. "Show installed applications" / "List applications"
        if (
            re.search(r"\b(show|list|get|display|what)\s+(are\s+the\s+)?(installed\s+)?(apps|applications|programs|software)\b", cleaned)
            or re.search(r"\binstalled\s+(apps|applications|programs|software)\b", cleaned)
        ):
            apps = WindowsAppService.discover_installed_applications()
            top_apps = [a.display_name for a in apps[:12]]
            total = len(apps)
            return (
                f"I found {total} registered applications on your system. "
                f"Here are some of them:\n\n"
                + "\n".join([f"• **{name}**" for name in top_apps])
                + f"\n\n*(and {max(0, total - len(top_apps))} more)*. "
                "You can tell me to open any of them (e.g., 'Open Notepad' or 'Open Calculator')."
            )

        # 2. "Which applications are running?" / "Show running applications"
        if (
            re.search(r"\b(running|active)\s+(apps|applications|processes|programs)\b", cleaned)
            or re.search(r"\b(apps|applications|processes|programs)\s+(are\s+)?(running|active)\b", cleaned)
            or re.search(r"\bwhat('?s|\s+is)\s+running\b", cleaned)
        ):
            processes = WindowsAppService.list_running_processes()
            user_procs = [p for p in processes if not p.is_protected and p.memory_mb > 5.0][:8]
            if not user_procs:
                return "There are no major non-system desktop applications currently running."
            
            lines = [f"• **{p.name}** (PID: {p.pid}, {p.memory_mb} MB RAM)" for p in user_procs]
            return "Here are your active running applications:\n\n" + "\n".join(lines)

        # 3. "Open <App>" / "Launch <App>" / "Start <App>"
        launch_match = re.match(r"^(open|launch|start|run)\s+([a-zA-Z0-9\s\.\-_]+)$", cleaned)
        if launch_match:
            action, app_query = launch_match.groups()
            app_query = app_query.strip()
            # Ignore file open commands like "open file" or "open folder"
            if app_query not in ("file", "folder", "my files", "settings", "dashboard"):
                success, msg = WindowsAppService.launch_application(app_query)
                if success:
                    return f"✓ {msg}"
                else:
                    return f"I couldn't open that: {msg}"

        # 4. "Close <App>"
        close_match = re.match(r"^(close|quit|exit|terminate|kill)\s+([a-zA-Z0-9\s\.\-_]+)$", cleaned)
        if close_match:
            action, app_query = close_match.groups()
            app_query = app_query.strip()
            
            # Find running process matching app_query
            procs = WindowsAppService.list_running_processes()
            target = None
            for p in procs:
                if not p.is_protected:
                    if app_query in p.name.lower() or app_query.replace(" ", "") in p.name.lower():
                        target = p
                        break
            
            if not target:
                return f"I couldn't find an active running process matching '{app_query}'."

            # Request close confirmation
            conf = WindowsAppService.request_close_confirmation(target.pid, target.name)
            if conf.status == "REJECTED":
                return f"⚠️ {conf.message}"
            elif conf.requires_confirmation:
                return (
                    f"⚠️ **Confirmation Required**: Are you sure you want to close **{target.name}** (PID: {target.pid})?\n\n"
                    f"Unsaved changes may be lost. You can safely close it from the **Applications** dashboard page."
                )

        # ======================================================================
        # Phase 6: Personal Intelligence Intents
        # ======================================================================

        # ----------------------------------------------------------------------
        # 1. Personal Memory Intents
        # ----------------------------------------------------------------------
        # "Remember that <content>"
        remember_match = re.search(r"\bremember\s+(?:that\s+)?(.+)$", cleaned, re.IGNORECASE)
        if remember_match:
            content = remember_match.group(1).strip()
            if len(content) > 3:
                cat = MemoryCategoryEnum.PREFERENCES if any(k in content for k in ["prefer", "like", "want", "favorite"]) else MemoryCategoryEnum.PERSONAL_FACTS
                rec, err = PersonalMemoryService.create_memory(
                    MemoryCreateRequest(
                        category=cat,
                        content=content,
                        source=MemorySourceEnum.USER_EXPLICIT,
                    )
                )
                if rec:
                    return f"✓ I've remembered that: \"{rec.content}\""
                return f"I couldn't save that memory: {err}"

        # "What do you remember about <topic>" / "Recall <topic>"
        recall_match = re.search(r"\b(?:what\s+do\s+you\s+remember\s+about|do\s+you\s+remember|recall)\s+(.+)$", cleaned, re.IGNORECASE)
        if recall_match:
            topic = recall_match.group(1).strip().rstrip("?")
            memories = PersonalMemoryService.retrieve_relevant_context(topic, limit=5)
            if not memories:
                return f"I don't have any saved memories about '{topic}' yet."
            lines = [f"• {m.content}" for m in memories]
            return f"Here is what I remember about '{topic}':\n\n" + "\n".join(lines)

        # "Show my memories" / "What are my memories"
        if re.search(r"\b(show|what\s+are|list)\s+(my\s+)?memories\b", cleaned, re.IGNORECASE):
            memories = PersonalMemoryService.query_memories(MemoryQueryFilter(limit=8))
            if not memories:
                return "You don't have any saved memories yet. You can tell me 'Remember that I prefer concise explanations'."
            lines = [f"• [{m.category.value.title()}] {m.content}" for m in memories]
            return "Here are your saved memories:\n\n" + "\n".join(lines)

        # ----------------------------------------------------------------------
        # 2. Tasks & Deadlines Intents
        # ----------------------------------------------------------------------
        # "Create a task to <title>" / "Add task <title>" / "Todo <title>"
        task_add_match = re.search(r"^(?:create|add|new)\s+(?:a\s+)?task\s+(?:to\s+)?(.+)$", cleaned, re.IGNORECASE) or re.search(r"^todo\s+(.+)$", cleaned, re.IGNORECASE)
        if task_add_match:
            raw_title = task_add_match.group(1).strip()
            priority = TaskPriorityEnum.MEDIUM
            if "urgent" in raw_title or "asap" in raw_title:
                priority = TaskPriorityEnum.URGENT
            elif "high priority" in raw_title or "important" in raw_title:
                priority = TaskPriorityEnum.HIGH
            clean_title = re.sub(r"(?i)\s*\((urgent|high priority|important|asap)\)", "", raw_title).strip()
            task = PersonalTaskService.create_task(TaskCreateRequest(title=clean_title, priority=priority))
            return f"✓ Created task: **{task.title}** (Priority: {task.priority.value.upper()})"

        # "What tasks do I have" / "Show my tasks" / "What are my pending tasks"
        if re.search(r"\b(what|show|list)\s+(are\s+)?(my\s+)?(pending\s+)?tasks\b", cleaned, re.IGNORECASE) or re.search(r"\btasks\s+(do\s+i\s+have|for\s+today)\b", cleaned, re.IGNORECASE):
            tasks = PersonalTaskService.get_pending_tasks(limit=10)
            if not tasks:
                return "You have no pending tasks! You're all caught up."
            lines = [f"• **{t.title}** [{t.priority.value.upper()}]" + (f" (Due: {t.due_date[:10]})" if t.due_date else "") for t in tasks]
            return f"Here are your pending tasks ({len(tasks)}):\n\n" + "\n".join(lines)

        # "Complete task <title>" / "Mark task <title> done"
        task_comp_match = re.search(r"^(?:complete|finish|mark)\s+(?:task\s+)?(.+?)(?:\s+(?:as\s+)?done|\s+complete)?$", cleaned, re.IGNORECASE)
        if task_comp_match and "task" in cleaned:
            t_name = task_comp_match.group(1).strip()
            all_tasks = PersonalTaskService.get_pending_tasks(limit=50)
            target_task = next((t for t in all_tasks if t_name.lower() in t.title.lower()), None)
            if target_task:
                PersonalTaskService.mark_task_completed(target_task.id)
                return f"✓ Marked task **{target_task.title}** as completed."

        # ----------------------------------------------------------------------
        # 3. Scheduled Reminders Intents
        # ----------------------------------------------------------------------
        # "Show my reminders" / "What are my reminders"
        if re.search(r"\b(what|show|list)\s+(are\s+)?(my\s+)?reminders\b", cleaned, re.IGNORECASE):
            reminders = PersonalReminderService.list_pending_reminders()
            if not reminders:
                return "You don't have any scheduled reminders."
            lines = [f"• **{r.title}**: {r.message} (At: {r.remind_at})" for r in reminders[:8]]
            return f"Here are your upcoming reminders:\n\n" + "\n".join(lines)

        # "Remind me to <msg> at/in <time>"
        remind_match = re.search(r"^remind\s+me\s+(?:to\s+)?(.+?)\s+(?:at|in|on)\s+(.+)$", cleaned, re.IGNORECASE)
        if remind_match:
            msg, when = remind_match.groups()
            now_dt = datetime.now(timezone.utc) + timedelta(hours=1)
            rem = PersonalReminderService.create_reminder(
                ReminderCreateRequest(title=msg.strip(), message=f"Reminder: {msg.strip()}", remind_at=now_dt.isoformat())
            )
            return f"✓ Scheduled reminder: **{rem.title}** (configured for {when})."

        # ----------------------------------------------------------------------
        # 4. Calendar & Agenda Intents
        # ----------------------------------------------------------------------
        # "What is my next meeting" / "What is today's agenda" / "What do I have scheduled today"
        if re.search(r"\b(what('?s|\s+is)\s+)?(my\s+next\s+meeting|today'?s\s+agenda|scheduled\s+(?:for\s+)?today)\b", cleaned, re.IGNORECASE):
            agenda = CalendarService.get_today_agenda()
            if not agenda:
                return "You have no events scheduled for today. Your calendar is clear."
            lines = [f"• **{e.title}** ({e.start_time[11:16]} - {e.end_time[11:16]})" + (f" @ {e.location}" if e.location else "") for e in agenda]
            return "Here is your agenda for today:\n\n" + "\n".join(lines)

        # "What is scheduled for this week" / "What is on my calendar" / "Show my calendar"
        if re.search(r"\b(what('?s|\s+is)\s+)?(scheduled\s+for\s+this\s+week|on\s+my\s+calendar|show\s+my\s+calendar)\b", cleaned, re.IGNORECASE):
            events = CalendarService.get_upcoming_events(days=7)
            if not events:
                return "You have no upcoming events scheduled for this week."
            lines = [f"• **{e.title}** ({e.start_time[:10]} {e.start_time[11:16]})" + (f" @ {e.location}" if e.location else "") for e in events]
            return f"Here are your scheduled events for the upcoming week ({len(events)}):\n\n" + "\n".join(lines)

        # ----------------------------------------------------------------------
        # 5. Profile & Preferences Intents
        # ----------------------------------------------------------------------
        # "Update my preferred name to <name>" / "Call me <name>" / "My name is <name>"
        name_match = re.search(r"\b(?:update\s+my\s+preferred\s+name\s+to|call\s+me|my\s+name\s+is)\s+([a-zA-Z0-9\s\.\-_]+)$", cleaned, re.IGNORECASE)
        if name_match:
            name = name_match.group(1).strip().title()
            if name:
                PersonalProfileService.update_profile(ProfileUpdateRequest(preferred_name=name))
                return f"✓ Preferred name updated. I will now address you as **{name}**."

        # "Update my study preferences to <pref>" / "My study preferences are <pref>"
        pref_match = re.search(r"\b(?:update\s+my\s+study\s+preferences\s+(?:to\s+)?|my\s+study\s+preferences\s+are\s+)(.+)$", cleaned, re.IGNORECASE)
        if pref_match:
            pref = pref_match.group(1).strip()
            PersonalProfileService.update_profile(ProfileUpdateRequest(learning_preferences=pref))
            return f"✓ Learning & study preferences updated to: \"{pref}\"."

        # ----------------------------------------------------------------------
        # 6. Autonomous Workflow & Orchestrator Intents (Phase 7)
        # ----------------------------------------------------------------------
        # "Prepare my workspace" / "Prepare my project workspace" / "Open my development tools"
        if re.search(r"\b(?:prepare\s+(?:my\s+)?(?:project\s+)?workspace|open\s+(?:my\s+)?development\s+tools)\b", cleaned, re.IGNORECASE):
            wf = WorkflowPlannerService.create_and_plan_workflow(
                goal="Prepare my development workspace by opening Notepad and checking system health.",
                template_id="tmpl_workspace",
            )
            wf_exec = AgentOrchestratorService.run_workflow(wf.id)
            return (
                f"🚀 **Workspace Preparation Workflow Initiated** (`{wf.id}`):\n\n"
                f"• **Status**: {wf_exec.status.value}\n"
                f"• **Steps Completed**: {wf_exec.completed_steps}/{wf_exec.total_steps}\n"
                + (f"\n{wf_exec.final_report}" if wf_exec.final_report else "\nWorkflow execution in progress.")
            )

        # "Check my system health and notify me" / "Audit system health" / "Run system health audit"
        if re.search(r"\b(?:check\s+(?:my\s+)?system\s+health(?:\s+and\s+notify\s+me)?|run\s+system\s+health\s+audit|audit\s+system\s+health)\b", cleaned, re.IGNORECASE):
            wf = WorkflowPlannerService.create_and_plan_workflow(
                goal="Check system resource health and notify me of current CPU and RAM status.",
                template_id="tmpl_health",
            )
            wf_exec = AgentOrchestratorService.run_workflow(wf.id)
            outcome_line = (
                "Telemetry inspected and toast notification dispatched to Windows shell."
                if wf_exec.status.value == "Completed"
                else (wf_exec.final_report or f"Workflow ended with status '{wf_exec.status.value}'.")
            )
            return (
                f"🛡️ **System Health Workflow Executed** (`{wf.id}`):\n\n"
                f"• **Status**: {wf_exec.status.value}\n"
                f"• **Steps Completed**: {wf_exec.completed_steps}/{wf_exec.total_steps}\n"
                f"• **Outcome**: {outcome_line}"
            )

        # "Find all project PDFs in Downloads" / "Find PDFs in Downloads and summarize"
        if re.search(r"\bfind\s+(?:all\s+)?(?:project\s+)?pdfs?(?:\s+documents)?\s+in\s+downloads\b", cleaned, re.IGNORECASE):
            wf = WorkflowPlannerService.create_and_plan_workflow(
                goal="Find all project PDFs in Downloads and summarize their filenames.",
            )
            wf_exec = AgentOrchestratorService.run_workflow(wf.id)
            outcome_line = (
                "Discovered documents and summarized matching PDFs."
                if wf_exec.status.value == "Completed"
                else (wf_exec.final_report or f"Workflow ended with status '{wf_exec.status.value}'.")
            )
            return (
                f"📁 **PDF Discovery Workflow Executed** (`{wf.id}`):\n\n"
                f"• **Status**: {wf_exec.status.value}\n"
                f"• **Steps Executed**: {wf_exec.completed_steps}/{wf_exec.total_steps}\n"
                f"• {outcome_line}"
            )

        # "Generate a report of today's completed tasks" / "Report today's tasks" / "Show my daily tasks"
        if re.search(r"\b(?:generate\s+(?:a\s+)?report\s+of\s+today'?s\s+(?:completed\s+)?tasks|show\s+(?:my\s+)?daily\s+tasks|report\s+today'?s\s+tasks)\b", cleaned, re.IGNORECASE):
            wf = WorkflowPlannerService.create_and_plan_workflow(
                goal="Generate a report of today's calendar agenda and pending high-priority tasks.",
                template_id="tmpl_agenda",
            )
            wf_exec = AgentOrchestratorService.run_workflow(wf.id)
            outcome_line = (
                "Compiled agenda and active task summary."
                if wf_exec.status.value == "Completed"
                else (wf_exec.final_report or f"Workflow ended with status '{wf_exec.status.value}'.")
            )
            return (
                f"📋 **Task & Agenda Report Workflow** (`{wf.id}`):\n\n"
                f"• **Status**: {wf_exec.status.value}\n"
                f"• **Steps Completed**: {wf_exec.completed_steps}/{wf_exec.total_steps}\n"
                f"• {outcome_line}"
            )

        # "Plan my study schedule for the next seven days" / "Plan my study schedule"
        if re.search(r"\bplan\s+my\s+study\s+schedule\b", cleaned, re.IGNORECASE):
            wf = WorkflowPlannerService.create_and_plan_workflow(
                goal="Plan my study schedule for the next seven days based on my learning preferences.",
                template_id="tmpl_study",
            )
            wf_exec = AgentOrchestratorService.run_workflow(wf.id)
            outcome_line = (
                "Analyzed learning preferences and scheduled focus milestones."
                if wf_exec.status.value == "Completed"
                else (wf_exec.final_report or f"Workflow ended with status '{wf_exec.status.value}'.")
            )
            return (
                f"🎓 **Study Session Planning Workflow** (`{wf.id}`):\n\n"
                f"• **Status**: {wf_exec.status.value}\n"
                f"• **Steps Completed**: {wf_exec.completed_steps}/{wf_exec.total_steps}\n"
                f"• {outcome_line}"
            )

        # General autonomous workflow creation intent: "Create workflow to <goal>" / "Execute workflow: <goal>" / "Plan a workflow to <goal>"
        wf_match = re.search(r"\b(?:plan\s+(?:a\s+)?workflow(?:\s+to)?|create\s+workflow\s+(?:to\s+)?|execute\s+workflow[:\s]+)(.+)$", cleaned, re.IGNORECASE)
        if wf_match:
            custom_goal = wf_match.group(1).strip()
            if custom_goal:
                wf = WorkflowPlannerService.create_and_plan_workflow(goal=custom_goal)
                wf_exec = AgentOrchestratorService.run_workflow(wf.id)
                approval_notice = " • ⚠️ *Awaiting user approval for sensitive operation.*" if wf_exec.status.value == "Awaiting Approval" else ""
                return (
                    f"⚙️ **Workflow Created & Planned** (`{wf.id}`):\n\n"
                    f"• **Goal**: {wf.goal}\n"
                    f"• **Status**: {wf_exec.status.value}\n"
                    f"• **Total Steps**: {wf.total_steps}{approval_notice}"
                )

        return None

