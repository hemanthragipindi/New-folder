"""Authenticated User Access Code Redemption & Entitlements Endpoints."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.v1.endpoints.auth import require_authenticated_user
from app.core.security import enforce_rate_limit, get_client_ip, redeem_limiter
from app.models.admin import AccessCodeRedeemRequest
from app.services.access_code_service import AccessCodeService

router = APIRouter(tags=["Access Codes & Entitlements"])


@router.post(
    "/access-codes/redeem",
    dependencies=[Depends(enforce_rate_limit(redeem_limiter, "redeem_ip", max_requests=6, window_seconds=60))],
    summary="Redeem an Access Code for Current Authenticated Account",
)
async def redeem_access_code(
    req: AccessCodeRedeemRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    user_id = user["user_id"]
    if not redeem_limiter.is_allowed(f"redeem_user:{user_id}", max_requests=6, window_seconds=60):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many access code attempts for your account. Please wait a minute and try again.",
        )

    ok, code, msg, payload = AccessCodeService.redeem_access_code(
        user_id=user_id,
        user_email=user["email"],
        raw_code=req.code,
        ip_address=get_client_ip(request),
    )
    if not ok:
        raise HTTPException(status_code=code, detail=msg)
    return {"success": True, "message": msg, **(payload or {})}


@router.get("/entitlements/me", summary="List Active and Historical Entitlements for Authenticated User")
async def get_my_entitlements(
    user: Dict[str, Any] = Depends(require_authenticated_user),
) -> Dict[str, Any]:
    entitlements = AccessCodeService.list_user_entitlements(user["user_id"])
    active_tiers = list(dict.fromkeys(e["tier"] for e in entitlements if e["status"] == "active"))
    return {
        "success": True,
        "user_id": user["user_id"],
        "active_tiers": active_tiers,
        "entitlements": entitlements,
    }
