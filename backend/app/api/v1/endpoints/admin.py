"""Server-Side RBAC Protected Admin Portal Endpoints (/api/v1/admin/*)."""

from typing import Any, Callable, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status

from app.api.v1.endpoints.updates import AdminUpdatePolicyRequest, AdminPublishReleaseRequest, AdminWithdrawReleaseRequest
from app.config import get_settings
from app.core.security import (
    admin_auth_limiter,
    admin_write_limiter,
    enforce_rate_limit,
    get_client_ip,
)
from app.db.database import check_database_health
from app.models.admin import (
    AccessCodeCreateRequest,
    AccessCodeRegenerateRequest,
    AccessCodeRevokeRequest,
    AdminBootstrapRequest,
    AdminCreateOrUpdateRoleRequest,
    AdminDeviceRevokeRequest,
    AdminLoginRequest,
    AdminUserStatusUpdateRequest,
)
from app.services.access_code_service import AccessCodeService
from app.services.admin_service import ADMIN_TOKEN_PREFIX, AdminService, ROLE_MATRIX_DISPLAY
from app.services.update_policy_service import UpdatePolicyService

router = APIRouter(prefix="/admin", tags=["Admin Portal"])


def _extract_admin_bearer(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


async def require_admin_session(
    authorization: Optional[str] = Header(None),
) -> Dict[str, Any]:
    """Authenticate privileged admin session token (hvk_adm_...). Fail closed."""
    raw = _extract_admin_bearer(authorization)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not raw.startswith(ADMIN_TOKEN_PREFIX):
        # Explicitly reject ordinary user tokens trying to reach admin endpoints
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged administrator session required.",
        )
    admin_ctx = AdminService.authenticate_admin_session(raw)
    if not admin_ctx:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator session expired, revoked, or invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return admin_ctx


def require_permission(permission: str) -> Callable[..., Dict[str, Any]]:
    """FastAPI dependency enforcing server-side RBAC capability."""

    async def _dependency(
        request: Request,
        admin_ctx: Dict[str, Any] = Depends(require_admin_session),
    ) -> Dict[str, Any]:
        if not AdminService.has_permission(admin_ctx["role"], permission):
            AdminService.record_audit_event(
                action="rbac_permission_denied",
                target_type="endpoint",
                target_id=request.url.path,
                success=False,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"required_permission": permission},
                ip_address=get_client_ip(request),
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions: '{permission}' required.",
            )
        return admin_ctx

    return _dependency


# -----------------------------------------------------------------------------
# 1. Authentication & Explicit Safe Bootstrap
# -----------------------------------------------------------------------------

@router.get("/bootstrap/status", summary="Check Whether Initial Super Admin Is Configured")
async def get_bootstrap_status() -> Dict[str, Any]:
    """Return non-sensitive boolean status (never leaks tokens or bootstrap configuration)."""
    return {
        "success": True,
        "initialized": AdminService.has_any_super_admin(),
    }


@router.post(
    "/bootstrap",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit(admin_auth_limiter, "admin_bootstrap", max_requests=5, window_seconds=300))],
    summary="Initialize First Super Administrator Using Explicit Deployment Config",
)
async def bootstrap_super_admin(req: AdminBootstrapRequest, request: Request) -> Dict[str, Any]:
    ok, code, msg, payload = AdminService.bootstrap_initial_admin(
        email=req.email,
        password=req.password,
        display_name=req.display_name,
        bootstrap_token=req.bootstrap_token,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg, "admin": payload}


