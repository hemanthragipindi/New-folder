"""Pydantic models for Phase 9: Mobile Device Pairing & Cross-Device Ecosystem."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field


T = TypeVar("T")


class BaseResponse(BaseModel, Generic[T]):
    """Standardized API response wrapper."""
    success: bool = True
    data: Optional[T] = None
    error: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class DeviceTypeEnum(str, Enum):
    ANDROID = "android"
    IOS = "ios"
    TABLET = "tablet"
    LAPTOP = "laptop"


class DeviceStatusEnum(str, Enum):
    ACTIVE = "active"
    REVOKED = "revoked"
    PENDING = "pending"


class PairingStartResponse(BaseModel):
    """Payload returned when Windows starts a pairing ceremony."""
    session_id: str
    session_code: str  # 6-digit PIN (e.g. 849201)
    qr_token: str      # Cryptographic token embedded in QR
    qr_payload: str    # Complete deep-link: hevika://pair?session=...&code=...&token=...
    expires_at: str
    server_urls: List[str]
    cert_fingerprint: Optional[str] = None


class PairingClientRequest(BaseModel):
    """Submitted by mobile when scanning QR or entering PIN."""
    session_code: str
    qr_token: str
    device_name: str
    device_type: DeviceTypeEnum = DeviceTypeEnum.ANDROID
    device_model: Optional[str] = None
    os_version: Optional[str] = None
    public_key: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PairingClientStatusResponse(BaseModel):
    """Returned to mobile when polling or receiving pairing status."""
    session_id: str
    status: str  # "pending_approval", "approved", "rejected", "expired"
    device_id: Optional[str] = None
    auth_token: Optional[str] = None
    message: str


class PendingPairingRequest(BaseModel):
    """Displayed on Windows desktop when mobile asks to pair."""
    session_id: str
    session_code: str
    device_name: str
    device_type: str
    device_model: Optional[str] = None
    os_version: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: str
    expires_at: str


class PairingDecisionRequest(BaseModel):
    """Submitted by Windows desktop user to approve or reject a pairing request."""
    session_id: str
    approved: bool
    permissions: Optional[Dict[str, bool]] = None


class PairedDeviceItem(BaseModel):
    """Representation of an authorized companion device."""
    id: str
    device_name: str
    device_type: str
    device_model: Optional[str] = None
    os_version: Optional[str] = None
    ip_address: Optional[str] = None
    status: DeviceStatusEnum
    paired_at: str
    last_seen_at: str
    permissions: Dict[str, bool] = Field(default_factory=dict)


class SyncOperationEnum(str, Enum):
    INSERT = "insert"
    UPDATE = "update"
    DELETE = "delete"


class SyncEntityTypeEnum(str, Enum):
    CONVERSATION = "conversation"
    MESSAGE = "message"
    TASK = "task"
    REMINDER = "reminder"
    CALENDAR_EVENT = "calendar_event"
    PERSONAL_MEMORY = "personal_memory"
    PROFILE = "profile"
    WORKFLOW = "workflow"


class SyncChangeItem(BaseModel):
    """A single delta mutation in the sync ledger."""
    id: Optional[str] = None
    entity_type: SyncEntityTypeEnum
    entity_id: str
    operation: SyncOperationEnum
    data: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str
    source_device_id: Optional[str] = "mobile"
    idempotency_key: Optional[str] = Field(None, max_length=128)


class SyncPushRequest(BaseModel):
    """Batch of offline/local changes pushed from mobile to desktop."""
    device_id: str
    changes: List[SyncChangeItem] = Field(default_factory=list)


class SyncPushResponse(BaseModel):
    """Result of applying pushed mutations."""
    applied_count: int
    failed_count: int
    cursor: str
    errors: List[str] = Field(default_factory=list)


class SyncPullResponse(BaseModel):
    """Changes retrieved by mobile since its last sync cursor."""
    changes: List[SyncChangeItem] = Field(default_factory=list)
    cursor: str
    server_time: str
    has_more: bool = False


class RemoteWorkflowDecisionRequest(BaseModel):
    """Remote approval action submitted from Android companion."""
    device_id: str
    approval_id: str
    confirmation_token: str
    approved: bool
    reason: Optional[str] = None
