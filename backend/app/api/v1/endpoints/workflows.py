"""FastAPI REST Endpoints for HEVIKA Autonomous Workflows (Phase 7)."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.logging import get_logger
from app.core.security import enforce_loopback_only
from app.models.workflow_engine import (
    BaseResponse,
    ToolDefinitionModel,
    WorkflowApprovalDecisionRequest,
    WorkflowApprovalItem,
    WorkflowCreateRequest,
    WorkflowModel,
    WorkflowOverviewSummary,
    WorkflowScheduleCreateRequest,
    WorkflowScheduleItem,
    WorkflowTemplateItem,
)
from app.services.agent_orchestrator_service import AgentOrchestratorService
from app.services.tool_registry_service import ToolRegistryService
from app.services.workflow_approval_service import WorkflowApprovalService
from app.services.workflow_planner_service import WorkflowPlannerService
from app.services.workflow_scheduler_service import WorkflowSchedulerService

logger = get_logger("hevika.api.workflows")
router = APIRouter(dependencies=[Depends(enforce_loopback_only)])


# ----------------------------------------------------------------------
# 1. Overview & Tool Discovery
# ----------------------------------------------------------------------

@router.get("/workflows/overview", response_model=BaseResponse[WorkflowOverviewSummary])
async def get_workflows_overview() -> BaseResponse[WorkflowOverviewSummary]:
    """Retrieve high-level overview metrics, recent workflows, and pending approvals."""
    summary = AgentOrchestratorService.get_overview()
    return BaseResponse(data=summary)


@router.get("/workflows/tools", response_model=BaseResponse[List[ToolDefinitionModel]])
@router.get("/workflows/tools/list", response_model=BaseResponse[List[ToolDefinitionModel]])
async def list_available_tools() -> BaseResponse[List[ToolDefinitionModel]]:
    """List all approved and registered tools with parameter schemas and confirmation policies."""
    tools = ToolRegistryService.list_tools()
    return BaseResponse(data=tools)


@router.get("/workflows/templates", response_model=BaseResponse[List[WorkflowTemplateItem]])
@router.get("/workflows/templates/list", response_model=BaseResponse[List[WorkflowTemplateItem]])
async def list_workflow_templates() -> BaseResponse[List[WorkflowTemplateItem]]:
    """List all registered and built-in workflow templates."""
    overview = AgentOrchestratorService.get_overview()
    return BaseResponse(data=overview.templates)


# ----------------------------------------------------------------------
# 2. Workflow Lifecycle & Execution
# ----------------------------------------------------------------------

@router.get("/workflows", response_model=BaseResponse[List[WorkflowModel]])
async def list_workflows(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
) -> BaseResponse[List[WorkflowModel]]:
    """List workflows with optional status filtering."""
    wfs = AgentOrchestratorService.list_workflows(status=status_filter, limit=limit)
    return BaseResponse(data=wfs)


@router.post("/workflows", response_model=BaseResponse[WorkflowModel], status_code=status.HTTP_201_CREATED)
@router.post("/workflows/create", response_model=BaseResponse[WorkflowModel], status_code=status.HTTP_201_CREATED)
async def create_workflow(req: WorkflowCreateRequest) -> BaseResponse[WorkflowModel]:
    """Create a new autonomous workflow plan from a natural-language goal."""
    wf = WorkflowPlannerService.create_and_plan_workflow(
        goal=req.goal,
        title=req.title,
        template_id=req.template_id,
        initial_params=req.parameters,
    )
    if req.auto_start and not wf.requires_approval:
        wf = AgentOrchestratorService.run_workflow(wf.id)
    return BaseResponse(message="Workflow plan created successfully", data=wf)


@router.get("/workflows/{workflow_id}", response_model=BaseResponse[WorkflowModel])
async def get_workflow(workflow_id: str) -> BaseResponse[WorkflowModel]:
    """Retrieve detailed state and execution steps for a specific workflow."""
    wf = AgentOrchestratorService.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    return BaseResponse(data=wf)


@router.post("/workflows/{workflow_id}/run", response_model=BaseResponse[WorkflowModel])
async def run_workflow(workflow_id: str) -> BaseResponse[WorkflowModel]:
    """Start or resume execution of a workflow."""
    try:
        wf = AgentOrchestratorService.run_workflow(workflow_id)
        return BaseResponse(message="Workflow execution progressed", data=wf)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/workflows/{workflow_id}/pause", response_model=BaseResponse[WorkflowModel])
async def pause_workflow(workflow_id: str) -> BaseResponse[WorkflowModel]:
    """Pause execution of a running workflow."""
    wf = AgentOrchestratorService.pause_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    return BaseResponse(message="Workflow paused", data=wf)


@router.post("/workflows/{workflow_id}/cancel", response_model=BaseResponse[WorkflowModel])
async def cancel_workflow(workflow_id: str, reason: str = Query("User cancelled")) -> BaseResponse[WorkflowModel]:
    """Cancel a workflow and all its pending steps."""
    wf = AgentOrchestratorService.cancel_workflow(workflow_id, reason=reason)
    if not wf:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    return BaseResponse(message="Workflow cancelled", data=wf)


# ----------------------------------------------------------------------
# 3. Human Approval & Safety
# ----------------------------------------------------------------------

@router.get("/workflows/approvals/pending", response_model=BaseResponse[List[WorkflowApprovalItem]])
async def list_pending_approvals(workflow_id: Optional[str] = Query(None)) -> BaseResponse[List[WorkflowApprovalItem]]:
    """List pending actions awaiting explicit user approval."""
    approvals = WorkflowApprovalService.list_pending_approvals(workflow_id=workflow_id)
    return BaseResponse(data=approvals)


@router.post("/workflows/approvals/decide", response_model=BaseResponse[WorkflowApprovalItem])
async def decide_approval(req: WorkflowApprovalDecisionRequest) -> BaseResponse[WorkflowApprovalItem]:
    """Submit explicit user decision (approve/reject/cancel) on a confirmation token."""
    ok, msg, item = WorkflowApprovalService.decide_approval(
        token=req.confirmation_token,
        decision=req.decision,
        decided_by="user",
        reason=req.reason,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    # If approved, automatically trigger resumption of the workflow
    if item and item.status.value == "approved":
        try:
            AgentOrchestratorService.run_workflow(item.workflow_id)
        except Exception as e:
            logger.warning(f"Resumption error after approval: {e}")

    return BaseResponse(message=msg, data=item)


# ----------------------------------------------------------------------
# 4. Scheduling & Recurring Workflows
# ----------------------------------------------------------------------

@router.get("/workflows/schedules/list", response_model=BaseResponse[List[WorkflowScheduleItem]])
async def list_schedules() -> BaseResponse[List[WorkflowScheduleItem]]:
    """List scheduled and recurring workflows."""
    schedules = WorkflowSchedulerService.list_schedules()
    return BaseResponse(data=schedules)


@router.post("/workflows/schedules/create", response_model=BaseResponse[WorkflowScheduleItem], status_code=status.HTTP_201_CREATED)
async def create_schedule(req: WorkflowScheduleCreateRequest) -> BaseResponse[WorkflowScheduleItem]:
    """Create a new recurring or one-time workflow schedule."""
    sch = WorkflowSchedulerService.create_schedule(req)
    return BaseResponse(message="Schedule created successfully", data=sch)


@router.post("/workflows/schedules/{schedule_id}/toggle", response_model=BaseResponse[WorkflowScheduleItem])
async def toggle_schedule(schedule_id: str, is_active: Optional[bool] = Query(None)) -> BaseResponse[WorkflowScheduleItem]:
    """Toggle a schedule active status."""
    sch = WorkflowSchedulerService.toggle_schedule(schedule_id, is_active=is_active)
    if not sch:
        raise HTTPException(status_code=404, detail=f"Schedule '{schedule_id}' not found.")
    return BaseResponse(message="Schedule status updated", data=sch)


@router.delete("/workflows/schedules/{schedule_id}", response_model=BaseResponse[bool])
async def delete_schedule(schedule_id: str) -> BaseResponse[bool]:
    """Delete a schedule."""
    deleted = WorkflowSchedulerService.delete_schedule(schedule_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Schedule '{schedule_id}' not found.")
    return BaseResponse(message="Schedule deleted", data=True)


@router.post("/workflows/schedules/check-due", response_model=BaseResponse[List[Dict[str, Any]]])
async def dispatch_due_schedules() -> BaseResponse[List[Dict[str, Any]]]:
    """Check and dispatch any due scheduled workflows."""
    dispatched = WorkflowSchedulerService.check_and_dispatch_due_schedules()
    return BaseResponse(message=f"Dispatched {len(dispatched)} due schedules", data=dispatched)
