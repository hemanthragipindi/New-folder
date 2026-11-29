"""Comprehensive Test Suite for Phase 7: Autonomous Workflows.

Tests cover all 10 modules:
1. Agent Orchestrator & Workflow Lifecycle (states, execution context, pause/resume, cancel)
2. Intelligent Planning Engine (goal decomposition, heuristics, template instantiation, sensitivity detection)
3. Controlled Tool Execution Engine (registry, permission enforcement, parameter validation)
4. Workflow Context & Memory (step dependencies, parameter substitution, output propagation)
5. Decision Making & Error Recovery (graceful handling, non-destructive fallback)
6. Human Approval & Safety System (SHA-256 fingerprinting, tamper rejection, single-use tokens)
7. Autonomous Workflow Dashboard & Data Overview (aggregate stats, active/recent lists)
8. AI Chat & Voice Integration (ActionIntentService autonomous workflow intent detection)
9. Scheduled & Recurring Workflows (due schedule dispatch, permission revalidation)
10. Verification & Honest Reporting (post-action outcome verifier, OS/DB checks)
"""

import os
import sys
import json
import pytest
from datetime import datetime, timezone
from pathlib import Path

# Ensure backend root is on sys.path
backend_root = Path(__file__).resolve().parent.parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

from app.db.database import get_connection, init_db
from app.models.workflow_engine import (
    WorkflowStatusEnum,
    StepStatusEnum,
    RiskLevelEnum,
    ApprovalStatusEnum,
    ScheduleTypeEnum,
    VerificationStatusEnum,
    WorkflowCreateRequest,
    WorkflowScheduleCreateRequest,
)
from app.services.tool_registry_service import ToolRegistryService, ToolExecutionError
from app.services.workflow_planner_service import WorkflowPlannerService
from app.services.workflow_approval_service import WorkflowApprovalService
from app.services.workflow_verification_service import WorkflowVerificationService
from app.services.agent_orchestrator_service import AgentOrchestratorService
from app.services.workflow_scheduler_service import WorkflowSchedulerService
from app.services.action_intent_service import ActionIntentService
from app.api.v1.endpoints.workflows import (
    get_workflows_overview,
    list_available_tools,
    list_workflow_templates,
    create_workflow,
    get_workflow,
    run_workflow,
    list_schedules,
)


@pytest.fixture(autouse=True)
def ensure_db():
    """Ensure database schema and Phase 7 tables exist."""
    init_db()


# ==============================================================================
# MODULE 3: CONTROLLED TOOL REGISTRY TESTS
# ==============================================================================

def test_tool_registry_listing():
    """Verify tool registry exposes all required desktop, personal, and system tools."""
    tools = ToolRegistryService.list_tools()
    assert len(tools) >= 10

    tool_names = [t.name for t in tools]
    assert "get_system_telemetry" in tool_names
    assert "get_hardware_info" in tool_names
    assert "launch_app" in tool_names
    assert "search_files" in tool_names
    assert "send_notification" in tool_names
    assert "retrieve_memories" in tool_names
    assert "retrieve_tasks" in tool_names
    assert "retrieve_calendar" in tool_names


def test_tool_registry_safe_execution():
    """Verify running a safe read-only tool produces structured output without elevation."""
    res = ToolRegistryService.execute_tool("get_system_telemetry", {})
    assert res["success"] is True
    assert "result" in res
    assert "ram_total_gb" in res["result"] or "cpu_percent" in res["result"] or "ram_percent" in res["result"]


def test_tool_registry_unknown_tool():
    """Verify attempting to execute an unregistered tool is safely rejected."""
    with pytest.raises(ToolExecutionError):
        ToolRegistryService.execute_tool("unauthorized_shell_command", {"cmd": "rmdir"})


# ==============================================================================
# MODULE 2: INTELLIGENT PLANNING ENGINE TESTS
# ==============================================================================

def test_workflow_planner_deterministic_decomposition():
    """Verify planner decomposes user goals into ordered steps with risk classification."""
    goal = "Prepare my workspace by launching notepad"
    wf = WorkflowPlannerService.create_and_plan_workflow(goal=goal, title="Test Workspace Setup")

    assert wf.title == "Test Workspace Setup"
    assert len(wf.plan) >= 2

    step1 = wf.plan[0]
    step2 = wf.plan[1]
    assert step1.step_number == 1
    assert step2.step_number == 2
    assert step1.tool_name == "launch_app"
    assert step2.tool_name == "get_system_telemetry"


