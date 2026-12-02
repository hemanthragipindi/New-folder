"""Account Authentication, Sessions, and Owned Device Management Endpoints."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.security import LANSecurityManager, RateLimiter, enforce_rate_limit, get_client_ip
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Account & Devices"])

auth_limiter = RateLimiter()


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str = Field(..., min_length=1, max_length=80)
    access_code: Optional[str] = Field(default=None, max_length=64)
    registration_code: Optional[str] = Field(default=None, max_length=64)
    device_name: str = Field(default="HEVIKA Client", max_length=64)
    device_type: str = Field(default="windows", max_length=24)
    platform: Optional[str] = Field(default=None, max_length=64)
    app_version: Optional[str] = Field(default="0.4.0", max_length=24)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)
    device_id: Optional[str] = Field(default=None, max_length=64)
    device_name: str = Field(default="HEVIKA Client", max_length=64)
    device_type: str = Field(default="windows", max_length=24)
    platform: Optional[str] = Field(default=None, max_length=64)
    app_version: Optional[str] = Field(default="0.4.0", max_length=24)


class DeviceRegisterRequest(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=64)
    device_type: str = Field(default="windows", max_length=24)
    platform: Optional[str] = Field(default=None, max_length=64)
    app_version: Optional[str] = Field(default="0.4.0", max_length=24)


def _extract_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


async def get_optional_authenticated_user(
    authorization: Optional[str] = Header(None),
) -> Optional[Dict[str, Any]]:
    """Return authenticated user context if a valid user session Bearer token is supplied."""
    raw = _extract_bearer(authorization)
    if not raw or not raw.startswith("hevika_usr_"):
        return None
    return AuthService.authenticate_session(raw)


def inspect_auth_header(authorization: Optional[str]) -> tuple[str, Optional[Dict[str, Any]]]:
    """Classify Authorization header into ('anonymous'|'authenticated'|'invalid', user_ctx)."""
    raw = _extract_bearer(authorization)
    if not raw:
        return "anonymous", None
    if raw.startswith("hevika_usr_"):
        user_ctx = AuthService.authenticate_session(raw)
        if not user_ctx:
            return "invalid", None
        return "authenticated", {**user_ctx, "auth_kind": "user"}
    if raw.startswith("hvk_dev_"):
        from app.services.device_pairing_service import DevicePairingService
        dev = DevicePairingService.authenticate_device(raw)
        if not dev:
            return "invalid", None
        return "authenticated", {
            "user_id": dev.get("owner_id") or "primary_user",
            "device_id": dev["id"],
            "permissions": dev.get("permissions", {}),
            "auth_kind": "device",
        }
    return "invalid", None


async def get_optional_valid_or_401_user(
    authorization: Optional[str] = Header(None),
) -> Optional[Dict[str, Any]]:
    """Allow anonymous requests without Authorization header, but reject explicitly invalid/expired tokens with 401."""
    auth_state, user_ctx = inspect_auth_header(authorization)
    if auth_state == "invalid":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cloud session expired, revoked, or invalid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_ctx


async def require_authenticated_user(
    authorization: Optional[str] = Header(None),
) -> Dict[str, Any]:
    """Require a valid user session Bearer token (hevika_usr_...)."""
    raw = _extract_bearer(authorization)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_ctx = AuthService.authenticate_session(raw) if raw.startswith("hevika_usr_") else None
    if not user_ctx:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired, revoked, or invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_ctx


async def resolve_local_or_authenticated_user(
    request: Request,
    authorization: Optional[str] = Header(None),
) -> str:
    """Resolve authenticated user_id, active linked device owner_id, or (exclusively on local desktop loopback) 'primary_user'."""
    raw = _extract_bearer(authorization)
    settings = get_settings()
    if raw and not LANSecurityManager.is_loopback(getattr(request.client, "host", None) if request.client else "unknown"):
        scheme = request.url.scheme.lower() if hasattr(request, "url") and hasattr(request.url, "scheme") else "http"
        forwarded_proto = (
            request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
            if settings.is_cloud_deployment
            else ""
        )
        if scheme != "https" and forwarded_proto != "https":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insecure transport: Bearer tokens cannot be transmitted over unencrypted LAN HTTP. HTTPS is required (HVK-NET-002).",
            )

    auth_state, user_ctx = inspect_auth_header(authorization)
    if auth_state == "invalid":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cloud session expired, revoked, or invalid. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user_ctx:
        return str(user_ctx["user_id"])

    client_ip = get_client_ip(request)
    if settings.is_cloud_deployment or not LANSecurityManager.is_loopback(client_ip):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return "primary_user"


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit(auth_limiter, "auth_register", max_requests=10, window_seconds=60))],
    summary="Register a HEVIKA Cloud Account (Admin Registration Access Code Required)",
)
async def register_account(req: RegisterRequest, request: Request) -> Dict[str, Any]:
    user_agent = request.headers.get("user-agent")
    submitted_code = req.access_code if req.access_code is not None else req.registration_code
    ok, http_status, msg, payload = AuthService.register_user_with_status(
        email=req.email,
        password=req.password,
        display_name=req.display_name,
        device_name=req.device_name,
        device_type=req.device_type,
        platform=req.platform,
        app_version=req.app_version,
        user_agent=user_agent,
        access_code=submitted_code,
        ip_address=get_client_ip(request),
    )
    if not ok or not payload:
        raise HTTPException(status_code=http_status, detail=msg)
    return {"success": True, "message": msg, **payload}


@router.post(
    "/login",
    dependencies=[Depends(enforce_rate_limit(auth_limiter, "auth_login", max_requests=15, window_seconds=60))],
    summary="Sign In to HEVIKA Cloud Account",
)
async def login_account(req: LoginRequest, request: Request) -> Dict[str, Any]:
    user_agent = request.headers.get("user-agent")
    ok, msg, payload = AuthService.login_user(
        email=req.email,
        password=req.password,
        device_id=req.device_id,
        device_name=req.device_name,
        device_type=req.device_type,
        platform=req.platform,
        app_version=req.app_version,
        user_agent=user_agent,
    )
    if not ok or not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=msg)
    return {"success": True, "message": msg, **payload}


@router.get("/me", summary="Get Current Authenticated User & Active Session")
async def get_current_user(user: Dict[str, Any] = Depends(require_authenticated_user)) -> Dict[str, Any]:
    devices = AuthService.list_user_devices(user["user_id"])
    return {
        "success": True,
        "user": {
            "id": user["user_id"],
            "email": user["email"],
            "display_name": user["display_name"],
            "created_at": user["created_at"],
        },
        "session_id": user["session_id"],
        "device_id": user["device_id"],
        "devices_count": len(devices),
    }


@router.post("/logout", summary="Revoke Current Session")
async def logout_account(user: Dict[str, Any] = Depends(require_authenticated_user)) -> Dict[str, Any]:
    AuthService.revoke_session(user["session_id"], user["user_id"])
    return {"success": True, "message": "Signed out and session token revoked."}


@router.get("/devices", summary="List Owned Devices for Current User")
async def list_owned_devices(user: Dict[str, Any] = Depends(require_authenticated_user)) -> Dict[str, Any]:
    devices = AuthService.list_user_devices(user["user_id"])
    return {"success": True, "devices": devices, "count": len(devices)}


@router.post("/devices/register", status_code=status.HTTP_201_CREATED, summary="Register a New Owned Device")
async def register_owned_device(
    req: DeviceRegisterRequest,
    user: Dict[str, Any] = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    dev = AuthService.register_device_for_user(
        user_id=user["user_id"],
        device_name=req.device_name,
        device_type=req.device_type,
        platform=req.platform,
        app_version=req.app_version,
    )
    return {"success": True, "device": dev}


@router.delete("/devices/{device_id}", summary="Remove Owned Device & Revoke Its Sessions")
async def remove_owned_device(
    device_id: str,
    user: Dict[str, Any] = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    removed = AuthService.remove_user_device(device_id, user["user_id"])
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found or not owned by your account.")
    return {"success": True, "message": f"Device '{device_id}' removed and sessions revoked."}


@router.get("/sessions", summary="List Active Account Sessions")
async def list_sessions(user: Dict[str, Any] = Depends(require_authenticated_user)) -> Dict[str, Any]:
    sessions = AuthService.list_user_sessions(user["user_id"])
    return {"success": True, "sessions": sessions, "count": len(sessions)}


@router.delete("/sessions/{session_id}", summary="Revoke Specific Session")
async def revoke_specific_session(
    session_id: str,
    user: Dict[str, Any] = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    revoked = AuthService.revoke_session(session_id, user["user_id"])
    if not revoked:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active session not found.")
    return {"success": True, "message": f"Session '{session_id}' revoked."}
