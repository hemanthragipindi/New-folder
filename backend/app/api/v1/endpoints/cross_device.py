"""FastAPI Endpoints for Phase 9 & 10: Hardened Cross-Device Synchronization & Pairing.

Security Controls Enforced:
1. Mandatory HTTP Bearer token authentication on all sync and remote workflow endpoints.
2. Cryptographic token validation via SHA-256 hashed lookups against active paired devices.
3. Strict device identity ownership verification: clients cannot query or mutate data claiming another device ID.
4. Per-device capability and permission gating (e.g., workflows_view, workflows_approve).
5. Loopback isolation for all administrative pairing endpoints (pairing start, pending list, approve, revoke).
6. IP-based sliding window rate limiting on public pairing ceremony endpoints.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from app.api.v1.endpoints.auth import inspect_auth_header
from app.config import get_settings
from app.core.logging import get_logger
from app.core.security import (
    authenticated_sync_limiter,
    authenticated_workflow_limiter,
    enforce_device_rate_limit,
    enforce_loopback_only,
    enforce_rate_limit,
    get_authenticated_device,
    pairing_check_limiter,
    pairing_request_limiter,
    verify_device_ownership,
    LANSecurityManager,
)
from app.models.cross_device import (
    BaseResponse,
    PairedDeviceItem,
    PairingClientRequest,
    PairingClientStatusResponse,
    PairingDecisionRequest,
    PairingStartResponse,
    PendingPairingRequest,
    RemoteWorkflowDecisionRequest,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
)
from app.services.cross_device_sync_service import CrossDeviceSyncService
from app.services.device_pairing_service import DevicePairingService

logger = get_logger("hevika.api.cross_device")
router = APIRouter()


# -----------------------------------------------------------------------------
# 1. Device Pairing Administrative Endpoints (Desktop Loopback or Signed-in Cloud Owner)
# -----------------------------------------------------------------------------

async def resolve_desktop_pairing_actor(
    request: Request,
    authorization: Optional[str] = Header(None),
) -> str:
    """Authorize Windows Desktop pairing controls via signed-in user token or local desktop loopback."""
    auth_state, user_ctx = inspect_auth_header(authorization)
    if auth_state == "invalid":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Desktop session expired or invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user_ctx:
        if user_ctx.get("auth_kind") == "device":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Linked companion devices cannot administer desktop pairing.",
            )
        return str(user_ctx["user_id"])

    settings = get_settings()
    if settings.is_cloud_deployment:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign into your HEVIKA account on Desktop to manage cloud device pairing.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    enforce_loopback_only(request)
    return "primary_user"


@router.post(
    "/pairing/start",
    response_model=BaseResponse[PairingStartResponse],
    summary="Start Pairing Ceremony (Desktop Only)",
)
async def start_pairing_ceremony(
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[PairingStartResponse]:
    """Start a pairing ceremony on Windows desktop, generating single-use PIN and QR token."""
    res = DevicePairingService.start_pairing_session(owner_id=actor_id)
    return BaseResponse(data=res)


@router.get(
    "/pairing/pending",
    response_model=BaseResponse[List[PendingPairingRequest]],
    summary="List Pending Pairing Requests (Desktop Only)",
)
async def list_pending_pairing_requests(
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[List[PendingPairingRequest]]:
    """List pending pairing requests waiting for desktop confirmation."""
    pending = DevicePairingService.get_pending_requests(owner_id=actor_id)
    return BaseResponse(data=pending)


@router.post(
    "/pairing/approve",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Approve or Reject Pairing (Desktop Only)",
)
async def decide_pairing_request(
    decision: PairingDecisionRequest,
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[Dict[str, Any]]:
    """Windows desktop user approves or rejects an incoming pairing request."""
    success, message = DevicePairingService.decide_pairing(
        session_id=decision.session_id,
        approved=decision.approved,
        permissions=decision.permissions,
        owner_id=actor_id,
    )
    if not success:
        code = status.HTTP_403_FORBIDDEN if "Access denied" in message else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=message)
    return BaseResponse(data={"message": message, "approved": decision.approved})


@router.post(
    "/pairing/cancel/{session_id}",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Cancel Active Pairing Ceremony (Desktop Only)",
)
async def cancel_pairing_request(
    session_id: str,
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[Dict[str, Any]]:
    """Cancel an open pending pairing request or QR code on desktop."""
    success, message = DevicePairingService.cancel_pairing_session(session_id=session_id, owner_id=actor_id)
    if not success:
        code = status.HTTP_403_FORBIDDEN if "Access denied" in message else status.HTTP_404_NOT_FOUND
        raise HTTPException(status_code=code, detail=message)
    return BaseResponse(data={"message": message, "session_id": session_id})


@router.get(
    "/pairing/devices",
    response_model=BaseResponse[List[PairedDeviceItem]],
    summary="List Paired Devices (Desktop Only)",
)
async def list_paired_devices(
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[List[PairedDeviceItem]]:
    """List all paired companion devices owned by current desktop account."""
    devices = DevicePairingService.list_paired_devices(owner_id=actor_id)
    return BaseResponse(data=devices)


@router.delete(
    "/pairing/devices/{device_id}",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Revoke Paired Device (Desktop Only)",
)
async def revoke_paired_device(
    device_id: str,
    actor_id: str = Depends(resolve_desktop_pairing_actor),
) -> BaseResponse[Dict[str, Any]]:
    """Revoke a paired device, instantly terminating its access."""
    success = DevicePairingService.revoke_device(device_id, owner_id=actor_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return BaseResponse(data={"message": f"Device {device_id} revoked successfully."})


@router.get(
    "/pairing/device",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Get Current Authenticated Paired Device Info",
)
async def get_current_paired_device_info(
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[Dict[str, Any]]:
    """Verify current paired device token and return linked device metadata & permissions."""
    return BaseResponse(
        data={
            "device_id": auth_device["id"],
            "device_name": auth_device["device_name"],
            "device_type": auth_device["device_type"],
            "status": auth_device["status"],
            "owner_id": auth_device.get("owner_id") or "primary_user",
            "permissions": auth_device.get("permissions", {}),
            "ip_address": auth_device.get("ip_address"),
        }
    )


@router.post(
    "/pairing/rotate_token",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Rotate Device Bearer Token (Authenticated)",
)
async def rotate_paired_device_token(
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[Dict[str, Any]]:
    """Rotate bearer token for the calling authenticated device.
    
    Invalidates previous token hash and delivers a fresh single-use bearer token.
    """
    enforce_device_rate_limit(authenticated_sync_limiter, "rotate_token", max_requests=10, window_seconds=60)(auth_device)
    device_id = auth_device["id"]
    success, message, new_token = DevicePairingService.rotate_device_token(device_id)
    if not success or not new_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return BaseResponse(data={
        "device_id": device_id,
        "auth_token": new_token,
        "message": message,
    })


# -----------------------------------------------------------------------------
# 2. Public Pairing Client Endpoints (Rate-Limited, Strict Validation)
# -----------------------------------------------------------------------------

@router.post(
    "/pairing/request",
    response_model=BaseResponse[PairingClientStatusResponse],
    dependencies=[Depends(enforce_rate_limit(pairing_request_limiter, "pairing_request", max_requests=5, window_seconds=60))],
    summary="Submit Pairing Request from Companion",
)
async def submit_pairing_request(
    request: PairingClientRequest,
    raw_req: Request,
) -> BaseResponse[PairingClientStatusResponse]:
    """Called by mobile when scanning the QR code or manually submitting the PIN.
    
    Protected by IP rate limiting (max 5 requests per 60 seconds) to prevent brute-force attacks.
    """
    client_ip = raw_req.client.host if raw_req.client else "unknown"
    success, message, session_id = DevicePairingService.request_pairing(
        session_code=request.session_code,
        qr_token=request.qr_token,
        device_name=request.device_name,
        device_type=request.device_type,
        device_model=request.device_model,
        os_version=request.os_version,
        public_key=request.public_key,
        metadata=request.metadata,
        ip_address=client_ip,
    )

    if not success or not session_id:
        return BaseResponse(
            success=False,
            error=message,
            data=PairingClientStatusResponse(
                session_id="",
                status="rejected",
                message=message,
            ),
        )

    return BaseResponse(
        success=True,
        data=PairingClientStatusResponse(
            session_id=session_id,
            status="pending_approval",
            message=message,
        ),
    )


@router.get(
    "/pairing/check/{session_id}",
    response_model=BaseResponse[PairingClientStatusResponse],
    dependencies=[Depends(enforce_rate_limit(pairing_check_limiter, "pairing_check", max_requests=60, window_seconds=60))],
    summary="Poll Pairing Status (Single-Use Token Delivery)",
)
async def check_pairing_session_status(session_id: str) -> BaseResponse[PairingClientStatusResponse]:
    """Polled by mobile while awaiting confirmation from Windows desktop.
    
    Once approved, the bearer token is delivered exactly once and purged from session metadata.
    """
    status_resp = DevicePairingService.check_pairing_status(session_id)
    return BaseResponse(data=status_resp)


# -----------------------------------------------------------------------------
# 3. Protected Two-Way Delta Synchronization Endpoints (Bearer Auth Required)
# -----------------------------------------------------------------------------

@router.get(
    "/sync/pull",
    response_model=BaseResponse[SyncPullResponse],
    summary="Pull Incremental Sync Changes (Authenticated)",
)
async def pull_sync_changes(
    since: Optional[str] = Query(None, description="ISO timestamp cursor of last received change"),
    limit: int = Query(100, ge=1, le=500),
    device_id: Optional[str] = Query(None, description="Optional client device ID to verify"),
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[SyncPullResponse]:
    """Retrieve incremental mutations recorded since the specified timestamp cursor.
    
    Requires valid Authorization: Bearer <token>.
    Validates that client cannot pass another device's ID.
    """
    verify_device_ownership(auth_device, device_id)
    enforce_device_rate_limit(authenticated_sync_limiter, "sync_pull", max_requests=120, window_seconds=60)(auth_device)
    effective_device_id = auth_device["id"]
    owner_id = auth_device.get("owner_id") or "primary_user"
    res = CrossDeviceSyncService.pull_changes(
        since_timestamp=since,
        limit=limit,
        device_id=effective_device_id,
        owner_id=owner_id,
    )
    return BaseResponse(data=res)


@router.post(
    "/sync/push",
    response_model=BaseResponse[SyncPushResponse],
    summary="Push Local Offline Mutations (Authenticated)",
)
async def push_sync_changes(
    request: SyncPushRequest,
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[SyncPushResponse]:
    """Apply a batch of offline/local changes pushed from mobile companion.
    
    Requires valid Authorization: Bearer <token>.
    Enforces that request.device_id matches authenticated token identity.
    """
    verify_device_ownership(auth_device, request.device_id)
    enforce_device_rate_limit(authenticated_sync_limiter, "sync_push", max_requests=120, window_seconds=60)(auth_device)
    # Ensure request records carry authenticated device identity and owner scope
    request.device_id = auth_device["id"]
    owner_id = auth_device.get("owner_id") or "primary_user"
    res = CrossDeviceSyncService.push_changes(request, owner_id=owner_id)
    return BaseResponse(data=res)


@router.get(
    "/sync/status",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Check Sync Subsystem Health",
)
async def get_sync_status(
    raw_req: Request,
    authorization: Optional[str] = Header(None),
) -> BaseResponse[Dict[str, Any]]:
    """Retrieve synchronization health, paired device count, and system status.
    
    Callable without token only from loopback/desktop; requires Bearer token from remote LAN callers.
    """
    client_ip = raw_req.client.host if raw_req.client else "unknown"
    if not LANSecurityManager.is_loopback(client_ip):
        # Enforce authentication for remote network queries
        await get_authenticated_device(raw_req, authorization)

    devices = DevicePairingService.list_paired_devices()
    active_devices = [d for d in devices if d.status == "active"]
    lan_enabled = LANSecurityManager.is_lan_access_enabled()

    return BaseResponse(data={
        "status": "online",
        "desktop_node": "Windows 11 Master",
        "paired_devices_count": len(devices),
        "active_devices_count": len(active_devices),
        "lan_access_enabled": lan_enabled,
    })


# -----------------------------------------------------------------------------
# 4. Remote Autonomous Workflow Monitoring & Approvals (Bearer Auth Required)
# -----------------------------------------------------------------------------

@router.get(
    "/sync/workflows",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Fetch Active Workflows for Companion (Authenticated)",
)
async def get_workflows_for_companion(
    limit: int = Query(15, ge=1, le=50),
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[Dict[str, Any]]:
    """Fetch active workflows and pending approvals for mobile display.
    
    Requires workflows_view capability on authenticated device.
    """
    if not auth_device.get("permissions", {}).get("workflows_view", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: This paired device does not have permission to view workflows.",
        )
    enforce_device_rate_limit(authenticated_workflow_limiter, "workflows_view", max_requests=60, window_seconds=60)(auth_device)

    owner_id = auth_device.get("owner_id") or "primary_user"
    data = CrossDeviceSyncService.get_workflows_for_mobile(limit=limit, owner_id=owner_id)
    return BaseResponse(data=data)


@router.post(
    "/sync/workflows/{approval_id}/decision",
    response_model=BaseResponse[Dict[str, Any]],
    summary="Submit Remote Workflow Approval Decision (Authenticated)",
)
async def submit_remote_workflow_decision(
    approval_id: str,
    decision: RemoteWorkflowDecisionRequest,
    auth_device: Dict[str, Any] = Depends(get_authenticated_device),
) -> BaseResponse[Dict[str, Any]]:
    """Submit remote single-use approval or rejection for a sensitive workflow step.
    
    Requires workflows_approve capability and verified device ownership.
    """
    if not auth_device.get("permissions", {}).get("workflows_approve", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: This paired device does not have permission to approve workflows.",
        )

    verify_device_ownership(auth_device, decision.device_id)
    enforce_device_rate_limit(authenticated_workflow_limiter, "workflows_decision", max_requests=30, window_seconds=60)(auth_device)
    decision.device_id = auth_device["id"]

    success, message = CrossDeviceSyncService.remote_workflow_decision(
        device_id=decision.device_id,
        approval_id=approval_id,
        confirmation_token=decision.confirmation_token,
        approved=decision.approved,
        reason=decision.reason,
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return BaseResponse(data={"message": message, "approved": decision.approved})
