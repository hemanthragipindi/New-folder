"""Release manifest, 48-hour update enforcement check, and Stage 6 RBAC release management endpoints."""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator

from app.core.admin_auth import require_permission
from app.core.security import RateLimiter, enforce_rate_limit, get_client_ip
from app.services.admin_service import AdminService
from app.services.update_policy_service import (
    UpdatePolicyService,
    is_valid_sha256_hex,
    normalize_signature_thumbprint,
    validate_release_version,
)

router = APIRouter(prefix="/updates", tags=["Updates & Releases"])
admin_limiter = RateLimiter()


class AdminPublishReleaseRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    latest_version: str = Field(..., min_length=3, max_length=32)
    version_code: int = Field(default=1, ge=1)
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

    @field_validator("latest_version", "minimum_supported_version")
    @classmethod
    def validate_release_versions(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return validate_release_version(v, "version")

    @field_validator("download_url", "play_store_url")
    @classmethod
    def validate_https_release_urls(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        cleaned = v.strip()
        if cleaned and not cleaned.lower().startswith("https://"):
            raise ValueError("Release distribution URLs must use https://.")
        return cleaned

    @field_validator("sha256")
    @classmethod
    def validate_sha256_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned and not is_valid_sha256_hex(cleaned):
            raise ValueError("sha256 must be a valid 64-character hexadecimal string.")
        return cleaned or None

    @field_validator("signature_thumbprint")
    @classmethod
    def validate_thumbprint_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = normalize_signature_thumbprint(v)
        if cleaned and not is_valid_sha256_hex(cleaned):
            raise ValueError("signature_thumbprint must be a valid 64-character hex SHA-256 fingerprint.")
        return cleaned or None


class AdminUpdatePolicyRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    minimum_supported_version: Optional[str] = Field(default=None, min_length=3, max_length=32)
    grace_period_hours: Optional[float] = Field(default=None, ge=0.0, le=720.0)
    critical_security_update: Optional[bool] = None
    mandatory_after: Optional[str] = None


class AdminWithdrawReleaseRequest(BaseModel):
    platform: str = Field(..., pattern="^(windows|android)$")
    reason: str = Field(default="Withdrawn by administrator due to release defect.", min_length=3, max_length=300)


@router.get("/manifest", summary="Get Official Release Manifest & Verified Checksums")
async def get_release_manifest() -> Dict[str, Any]:
    return {"success": True, "manifest": UpdatePolicyService.get_full_manifest()}


@router.get("/check", summary="Check for Application Updates & 48h Mandatory Policy")
async def check_for_updates(
    platform: str = Query("windows", pattern="^(windows|android)$"),
    current_version: Optional[str] = Query(None),
    current_version_code: Optional[int] = Query(None, ge=1),
) -> Dict[str, Any]:
    return UpdatePolicyService.evaluate_update(
        platform=platform,
        current_version=current_version,
        current_version_code=current_version_code,
    )


@router.get(
    "/admin/policies",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_policies", max_requests=20, window_seconds=60))],
    summary="List Active Platform Release Policies (Super Admin Only)",
)
async def admin_list_policies(
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("settings:manage")),
) -> Dict[str, Any]:
    return {
        "success": True,
        "requested_by": admin_ctx["email"],
        "policies": {
            "windows": UpdatePolicyService.get_platform_policy("windows"),
            "android": UpdatePolicyService.get_platform_policy("android"),
        },
    }


@router.post(
    "/admin/publish",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_publish", max_requests=30, window_seconds=60))],
    summary="Publish or Replace a Release Policy (Super Admin Only)",
)
async def admin_publish_release(
    req: AdminPublishReleaseRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("settings:manage")),
) -> Dict[str, Any]:
    try:
        policy = UpdatePolicyService.publish_release(
            platform=req.platform,
            latest_version=req.latest_version,
            version_code=req.version_code,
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
            updated_by=admin_ctx["email"],
            allow_replace_withdrawn=req.allow_replace_withdrawn,
        )
        AdminService.record_audit_event(
            action="release_published",
            target_type="release_policy",
            target_id=req.platform,
            success=True,
            actor_admin_id=admin_ctx["admin_id"],
            actor_user_id=admin_ctx["user_id"],
            actor_email=admin_ctx["email"],
            actor_role=admin_ctx["role"],
            details={
                "platform": req.platform,
                "latest_version": policy["latest_version"],
                "version_code": policy.get("version_code", 1),
                "size_bytes": policy.get("size_bytes", 0),
                "sha256": policy.get("sha256"),
                "signature_thumbprint": policy.get("signature_thumbprint"),
                "verified": policy.get("verified"),
                "signed": policy.get("signed"),
            },
            ip_address=get_client_ip(request),
        )
        return {"success": True, "policy": policy}
    except ValueError as err:
        AdminService.record_audit_event(
            action="release_publish_rejected",
            target_type="release_policy",
            target_id=req.platform,
            success=False,
            actor_admin_id=admin_ctx["admin_id"],
            actor_user_id=admin_ctx["user_id"],
            actor_email=admin_ctx["email"],
            actor_role=admin_ctx["role"],
            details={"platform": req.platform, "latest_version": req.latest_version, "reason": str(err)},
            ip_address=get_client_ip(request),
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.put(
    "/admin/policy",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_policy", max_requests=30, window_seconds=60))],
    summary="Update Minimum Supported Version or Mandatory Deadline (Super Admin Only)",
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
            action="release_policy_modified",
            target_type="release_policy",
            target_id=req.platform,
            success=True,
            actor_admin_id=admin_ctx["admin_id"],
            actor_user_id=admin_ctx["user_id"],
            actor_email=admin_ctx["email"],
            actor_role=admin_ctx["role"],
            details={
                "platform": req.platform,
                "minimum_supported_version": policy["minimum_supported_version"],
                "critical_security_update": policy["critical_security_update"],
                "mandatory_after": policy["mandatory_after"],
            },
            ip_address=get_client_ip(request),
        )
        return {"success": True, "policy": policy}
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))


@router.post(
    "/admin/withdraw",
    dependencies=[Depends(enforce_rate_limit(admin_limiter, "updates_admin_withdraw", max_requests=30, window_seconds=60))],
    summary="Withdraw a Defective Release (Super Admin Only)",
)
async def admin_withdraw_release(
    req: AdminWithdrawReleaseRequest,
    request: Request,
    admin_ctx: Dict[str, Any] = Depends(require_permission("settings:manage")),
) -> Dict[str, Any]:
    policy = UpdatePolicyService.withdraw_release(
        platform=req.platform,
        reason=req.reason,
        updated_by=admin_ctx["email"],
    )
    AdminService.record_audit_event(
        action="release_withdrawn",
        target_type="release_policy",
        target_id=req.platform,
        success=True,
        actor_admin_id=admin_ctx["admin_id"],
        actor_user_id=admin_ctx["user_id"],
        actor_email=admin_ctx["email"],
        actor_role=admin_ctx["role"],
        details={
            "platform": req.platform,
            "latest_version": policy["latest_version"],
            "reason": req.reason,
        },
        ip_address=get_client_ip(request),
    )
    return {"success": True, "policy": policy}
