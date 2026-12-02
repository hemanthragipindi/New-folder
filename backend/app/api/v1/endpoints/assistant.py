"""Assistant interaction endpoints controlling the floating voice interface."""

from fastapi import APIRouter, Depends, status
from app.core.security import enforce_loopback_only
from app.models.assistant import AssistantStateUpdateRequest, AssistantStatus
from app.services.assistant_service import AssistantService

router = APIRouter(dependencies=[Depends(enforce_loopback_only)])


@router.get(
    "/assistant/state",
    response_model=AssistantStatus,
    summary="Get Current Floating Assistant State",
    description="Returns current orb state (idle, listening, thinking, speaking) and overlay visibility.",
)
async def get_assistant_state() -> AssistantStatus:
    return AssistantService.get_status()


@router.post(
    "/assistant/state",
    response_model=AssistantStatus,
    summary="Update Assistant State",
    description="Updates orb state, transcript, or overlay visibility.",
)
async def update_assistant_state(update: AssistantStateUpdateRequest) -> AssistantStatus:
    return AssistantService.update_status(update)


@router.post(
    "/assistant/wake",
    response_model=AssistantStatus,
    status_code=status.HTTP_200_OK,
    summary="Trigger Wake Word Activation",
    description="Simulates wake word activation ('Hey HEVIKA'), moving assistant into listening state.",
)
async def trigger_wake() -> AssistantStatus:
    return AssistantService.trigger_wake_word()


@router.post(
    "/assistant/dismiss",
    response_model=AssistantStatus,
    status_code=status.HTTP_200_OK,
    summary="Dismiss Assistant to Idle",
    description="Returns floating assistant to minimal idle standby mode.",
)
async def dismiss_assistant() -> AssistantStatus:
    return AssistantService.dismiss_to_idle()