@router.post(
    "/auth/login",
    dependencies=[Depends(enforce_rate_limit(admin_auth_limiter, "admin_login", max_requests=8, window_seconds=60))],
    summary="Sign In to Privileged Admin Portal Session",
)
async def admin_login(req: AdminLoginRequest, request: Request) -> Dict[str, Any]:
    ip = get_client_ip(request)
    # Secondary per-email rate bucket to block credential stuffing across rotating IPs
    email_key = f"admin_login_email:{req.email.strip().lower()}"
    if not admin_auth_limiter.is_allowed(email_key, max_requests=8, window_seconds=60):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many administrator sign-in attempts. Please try again later.",
        )

    ok, msg, payload = AdminService.login_admin(
        email=req.email,
        password=req.password,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    if not ok or not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=msg)
    return {"success": True, "message": msg, **payload}


@router.get("/auth/me", summary="Get Current Authenticated Administrator & Permissions")
async def admin_me(admin_ctx: Dict[str, Any] = Depends(require_admin_session)) -> Dict[str, Any]:
    return {
        "success": True,
        "admin": admin_ctx,
        "rbac_matrix": ROLE_MATRIX_DISPLAY,
    }


@router.post("/auth/logout", summary="Revoke Current Administrator Session")
async def admin_logout(
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_admin_session),
) -> Dict[str, Any]:
    AdminService.revoke_admin_session(admin_ctx["session_id"], admin_ctx, ip_address=get_client_ip(request))
    return {"success": True, "message": "Administrator session revoked."}


# -----------------------------------------------------------------------------
# 2. Dashboard, Health & System Settings
# -----------------------------------------------------------------------------

@router.get("/dashboard", summary="Get Live Admin Dashboard Overview Statistics")
async def get_admin_dashboard(
    admin_ctx: Dict[str, Any] = Depends(require_permission("dashboard:view")),
) -> Dict[str, Any]:
    return {"success": True, "data": AdminService.get_dashboard_overview(admin_ctx)}


@router.get("/system/health", summary="Get Detailed Backend Service Health (Admin)")
async def get_admin_system_health(
    admin_ctx: Dict[str, Any] = Depends(require_permission("dashboard:view")),
) -> Dict[str, Any]:
    settings = get_settings()
    return {
        "success": True,
        "health": {
            "database_ready": check_database_health(),
            "cloud_mode": bool(settings.is_cloud_deployment),
            "environment": settings.ENVIRONMENT,
            "ai_provider": settings.AI_PROVIDER,
            "groq_configured": bool((settings.GROQ_API_KEY or "").strip()),
            "primary_model": settings.GROQ_MODEL,
            "backup_model": settings.GROQ_BACKUP_MODEL,
            "release_policies": {
                "windows": UpdatePolicyService.get_platform_policy("windows"),
                "android": UpdatePolicyService.get_platform_policy("android"),
            },
            "rbac_matrix": ROLE_MATRIX_DISPLAY,
        },
    }


@router.put(
    "/settings/update-policy",
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_settings_policy", max_requests=20, window_seconds=60))],
    summary="Update Client Mandatory Update Policy (Super Admin Only)",
)
async def admin_update_release_policy(
    req: AdminUpdatePolicyRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("settings:manage")),
) -> Dict[str, Any]:
    try:
        policy = UpdatePolicyService.update_policy_thresholds(
            platform=req.platform,
            minimum_supported_version=req.minimum_supported_version,
            grace_period_hours=req.grace_period_hours,
            critical_security_update=req.critical_security_update,
            mandatory_after=req.mandatory_after,
            updated_by=admin_ctx["email"],
        )
        AdminService.record_audit_event(
            action="update_policy_modified",
            target_type="update_policy",
            target_id=req.platform,
            success=True,
            actor_admin_id=admin_ctx["admin_id"],
            actor_user_id=admin_ctx["user_id"],
            actor_email=admin_ctx["email"],
            actor_role=admin_ctx["role"],
            details={"platform": req.platform, "minimum_supported_version": req.minimum_supported_version},
            ip_address=get_client_ip(request),
        )
        return {"success": True, "policy": policy}
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


# -----------------------------------------------------------------------------
# 3. User Management
# -----------------------------------------------------------------------------

