"""Info endpoint providing HEVIKA AI metadata and system status."""

from fastapi import APIRouter
from app.models.responses import SystemInfoResponse
from app.services.system_service import SystemService

router = APIRouter()


@router.get(
    "/info",
    response_model=SystemInfoResponse,
    summary="Get HEVIKA AI System & Capability Information",
    description="Returns product identity, version, environment, enabled features, and architectural preview.",
)
async def get_system_info() -> SystemInfoResponse:
    """Retrieve runtime information and capabilities for HEVIKA AI."""
    return SystemService.get_system_info()
