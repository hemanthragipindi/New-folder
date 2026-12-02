"""Release manifest, 48-hour update enforcement check, and admin management endpoints."""

import secrets
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from app.api.v1.endpoints.auth import get_optional_valid_or_401_user
from app.config import get_settings
from app.core.security import RateLimiter, enforce_rate_limit
from app.services.update_policy_service import UpdatePolicyService

router = APIRouter(prefix="/updates", tags=["Updates & Releases"])
admin_limiter = RateLimiter()


class AdminPublishReleaseRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    latest_version: str = Field(..., min_length=3, max_length=32)
    minimum_supported_version: Optional[str] = Field(default=None, min_length=3, max_length=32)
    grace_period_hours: float = Field(default=48.0, ge=0.0, le=720.0)
    critical_security_update: bool = False
    release_published_at: Optional[str] = None
    mandatory_after: Optional[str] = None
    filename: Optional[str] = None
    size_bytes: int = Field(default=0, ge=0)
    sha256: Optional[str] = None
    download_url: Optional[str] = None
    signature_thumbprint: Optional[str] = None
    play_store_url: Optional[str] = None
    distribution_channel: str = Field(default="direct", pattern="^(direct|play_store)$")
    verified: bool = False
    signed: bool = False
    release_notes: Optional[List[str]] = None
    allow_replace_withdrawn: bool = True

    @field_validator("download_url", "play_store_url")
    @classmethod
    def validate_https_release_urls(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        cleaned = v.strip()
        if cleaned and not cleaned.lower().startswith("https://"):
            raise ValueError("Release distribution URLs must use https://.")
        return cleaned


class AdminUpdatePolicyRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    minimum_supported_version: Optional[str] = Field(default=None, min_length=3, max_length=32)
    grace_period_hours: Optional[float] = Field(default=None, ge=0.0, le=720.0)
    critical_security_update: Optional[bool] = None
    mandatory_after: Optional[str] = None


class AdminWithdrawReleaseRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    reason: str = Field(default="Withdrawn by administrator due to release defect.", min_length=3, max_length=300)


async def require_update_admin(
    x_admin_secret: Optional[str] = Header(None, alias="X-Admin-Secret"),
    user: Optional[Dict[str, Any]] = Depends(get_optional_valid_or_401_user),
) -> str:
    """Strictly verify update administrator authorization; reject ordinary users."""
    settings = get_settings()

    if x_admin_secret:
        configured_secret = (settings.UPDATE_ADMIN_SECRET or "").strip()
        if configured_secret and secrets.compare_digest(x_admin_secret.strip(), configured_secret):
            return "admin_secret"
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid administrator secret.",
        )

    if user:
        allowed_emails = {e.strip().lower() for e in (settings.UPDATE_ADMIN_EMAILS or []) if e.strip()}
        user_email = (user.get("email") or "").strip().lower()
        if user_email and user_email in allowed_emails:
            return user_email
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required to modify release policies.",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Administrator authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/manifest", summary="Get Official Release Manifest & Verified Checksums")
async def get_release_manifest() -> Dict[str, Any]:
    return {"success": True, "manifest": UpdatePolicyService.get_full_manifest()}


@router.get("/check", summary="Check for Application Updates & 48h Mandatory Policy")
async def check_for_updates(
    platform: str = Query("windows", pattern="^(windows|android)$"),
    current_version: Optional[str] = Query(None),
) -> Dict[str, Any]:
    return UpdatePolicyService.evaluate_update(platform=platform, current_version=current_version)


@router.get(
    "/admin/policies",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_policies", max_requests=20, window_seconds=60))],
    summary="List Active Platform Release Policies (Admin Only)",
)
async def admin_list_policies(admin_actor: str = Depends(require_update_admin)) -> Dict[str, Any]:
    return {
        "success": True,
        "requested_by": admin_actor,
        "policies": {
            "windows": UpdatePolicyService.get_platform_policy("windows"),
            "android": UpdatePolicyService.get_platform_policy("android"),
        },
    }


@router.post(
    "/admin/publish",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_publish", max_requests=30, window_seconds=60))],
    summary="Publish or Replace a Release Policy (Admin Only)",
)
async def admin_publish_release(
    req: AdminPublishReleaseRequest,
    admin_actor: str = Depends(require_update_admin),
) -> Dict[str, Any]:
    try:
        policy = UpdatePolicyService.publish_release(
            platform=req.platform,
            latest_version=req.latest_version,
            minimum_supported_version=req.minimum_supported_version,
            grace_period_hours=req.grace_period_hours,
            critical_security_update=req.critical_security_update,
            release_published_at=req.release_published_at,
            mandatory_after=req.mandatory_after,
            filename=req.filename,
            size_bytes=req.size_bytes,
            sha256=req.sha256,
            download_url=req.download_url,
            signature_thumbprint=req.signature_thumbprint,
            play_store_url=req.play_store_url,
            distribution_channel=req.distribution_channel,
            verified=req.verified,
            signed=req.signed,
            release_notes=req.release_notes,
            updated_by=admin_actor,
            allow_replace_withdrawn=req.allow_replace_withdrawn,
        )
        return {"success": True, "policy": policy}
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put(
    "/admin/policy",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_policy", max_requests=30, window_seconds=60))],
    summary="Update Minimum Supported Version or Mandatory Deadline (Admin Only)",
)
async def admin_update_policy(
    req: AdminUpdatePolicyRequest,
    admin_actor: str = Depends(require_update_admin),
) -> Dict[str, Any]:
    try:
        policy = UpdatePolicyService.update_policy_thresholds(
            platform=req.platform,
            minimum_supported_version=req.minimum_supported_version,
            grace_period_hours=req.grace_period_hours,
            critical_security_update=req.critical_security_update,
            mandatory_after=req.mandatory_after,
            updated_by=admin_actor,
        )
        return {"success": True, "policy": policy}
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.post(
    "/admin/withdraw",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_withdraw", max_requests=30, window_seconds=60))],
    summary="Withdraw a Defective Release (Admin Only)",
)
async def admin_withdraw_release(
    req: AdminWithdrawReleaseRequest,
    admin_actor: str = Depends(require_update_admin),
) -> Dict[str, Any]:
    policy = UpdatePolicyService.withdraw_release(
        platform=req.platform,
        reason=req.reason,
        updated_by=admin_actor,
    )
    return {"success": True, "policy": policy}