@router.get("/users", summary="List & Search Registered Cloud Users")
async def list_users(
    search: Optional[str] = Query(None, max_length=120),
    status_filter: Optional[str] = Query(None, pattern="^(active|suspended|disabled)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: Dict[str, Any] = Depends(require_permission("users:view")),
) -> Dict[str, Any]:
    return {"success": True, **AdminService.list_users(search=search, status_filter=status_filter, limit=limit, offset=offset)}


@router.get("/users/{user_id}", summary="Get Detailed User Account, Devices & Entitlements")
async def get_user_detail(
    user_id: str,
    _: Dict[str, Any] = Depends(require_permission("users:view")),
) -> Dict[str, Any]:
    user_data = AdminService.get_user_details(user_id)
    if not user_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found.")
    return {"success": True, "user": user_data}


@router.patch(
    "/users/{user_id}/status",
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_user_status", max_requests=30, window_seconds=60))],
    summary="Suspend, Disable, or Reactivate a User Account",
)
async def update_user_status(
    user_id: str,
    req: AdminUserStatusUpdateRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("users:suspend")),
) -> Dict[str, Any]:
    ok, code, msg = AdminService.update_user_status(
        target_user_id=user_id,
        new_status=req.status,
        reason=req.reason,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg}


# -----------------------------------------------------------------------------
# 4. Device Governance
# -----------------------------------------------------------------------------

@router.get("/devices", summary="List Registered Cloud & Paired Companion Devices")
async def list_devices(
    search: Optional[str] = Query(None, max_length=120),
    limit: int = Query(100, ge=1, le=250),
    _: Dict[str, Any] = Depends(require_permission("devices:view")),
) -> Dict[str, Any]:
    return {"success": True, **AdminService.list_devices(search=search, limit=limit)}


@router.post(
    "/devices/{device_id}/revoke",
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_device_revoke", max_requests=30, window_seconds=60))],
    summary="Revoke a Registered Device and Invalidate Sessions",
)
async def revoke_device(
    device_id: str,
    req: AdminDeviceRevokeRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("devices:revoke")),
) -> Dict[str, Any]:
    ok, code, msg = AdminService.revoke_device(
        device_id=device_id,
        source=req.source,
        reason=req.reason,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg}


# -----------------------------------------------------------------------------
# 5. Access Codes, Redemptions & Entitlements
# -----------------------------------------------------------------------------

@router.post(
    "/access-codes",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_code_create", max_requests=20, window_seconds=60))],
    summary="Generate Single or Batch Cryptographic Access Codes (Plaintext Returned Once)",
)
async def create_access_codes(
    req: AccessCodeCreateRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("codes:create")),
) -> Dict[str, Any]:
    ok, code, msg, payload = AccessCodeService.create_access_codes(
        count=req.count,
        max_uses=req.max_uses,
        purpose=req.purpose,
        tier=req.tier,
        entitlements=req.entitlements,
        expires_in_hours=req.expires_in_hours,
        expires_at=req.expires_at,
        description=req.description,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg, **(payload or {})}


@router.get("/access-codes", summary="List Access Codes (Masked Prefix Only)")
async def list_access_codes(
    status_filter: Optional[str] = Query(None, pattern="^(unused|active_partial|exhausted|expired|revoked)$"),
    tier: Optional[str] = Query(None, max_length=32),
    purpose: Optional[str] = Query(None, pattern="^(subscription|registration)$"),
    limit: int = Query(100, ge=1, le=250),
    _: Dict[str, Any] = Depends(require_permission("codes:view")),
) -> Dict[str, Any]:
    return {"success": True, **AccessCodeService.list_access_codes(status_filter=status_filter, tier_filter=tier, purpose_filter=purpose, limit=limit)}


