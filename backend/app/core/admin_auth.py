"""Shared Stage 6 hvk_adm_ Bearer Authentication and RBAC Dependencies."""

from typing import Any, Callable, Dict, Optional
from fastapi import Depends, Header, HTTPException, Request, status

from app.core.security import get_client_ip
from app.services.admin_service import ADMIN_TOKEN_PREFIX, AdminService


def extract_admin_bearer(authorization: Optional[str]) -> Optional[str]:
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
    raw = extract_admin_bearer(authorization)
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not raw.startswith(ADMIN_TOKEN_PREFIX):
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