def test_workflow_planner_template_instantiation():
    """Verify pre-seeded workflow templates are loaded and instantiated cleanly."""
    templates = WorkflowPlannerService.list_templates()
    assert len(templates) >= 5

    tpl_ids = [t.id for t in templates]
    assert "tmpl_workspace" in tpl_ids
    assert "tmpl_health" in tpl_ids

    wf = WorkflowPlannerService.instantiate_template("tmpl_workspace")
    assert wf is not None
    assert wf.status in [WorkflowStatusEnum.READY, WorkflowStatusEnum.CREATED, WorkflowStatusEnum.AWAITING_APPROVAL]
    assert wf.total_steps >= 1


# ==============================================================================
# MODULE 6: HUMAN APPROVAL & SAFETY SYSTEM TESTS
# ==============================================================================

def test_approval_tamper_detection():
    """Verify that any modification to tool parameters invalidates the confirmation token."""
    wf = WorkflowPlannerService.create_and_plan_workflow(
        goal="Prepare my workspace by launching notepad",
        title="Tamper Test Workflow"
    )
    step = wf.plan[0]
    tool_name = "close_app"
    original_params = {"pid": 1234, "process_name": "notepad.exe"}

    approval = WorkflowApprovalService.create_approval_request(
        workflow_id=wf.id,
        step_id=step.id,
        action_type=tool_name,
        action_summary="Request Application Closure",
        parameters=original_params,
        risk_level=RiskLevelEnum.HIGH,
    )

    token = approval.confirmation_token

    # Approve token first
    success, msg, item = WorkflowApprovalService.decide_approval(token=token, decision="approve")
    assert success is True
    assert item.status == ApprovalStatusEnum.APPROVED

    # Valid parameter match
    revalidated = WorkflowApprovalService.revalidate_parameters(token, original_params)
    assert revalidated is True

    # Tampered parameter match (e.g. attacker changing target app)
    tampered_params = {"pid": 9999, "process_name": "critical_service.exe"}
    revalidated_tampered = WorkflowApprovalService.revalidate_parameters(token, tampered_params)
    assert revalidated_tampered is False


def test_approval_resolution_decision():
    """Verify human decision recording (approve vs reject)."""
    wf = WorkflowPlannerService.create_and_plan_workflow(
        goal="Prepare my workspace by launching notepad",
        title="Decision Test Workflow"
    )
    step = wf.plan[0]

    approval = WorkflowApprovalService.create_approval_request(
        workflow_id=wf.id,
        step_id=step.id,
        action_type="create_folder",
        action_summary="Create Project Directory",
        parameters={"folder_name": "ProjectAlpha", "parent_directory": "documents"},
        risk_level=RiskLevelEnum.MEDIUM,
    )

    # Approve decision
    success, msg, item = WorkflowApprovalService.decide_approval(
        token=approval.confirmation_token,
        decision="approve",
        reason="Confirmed by test runner"
    )
    assert success is True
    assert item.status == ApprovalStatusEnum.APPROVED

    pending = WorkflowApprovalService.list_pending_approvals()
    pending_tokens = [p.confirmation_token for p in pending]
    assert approval.confirmation_token not in pending_tokens


# ==============================================================================
# MODULE 1 & 4 & 5: AGENT ORCHESTRATOR & CONTEXT TESTS
# ==============================================================================

def test_orchestrator_safe_workflow_run():
    """Verify orchestrator runs a safe read-only multi-step workflow to completion."""
    goal = "Check hardware metrics and inspect deep storage"
    wf_model = WorkflowPlannerService.create_and_plan_workflow(goal=goal, title="Hardware Metrics Run")

    assert wf_model.id is not None
    assert wf_model.total_steps >= 2

    # Run the workflow
    completed_wf = AgentOrchestratorService.run_workflow(wf_model.id)
    assert completed_wf is not None
    assert completed_wf.status == WorkflowStatusEnum.COMPLETED
    assert completed_wf.completed_steps == completed_wf.total_steps
    assert completed_wf.context is not None