@router.get("/access-codes/{code_id}", summary="Get Single Access Code Details (Never Reveals Plaintext)")
async def get_access_code(
    code_id: str,
    _: Dict[str, Any] = Depends(require_permission("codes:view")),
) -> Dict[str, Any]:
    code_obj = AccessCodeService.get_access_code(code_id)
    if not code_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Access code not found.")
    return {"success": True, "code": code_obj}


@router.post(
    "/access-codes/{code_id}/revoke",
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_code_revoke", max_requests=30, window_seconds=60))],
    summary="Revoke an Access Code Immediately",
)
async def revoke_access_code(
    code_id: str,
    req: AccessCodeRevokeRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("codes:revoke")),
) -> Dict[str, Any]:
    ok, code, msg = AccessCodeService.revoke_access_code(
        code_id=code_id,
        reason=req.reason,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg}


@router.post(
    "/access-codes/{code_id}/regenerate",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_code_regen", max_requests=20, window_seconds=60))],
    summary="Revoke Old Access Code & Issue Fresh Replacement (Revealed Once)",
)
async def regenerate_access_code(
    code_id: str,
    req: AccessCodeRegenerateRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("codes:create")),
) -> Dict[str, Any]:
    ok, code, msg, payload = AccessCodeService.regenerate_access_code(
        code_id=code_id,
        max_uses=req.max_uses,
        expires_in_hours=req.expires_in_hours,
        description=req.description,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg, **(payload or {})}


@router.get("/access-codes/{code_id}/redemptions", summary="Inspect Redemption History for an Access Code")
async def get_code_redemptions(
    code_id: str,
    limit: int = Query(100, ge=1, le=250),
    _: Dict[str, Any] = Depends(require_permission("codes:view")),
) -> Dict[str, Any]:
    return {"success": True, **AccessCodeService.list_redemptions(code_id=code_id, limit=limit)}


@router.get("/redemptions", summary="List Recent Access Code Redemptions")
async def list_all_redemptions(
    limit: int = Query(100, ge=1, le=250),
    _: Dict[str, Any] = Depends(require_permission("codes:view")),
) -> Dict[str, Any]:
    return {"success": True, **AccessCodeService.list_redemptions(limit=limit)}


@router.get("/entitlements", summary="List Active and Historical User Entitlements")
async def list_all_entitlements(
    limit: int = Query(100, ge=1, le=250),
    _: Dict[str, Any] = Depends(require_permission("users:view")),
) -> Dict[str, Any]:
    return {"success": True, **AccessCodeService.list_all_entitlements(limit=limit)}


# -----------------------------------------------------------------------------
# 6. Administrator Management & Audit Logs
# -----------------------------------------------------------------------------

@router.get("/administrators", summary="List Administrator Accounts & Roles (Super Admin Only)")
async def list_administrators(
    _: Dict[str, Any] = Depends(require_permission("admins:manage")),
) -> Dict[str, Any]:
    return {"success": True, "administrators": AdminService.list_administrators()}


@router.post(
    "/administrators",
    dependencies=[Depends(enforce_rate_limit(admin_write_limiter, "admin_manage_roles", max_requests=15, window_seconds=60))],
    summary="Assign or Update an Administrator Role (Super Admin Only)",
)
async def upsert_administrator(
    req: AdminCreateOrUpdateRoleRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("admins:manage")),
) -> Dict[str, Any]:
    ok, code, msg, payload = AdminService.assign_or_update_admin(
        email=req.email,
        role=req.role,
        is_active=req.is_active,
        notes=req.notes,
        admin_ctx=admin_ctx,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg, "administrator": payload}


@router.get("/audit-logs", summary="Query Administrator & Security Audit Events")
async def list_audit_logs(
    action: Optional[str] = Query(None, max_length=80),
    limit: int = Query(100, ge=1, le=250),
    admin_ctx: Dict[str, Any] = Depends(require_permission("audit:view")),
) -> Dict[str, Any]:
    return {"success": True, **AdminService.list_audit_logs(admin_ctx=admin_ctx, action=action, limit=limit)}
