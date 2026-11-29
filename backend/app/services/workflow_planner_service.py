"""Intelligent Planning Engine for HEVIKA Autonomous Workflows (Phase 7).

Parses natural-language goals into structured, validated execution plans
composed of small, atomic, tool-backed steps.
Uses Ollama (Llama 3.2) when online with a robust deterministic rule-based
fallback planner, ensuring plans always strictly reference registered tools.
"""

from datetime import datetime, timezone
import json
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.workflow_engine import (
    StepStatusEnum,
    VerificationStatusEnum,
    WorkflowModel,
    WorkflowStatusEnum,
    WorkflowStepModel,
)
from app.services.ollama_service import OllamaService
from app.services.tool_registry_service import ToolRegistryService

logger = get_logger("hevika.services.workflow_planner")


class WorkflowPlanningError(Exception):
    """Exception raised when workflow planning fails or produces invalid steps."""
    pass


class WorkflowPlannerService:
    """Planning engine translating natural language goals into validated workflow plans."""

    @classmethod
    def create_and_plan_workflow(
        cls,
        goal: str,
        title: Optional[str] = None,
        template_id: Optional[str] = None,
        initial_params: Optional[Dict[str, Any]] = None,
        owner_id: str = "primary_user",
    ) -> WorkflowModel:
        """Create a new workflow record and generate its validated execution plan."""
        workflow_id = f"wf_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()

        # Generate a concise title if none provided
        workflow_title = title or cls._generate_title_from_goal(goal)

        # Plan the steps
        steps = cls.plan_steps(goal=goal, template_id=template_id, initial_params=initial_params)

        requires_approval = any(s.is_sensitive for s in steps)
        initial_status = WorkflowStatusEnum.AWAITING_APPROVAL if requires_approval else WorkflowStatusEnum.READY

        conn = get_connection()
        try:
            # 1. Store workflow master record
            plan_json = json.dumps([s.model_dump() if hasattr(s, "model_dump") else s.dict() for s in steps])
            context_json = json.dumps(initial_params or {})

            conn.execute("""
                INSERT INTO workflows (
                    id, owner_id, title, goal, status, plan_json, context_json,
                    total_steps, completed_steps, failed_steps, requires_approval,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?)
            """, (
                workflow_id,
                owner_id,
                workflow_title,
                goal,
                initial_status.value,
                plan_json,
                context_json,
                len(steps),
                1 if requires_approval else 0,
                now,
                now,
            ))

            # 2. Store individual step records
            for s in steps:
                s.workflow_id = workflow_id
                conn.execute("""
                    INSERT INTO workflow_steps (
                        id, workflow_id, step_number, title, description,
                        tool_name, parameters_json, dependencies_json, is_sensitive,
                        status, retry_count, max_retries, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    s.id,
                    workflow_id,
                    s.step_number,
                    s.title,
                    s.description,
                    s.tool_name,
                    json.dumps(s.parameters),
                    json.dumps(s.dependencies),
                    1 if s.is_sensitive else 0,
                    StepStatusEnum.AWAITING_APPROVAL.value if s.is_sensitive else StepStatusEnum.PENDING.value,
                    0,
                    s.max_retries,
                    VerificationStatusEnum.UNVERIFIED.value,
                ))

            conn.commit()

            return WorkflowModel(
                id=workflow_id,
                owner_id=owner_id,
                title=workflow_title,
                goal=goal,
                status=initial_status,
                plan=steps,
                context=initial_params or {},
                total_steps=len(steps),
                completed_steps=0,
                failed_steps=0,
                requires_approval=requires_approval,
                created_at=now,
                updated_at=now,
            )
        finally:
            conn.close()

    @classmethod
    def plan_steps(
        cls,
        goal: str,
        template_id: Optional[str] = None,
        initial_params: Optional[Dict[str, Any]] = None,
    ) -> List[WorkflowStepModel]:
        """Break down a goal into sequential, tool-backed steps with deterministic fallback."""
        # 1. If template is specified, retrieve template structure first
        if template_id:
            template_steps = cls._plan_from_template(template_id, initial_params)
            if template_steps:
                return cls._validate_and_sanitize_steps(template_steps)

        # 2. Try LLM planning if Ollama is available
        llm_steps = cls._try_llm_planning(goal)
        if llm_steps:
            try:
                return cls._validate_and_sanitize_steps(llm_steps)
            except Exception as e:
                logger.warning(f"LLM plan validation failed: {e}. Falling back to deterministic planner.")

        # 3. Deterministic rule-based planner (reliable fallback)
        deterministic_steps = cls._deterministic_plan(goal, initial_params)
        return cls._validate_and_sanitize_steps(deterministic_steps)

    @classmethod
    def _deterministic_plan(cls, goal: str, initial_params: Optional[Dict[str, Any]] = None) -> List[WorkflowStepModel]:
        """Generate structured steps using deterministic semantic heuristics."""
        g_lower = goal.lower()
        steps: List[WorkflowStepModel] = []
        step_num = 1

        # Heuristic 1: System Check & Diagnostic
        if any(w in g_lower for w in ["system", "health", "telemetry", "ram", "cpu", "diagnostic", "hardware"]):
            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title="Read System Telemetry",
                    description="Inspect active CPU, RAM, and disk utilization levels.",
                    tool_name="get_system_telemetry",
                    parameters={},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            step_num += 1

            if any(w in g_lower for w in ["hardware", "drive", "disk capacity", "deep"]):
                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=step_num,
                        title="Query Detailed Hardware Metrics",
                        description="Enumerate logical processors, drive letters, and storage partitions.",
                        tool_name="get_hardware_info",
                        parameters={},
                        dependencies=[step_num - 1],
                        is_sensitive=False,
                    )
                )
                step_num += 1

            if any(w in g_lower for w in ["notify", "alert", "banner", "report"]):
                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=step_num,
                        title="Deliver Toast Notification Summary",
                        description="Send a native Windows desktop banner summarizing system health.",
                        tool_name="send_notification",
                        parameters={"title": "HEVIKA System Health", "message": "System resource audit completed successfully."},
                        dependencies=[1],
                        is_sensitive=False,
                    )
                )
                step_num += 1

        # Heuristic 2: Workspace & Application Launch
        elif any(w in g_lower for w in ["workspace", "prepare workspace", "launch", "open app", "editor", "vs code", "notepad"]):
            app_target = "notepad"
            if "calc" in g_lower:
                app_target = "calculator"
            elif "chrome" in g_lower or "browser" in g_lower:
                app_target = "chrome"
            elif "code" in g_lower or "vs code" in g_lower:
                app_target = "code"

            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title=f"Launch Application: {app_target.title()}",
                    description=f"Safely launch approved application '{app_target}'.",
                    tool_name="launch_app",
                    parameters={"app_name": app_target},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            step_num += 1

            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title="Verify Workspace Memory Availability",
                    description="Inspect active RAM to ensure sufficient resources for development.",
                    tool_name="get_system_telemetry",
                    parameters={},
                    dependencies=[step_num - 1],
                    is_sensitive=False,
                )
            )
            step_num += 1

            if "folder" in g_lower or "directory" in g_lower:
                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=step_num,
                        title="Create Workspace Subfolder",
                        description="Create an organized workspace subfolder inside Documents.",
                        tool_name="create_folder",
                        parameters={"folder_name": "Project_Workspace", "parent_directory": "documents"},
                        dependencies=[],
                        is_sensitive=True,
                    )
                )
                step_num += 1

        # Heuristic 3: File Search & Large File Triage
        elif any(w in g_lower for w in ["find files", "search files", "downloads", "documents", "large files", "pdf"]):
            target_dir = "downloads" if "download" in g_lower else "documents"
            exts = [".pdf"] if "pdf" in g_lower else None
            min_size = 100 if "large" in g_lower else None

            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title=f"Search Approved {target_dir.title()} Directory",
                    description=f"Scan approved '{target_dir}' folder for matching documents.",
                    tool_name="search_files",
                    parameters={"directory": target_dir, "extensions": exts, "min_size_mb": min_size},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            step_num += 1

            if "task" in g_lower or "report" in g_lower:
                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=step_num,
                        title="Record File Review Task",
                        description="Create a task item to review discovered documents.",
                        tool_name="create_task",
                        parameters={"title": "Review Large Discovered Files", "priority": "medium"},
                        dependencies=[step_num - 1],
                        is_sensitive=False,
                    )
                )
                step_num += 1

        # Heuristic 4: Calendar & Daily Briefing
        elif any(w in g_lower for w in ["agenda", "schedule", "calendar", "meeting", "briefing"]):
            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title="Retrieve Today's Calendar Agenda",
                    description="Query scheduled events and meetings for today.",
                    tool_name="retrieve_calendar",
                    parameters={"today_only": True},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            step_num += 1

            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=step_num,
                    title="Retrieve Pending Tasks",
                    description="Inspect active user tasks with deadlines.",
                    tool_name="retrieve_tasks",
                    parameters={"status": "pending"},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            step_num += 1

            if "notify" in g_lower or "remind" in g_lower:
                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=step_num,
                        title="Dispatch Daily Agenda Notification",
                        description="Send an alert banner summarizing the daily schedule.",
                        tool_name="send_notification",
                        parameters={"title": "HEVIKA Morning Briefing", "message": "Agenda and task list compiled."},
                        dependencies=[1, 2],
                        is_sensitive=False,
                    )
                )
                step_num += 1

        # Fallback default: Multi-step investigation & memory query
        if not steps:
            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=1,
                    title="Retrieve Relevant Personal Context",
                    description="Look up matching user facts or instructions in local memory.",
                    tool_name="retrieve_memories",
                    parameters={"query": goal, "limit": 3},
                    dependencies=[],
                    is_sensitive=False,
                )
            )
            steps.append(
                WorkflowStepModel(
                    id=f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id="",
                    step_number=2,
                    title="Record Workflow Goal as Task",
                    description="Ensure the user's objective is tracked as an active task item.",
                    tool_name="create_task",
                    parameters={"title": cls._generate_title_from_goal(goal), "priority": "medium"},
                    dependencies=[1],
                    is_sensitive=False,
                )
            )

        return steps

    @classmethod
    def list_templates(cls) -> List[Any]:
        """Retrieve all pre-seeded and custom workflow templates."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workflow_templates ORDER BY created_at ASC")
            rows = cur.fetchall()
            from app.models.workflow_engine import WorkflowTemplateItem
            return [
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
                for r in rows
            ]
        finally:
            conn.close()

    @classmethod
    def instantiate_template(cls, template_id: str, custom_params: Optional[Dict[str, Any]] = None) -> WorkflowModel:
        """Instantiate a workflow from a designated template."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, title, goal_template, default_params_json FROM workflow_templates WHERE id = ?", (template_id,))
            row = cur.fetchone()
            if not row:
                raise WorkflowPlanningError(f"Workflow template '{template_id}' not found.")
            title = row[1]
            goal_template = row[2]
            default_params = json.loads(row[3]) if row[3] else {}
            merged_params = {**default_params, **(custom_params or {})}
            return cls.create_and_plan_workflow(
                goal=goal_template,
                title=title,
                template_id=template_id,
                initial_params=merged_params,
            )
        finally:
            conn.close()

    @classmethod
    def _plan_from_template(cls, template_id: str, params: Optional[Dict[str, Any]]) -> Optional[List[WorkflowStepModel]]:
        """Instantiate structured steps directly from a registered workflow template."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, goal_template, default_params_json FROM workflow_templates WHERE id = ?", (template_id,))
            row = cur.fetchone()
            if not row:
                return None

            goal_template = row[1]
            default_params = json.loads(row[2]) if row[2] else {}
            merged_params = {**default_params, **(params or {})}

            # Use deterministic planner on the template goal
            return cls._deterministic_plan(goal_template, merged_params)
        finally:
            conn.close()

    @classmethod
    def _try_llm_planning(cls, goal: str) -> Optional[List[WorkflowStepModel]]:
        """Prompt Ollama to formulate a structured JSON step plan."""
        tools = ToolRegistryService.list_tools()
        tools_summary = "\n".join([f"- {t.name}: {t.description} (Category: {t.category.value})" for t in tools])

        prompt = (
            f"You are the autonomous planning engine for HEVIKA AI Windows Assistant.\n"
            f"User Goal: \"{goal}\"\n\n"
            f"Available Tools:\n{tools_summary}\n\n"
            f"Respond ONLY with a valid JSON array of 1 to 5 steps. Each item must have:\n"
            f"- \"step_number\": integer (1-based)\n"
            f"- \"title\": concise step title\n"
            f"- \"description\": one sentence description\n"
            f"- \"tool_name\": exact name from the available tools list\n"
            f"- \"parameters\": dictionary of input arguments\n"
            f"- \"dependencies\": list of prior step_numbers this step depends on\n"
            f"- \"is_sensitive\": boolean (true only for file creation/deletion or process closure)\n\n"
            f"JSON format example:\n"
            f"[{{\"step_number\": 1, \"title\": \"Check Telemetry\", \"description\": \"Inspect CPU/RAM\", \"tool_name\": \"get_system_telemetry\", \"parameters\": {{}}, \"dependencies\": [], \"is_sensitive\": false}}]\n"
        )

        try:
            # Short timeout so we do not block if Ollama is not running
            res = OllamaService.generate_response(prompt=prompt, stream=False)
            if not res or not res.get("response"):
                return None

            raw_text = res["response"].strip()
            # Extract JSON block
            json_match = re.search(r"\[\s*\{.*\}\s*\]", raw_text, re.DOTALL)
            if not json_match:
                return None

            parsed = json.loads(json_match.group(0))
            if not isinstance(parsed, list) or len(parsed) == 0:
                return None

            steps: List[WorkflowStepModel] = []
            for item in parsed:
                tool_name = item.get("tool_name")
                if not ToolRegistryService.get_tool(tool_name):
                    continue

                steps.append(
                    WorkflowStepModel(
                        id=f"step_{uuid.uuid4().hex[:8]}",
                        workflow_id="",
                        step_number=int(item.get("step_number", len(steps) + 1)),
                        title=str(item.get("title", f"Step {len(steps) + 1}")),
                        description=item.get("description"),
                        tool_name=tool_name,
                        parameters=item.get("parameters", {}),
                        dependencies=item.get("dependencies", []),
                        is_sensitive=bool(item.get("is_sensitive", False)),
                    )
                )

            return steps if len(steps) > 0 else None
        except Exception as e:
            logger.debug(f"Ollama planning skipped or failed: {e}")
            return None

    @classmethod
    def _validate_and_sanitize_steps(cls, steps: List[WorkflowStepModel]) -> List[WorkflowStepModel]:
        """Verify that all steps reference allowed tools, enforce approval sensitivity, and fix dependencies."""
        if not steps:
            raise WorkflowPlanningError("Plan must contain at least one step.")

        validated: List[WorkflowStepModel] = []
        registered_tools = {t.name: t for t in ToolRegistryService.list_tools()}

        # Inherently sensitive tools that must ALWAYS require explicit approval regardless of LLM output
        INHERENTLY_SENSITIVE_TOOLS = {"close_app", "create_folder"}

        for idx, step in enumerate(steps, start=1):
            if step.tool_name not in registered_tools:
                raise WorkflowPlanningError(f"Step {step.step_number} specifies unknown or unauthorized tool '{step.tool_name}'.")

            tool_def = registered_tools[step.tool_name]

            # Enforce mandatory sensitivity: user/LLM prompt injection cannot bypass sensitive status
            is_sensitive = (
                step.is_sensitive
                or tool_def.is_sensitive
                or tool_def.confirmation_policy == "explicit_user_confirmation"
                or step.tool_name in INHERENTLY_SENSITIVE_TOOLS
            )

            # Re-normalize step number and dependencies
            valid_deps = [d for d in step.dependencies if 1 <= d < idx]

            validated.append(
                WorkflowStepModel(
                    id=step.id or f"step_{uuid.uuid4().hex[:8]}",
                    workflow_id=step.workflow_id,
                    step_number=idx,
                    title=step.title or f"Step {idx}: {tool_def.display_name}",
                    description=step.description or tool_def.description,
                    tool_name=step.tool_name,
                    parameters=step.parameters or {},
                    dependencies=valid_deps,
                    is_sensitive=is_sensitive,
                    status=StepStatusEnum.PENDING,
                    retry_count=0,
                    max_retries=step.max_retries or 2,
                    verification_status=VerificationStatusEnum.UNVERIFIED,
                )
            )

        return validated

    @classmethod
    def _generate_title_from_goal(cls, goal: str) -> str:
        """Derive a clean 3-7 word title from the user's natural language goal."""
        cleaned = re.sub(r"^(please|hey hevika|hevika|could you|can you|i want to)\s+", "", goal, flags=re.I).strip()
        words = cleaned.split()
        if len(words) <= 6:
            return cleaned.title()
        return " ".join(words[:6]).title() + "..."
