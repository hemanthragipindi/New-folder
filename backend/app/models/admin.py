"""Pydantic models for HEVIKA Stage 6 Admin Portal, RBAC, Access Codes & Entitlements."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class AdminBootstrapRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=12, max_length=128)
    display_name: str = Field(default="HEVIKA Super Admin", min_length=2, max_length=80)
    bootstrap_token: str = Field(..., min_length=24, max_length=256)


class AdminUserStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(active|suspended|disabled)$")
    reason: Optional[str] = Field(default=None, max_length=240)


class AdminCreateOrUpdateRoleRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    role: str = Field(..., pattern="^(super_admin|admin|support|viewer)$")
    is_active: bool = True
    notes: Optional[str] = Field(default=None, max_length=240)


class AdminDeviceRevokeRequest(BaseModel):
    source: str = Field(default="cloud", pattern="^(cloud|paired)$")
    reason: Optional[str] = Field(default=None, max_length=240)


class AccessCodeCreateRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=100)
    max_uses: int = Field(default=1, ge=1, le=10000)
    purpose: str = Field(default="subscription", pattern="^(subscription|registration)$")
    tier: str = Field(default="pro", min_length=2, max_length=32, pattern="^[a-zA-Z0-9_-]+$")
    entitlements: List[str] = Field(default_factory=lambda: ["cloud_sync", "priority_ai"])
    expires_in_hours: Optional[int] = Field(default=None, ge=1, le=87600)
    expires_at: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = Field(default=None, max_length=240)


class AccessCodeRevokeRequest(BaseModel):
    reason: Optional[str] = Field(default="Revoked by administrator.", max_length=240)


class AccessCodeRegenerateRequest(BaseModel):
    max_uses: Optional[int] = Field(default=None, ge=1, le=10000)
    expires_in_hours: Optional[int] = Field(default=None, ge=1, le=87600)
    description: Optional[str] = Field(default=None, max_length=240)


class AccessCodeRedeemRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=64)