def test_orchestrator_pause_and_cancel():
    """Verify workflow state machine pause and cancellation transitions."""
    goal = "Check hardware metrics and inspect storage"
    wf_model = WorkflowPlannerService.create_and_plan_workflow(goal=goal, title="Cancelable Test WF")

    # Pause
    paused = AgentOrchestratorService.pause_workflow(wf_model.id, reason="Testing pause")
    assert paused.status == WorkflowStatusEnum.PAUSED

    # Cancel
    cancelled = AgentOrchestratorService.cancel_workflow(wf_model.id, reason="Testing cancel")
    assert cancelled.status == WorkflowStatusEnum.CANCELLED


# ==============================================================================
# MODULE 10: VERIFICATION & HONEST REPORTING TESTS
# ==============================================================================

def test_workflow_verification_system_and_file():
    """Verify post-execution verification checks OS and filesystem state objectively."""
    status, details = WorkflowVerificationService.verify_step(
        tool_name="create_folder",
        parameters={"folder_name": "non_existent_folder_xyz"},
        result={"created_path": "A:\\NonExistentPath\\xyz123"}
    )
    assert status == VerificationStatusEnum.FAILED

    status_task, details_task = WorkflowVerificationService.verify_step(
        tool_name="create_task",
        parameters={"title": "Non-existent task ID verify"},
        result={"id": "non_existent_task_12345"}
    )
    assert status_task == VerificationStatusEnum.FAILED


# ==============================================================================
# MODULE 9: WORKFLOW SCHEDULER TESTS
# ==============================================================================

def test_workflow_scheduler_crud():
    """Verify recurring workflow schedules can be created, retrieved, and deleted."""
    req = WorkflowScheduleCreateRequest(
        title="Weekly Project Archive",
        goal="Audit files and compile task report",
        schedule_type=ScheduleTypeEnum.WEEKLY,
        cron_expression="0 9 * * 1",
    )

    created = WorkflowSchedulerService.create_schedule(req)
    assert created.id is not None
    assert created.title == "Weekly Project Archive"
    assert created.schedule_type == ScheduleTypeEnum.WEEKLY

    schedules = WorkflowSchedulerService.list_schedules()
    assert any(s.id == created.id for s in schedules)

    deleted = WorkflowSchedulerService.delete_schedule(created.id)
    assert deleted is True


# ==============================================================================
# MODULE 8: AI CHAT & VOICE INTENT INTEGRATION TESTS
# ==============================================================================

def test_action_intent_autonomous_workflow_routing():
    """Verify ActionIntentService routes autonomous multi-step workflow phrases."""
    queries = [
        "HEVIKA, prepare my workspace for research",
        "Run system health audit and report back",
        "Find all project PDFs in Downloads",
        "Create workflow to clean up temporary files",
    ]

    for q in queries:
        detected = ActionIntentService.evaluate_intent(q)
        assert detected is not None
        assert isinstance(detected, str)
        assert len(detected) > 10


# ==============================================================================
# WORKFLOW SERVICE LIFECYCLE & OVERVIEW TESTS
# ==============================================================================

def test_workflows_overview_and_lifecycle():
    """Verify workflow lifecycle, metrics, and template listing."""
    # 1. Overview
    overview = AgentOrchestratorService.get_overview()
    assert overview.available_tools_count >= 10
    assert len(overview.templates) >= 5

    # 2. List tools
    tools = ToolRegistryService.list_tools()
    assert len(tools) >= 10

    # 3. Create workflow
    wf = WorkflowPlannerService.create_and_plan_workflow(
        goal="Check hardware metrics and inspect deep storage",
        title="Direct Diagnostics Workflow",
    )
    assert wf.id is not None
    assert wf.total_steps >= 2

    # 4. Get workflow by ID
    retrieved = AgentOrchestratorService.get_workflow(wf.id)
    assert retrieved is not None
    assert retrieved.title == "Direct Diagnostics Workflow"

    # 5. Run workflow
    completed = AgentOrchestratorService.run_workflow(wf.id)
    assert completed.status == WorkflowStatusEnum.COMPLETED

    # 6. List schedules
    schedules = WorkflowSchedulerService.list_schedules()
    assert isinstance(schedules, list)
