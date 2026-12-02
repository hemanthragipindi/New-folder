"""HEVIKA AI — Core Security & Authentication Infrastructure.

Provides:
1. Cryptographic Bearer token verification for cross-device synchronization.
2. Per-device permission validation and ownership verification.
3. IP-based rate limiting for public and sensitive endpoints.
4. Loopback isolation for desktop administrative APIs.
5. Opt-in LAN access management and path boundary enforcement.
"""

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set

from fastapi import Depends, Header, HTTPException, Request, status

from app.config import get_settings
from app.core.logging import get_logger
from app.db.database import get_connection

logger = get_logger("hevika.core.security")


# =============================================================================
# 1. Thread-Safe In-Memory Rate Limiter
# =============================================================================

class RateLimiter:
    """Sliding-window in-memory rate limiter per client IP or key."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: Dict[str, List[float]] = defaultdict(list)

    def is_allowed(self, key: str, max_requests: int = 10, window_seconds: int = 60) -> bool:
        """Check if request is permitted under sliding window policy.
        
        Args:
            key: Rate limit key (e.g., client IP or IP:endpoint).
            max_requests: Maximum requests permitted within the window.
            window_seconds: Time window in seconds.
            
        Returns:
            True if within limits, False if rate exceeded.
        """
        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            timestamps = self._requests[key]
            # Prune timestamps outside current window
            self._requests[key] = [t for t in timestamps if t > cutoff]

            if len(self._requests[key]) >= max_requests:
                return False

            self._requests[key].append(now)

            if len(self._requests) > 1000:
                stale_keys = [k for k, v in self._requests.items() if not v or v[-1] <= cutoff]
                for sk in stale_keys:
                    self._requests.pop(sk, None)
            return True

    def reset(self, key: Optional[str] = None) -> None:
        """Reset rate limiter state for testing or cleanup."""
        with self._lock:
            if key:
                self._requests.pop(key, None)
            else:
                self._requests.clear()


# Global rate limiter instances for sensitive endpoints
pairing_request_limiter = RateLimiter()
pairing_check_limiter = RateLimiter()
authenticated_sync_limiter = RateLimiter()
authenticated_workflow_limiter = RateLimiter()
chat_limiter = RateLimiter()
voice_limiter = RateLimiter()
general_api_limiter = RateLimiter()
admin_auth_limiter = RateLimiter()
admin_write_limiter = RateLimiter()
redeem_limiter = RateLimiter()


def get_client_ip(request: Request) -> str:
    """Resolve client IP safely; only honor forwarding headers in managed cloud proxy deployments."""
    settings = get_settings()
    if settings.is_cloud_deployment and hasattr(request, "headers"):
        cf_ip = request.headers.get("cf-connecting-ip")
        if isinstance(cf_ip, str) and cf_ip.strip():
            return cf_ip.strip()
        xff = request.headers.get("x-forwarded-for")
        if isinstance(xff, str) and xff.strip():
            return xff.split(",")[0].strip()
    return request.client.host if request.client and request.client.host else "unknown"


def enforce_device_rate_limit(
    limiter: RateLimiter,
    key_prefix: str,
    max_requests: int = 120,
    window_seconds: int = 60,
) -> Callable[[Dict[str, Any]], None]:
    """Enforce rate limits per authenticated companion device ID.
    
    Ensures:
    1. Limits are scoped to the authenticated device ID.
    2. One companion device cannot exhaust another companion device's quota.
    3. Authentication occurs BEFORE rate limit counting.
    """
    def check_rate_limit(auth_device: Dict[str, Any]) -> None:
        device_id = auth_device.get("id", "unknown")
        key = f"{key_prefix}:{device_id}"
        if not limiter.is_allowed(key, max_requests=max_requests, window_seconds=window_seconds):
            logger.warning(f"Device rate limit exceeded for {key} ({max_requests} req / {window_seconds}s)")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Device rate limit exceeded for device '{device_id}'. Maximum {max_requests} requests per {window_seconds}s.",
                headers={"Retry-After": str(window_seconds)},
            )
    return check_rate_limit


def enforce_rate_limit(
    limiter: RateLimiter,
    key_prefix: str,
    max_requests: int = 10,
    window_seconds: int = 60,
) -> Callable[[Request], None]:
    """FastAPI dependency for endpoint rate limiting."""
    def dependency(request: Request) -> None:
        client_ip = get_client_ip(request)
        key = f"{key_prefix}:{client_ip}"
        if not limiter.is_allowed(key, max_requests=max_requests, window_seconds=window_seconds):
            logger.warning(f"Rate limit exceeded for {key} ({max_requests} req / {window_seconds}s)")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many requests. Limit is {max_requests} per {window_seconds} seconds. Please wait.",
                headers={"Retry-After": str(window_seconds)},
            )
    return dependency


# =============================================================================
# 2. LAN & Cloud Access Security Service
# =============================================================================

class LANSecurityManager:
    """Controls opt-in Local Area Network (LAN) and Cloud accessibility.
    
    In local desktop mode, all remote (non-loopback) connections are rejected by default.
    When LAN companion access is enabled, or when running in Cloud Mode (e.g. Render):
    - Remote callers may access health probes, AI chat, pairing, and sync endpoints over HTTPS.
    - Administrative, file-system, process-killing, and native OS APIs remain strictly blocked.
    """

    PERMISSION_KEY = "lan_companion_access"
    LOOPBACK_HOSTS: Set[str] = {"127.0.0.1", "::1", "localhost", "testclient"}

    PUBLIC_PREFIXES: List[str] = [
        "/",
        "/health",
        "/api/v1/health",
        "/favicon.ico",
        "/robots.txt",
    ]

    DOCS_PREFIXES: List[str] = [
        "/docs",
        "/openapi.json",
        "/redoc",
    ]

    ALLOWED_LAN_PREFIXES: List[str] = [
        "/api/v1/pairing/request",
        "/api/v1/pairing/check",
        "/api/v1/sync/",
    ]

    ALLOWED_CLOUD_PREFIXES: List[str] = [
        "/api/v1/ai/",
        "/api/v1/chat",
        "/api/v1/auth/",
        "/api/v1/admin/",
        "/api/v1/access-codes/",
        "/api/v1/entitlements/",
        "/api/v1/updates/",
        "/api/v1/pairing/",
        "/api/v1/sync/",
        "/api/v1/info",
        "/api/v1/voice/",
        "/api/v1/personal/",
        "/api/v1/assistant/",
        "/api/v1/system/health",
        "/api/v1/system/info",
    ]

    @classmethod
    def is_loopback(cls, host: Optional[str]) -> bool:
        """Check if an IP address or hostname is a local loopback interface."""
        if not host:
            return False
        return host.strip().lower() in cls.LOOPBACK_HOSTS

    @classmethod
    def is_lan_access_enabled(cls) -> bool:
        """Query system_permissions table or environment to check if remote access is permitted."""
        import os
        from app.config import get_settings
        settings = get_settings()

        if settings.CLOUD_MODE or settings.ENVIRONMENT == "production" or bool(os.environ.get("RENDER")):
            return True

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT is_enabled FROM system_permissions WHERE permission_key = ?",
                (cls.PERMISSION_KEY,)
            )
            row = cur.fetchone()
            if row:
                return bool(row["is_enabled"])
            return False
        except Exception as e:
            logger.error(f"Error checking LAN access status: {e}")
            return False
        finally:
            conn.close()

    @classmethod
    def set_lan_access_enabled(cls, enabled: bool) -> bool:
        """Enable or disable LAN companion access in system_permissions."""
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO system_permissions (permission_key, display_name, description, is_enabled, updated_at)
                VALUES (?, 'Local Network (LAN) Companion Access', 'Allow paired mobile companion devices on local Wi-Fi to synchronize data', ?, ?)
                ON CONFLICT(permission_key) DO UPDATE SET
                    is_enabled = excluded.is_enabled,
                    updated_at = excluded.updated_at
            """, (cls.PERMISSION_KEY, 1 if enabled else 0, now_str))
            conn.commit()
            logger.info(f"LAN Companion Access set to: {enabled}")
            return True
        except Exception as e:
            logger.error(f"Failed to update LAN access state: {e}")
            return False
        finally:
            conn.close()

    @classmethod
    def is_path_allowed_on_lan(cls, path: str) -> bool:
        """Verify whether an incoming request path is in the permitted public/LAN/cloud allowlist."""
        settings = get_settings()

        normalized = path.lower().rstrip("/")
        if not normalized:
            normalized = "/"

        # Inherently public endpoints (health probes)
        for pub in cls.PUBLIC_PREFIXES:
            norm_pub = pub.lower().rstrip("/")
            if not norm_pub:
                if normalized == "/":
                    return True
            elif normalized == norm_pub or normalized.startswith(norm_pub + "/"):
                return True

        # Interactive OpenAPI docs only exposed when DEBUG is active outside cloud deployment
        if settings.DEBUG and not settings.is_cloud_deployment:
            for doc_pub in cls.DOCS_PREFIXES:
                norm_doc = doc_pub.lower().rstrip("/")
                if normalized == norm_doc or normalized.startswith(norm_doc + "/"):
                    return True

        # Standard LAN prefixes
        for prefix in cls.ALLOWED_LAN_PREFIXES:
            norm_prefix = prefix.lower().rstrip("/")
            if normalized == norm_prefix or normalized.startswith(norm_prefix + "/"):
                return True

        # Cloud Mode expanded prefixes
        if settings.CLOUD_MODE or settings.ENVIRONMENT == "production" or bool(os.environ.get("RENDER")):
            for prefix in cls.ALLOWED_CLOUD_PREFIXES:
                norm_prefix = prefix.lower().rstrip("/")
                if normalized == norm_prefix or normalized.startswith(norm_prefix + "/"):
                    return True

        return False


def enforce_loopback_only(request: Request) -> None:
    """FastAPI dependency ensuring an endpoint is strictly callable from localhost."""
    client_ip = request.client.host if request.client else "unknown"
    raw_xff = request.headers.get("x-forwarded-for") if hasattr(request, "headers") else None
    if isinstance(raw_xff, str) and raw_xff.strip():
        origin_ip = raw_xff.split(",")[0].strip()
        if not LANSecurityManager.is_loopback(origin_ip):
            logger.warning(f"Security block: forwarded client {origin_ip} attempted administrative desktop endpoint {request.url.path}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Administrative desktop endpoints are restricted to localhost.",
            )
    if not LANSecurityManager.is_loopback(client_ip):
        logger.warning(f"Security block: remote client {client_ip} attempted administrative desktop endpoint {request.url.path}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative desktop endpoints are restricted to localhost.",
        )


# =============================================================================
# 3. Cryptographic Device Bearer Token Authentication
# =============================================================================

async def get_authenticated_device(
    request: Request,
    authorization: Optional[str] = Header(None, description="Bearer token issued during pairing"),
) -> Dict[str, Any]:
    """FastAPI dependency: Authenticate mobile companion request via Bearer token.
    
    Validates:
    1. Header presence and format: 'Bearer <token>'.
    2. Token existence and active status in paired_devices (SHA-256 hash lookup).
    3. Rejection of revoked or unknown tokens.
    4. Updates device last_seen_at timestamp.
    
    Returns:
        Dict containing authenticated device profile:
        {
            "id": str,
            "device_name": str,
            "device_type": str,
            "status": "active",
            "permissions": Dict[str, bool],
            "ip_address": Optional[str],
        }
    """
    if not authorization:
        logger.warning(f"Authentication failure: Missing Authorization header on {request.url.path}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. You must provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer error=\"missing_token\""},
        )

    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        logger.warning(f"Authentication failure: Malformed Authorization header on {request.url.path}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
            headers={"WWW-Authenticate": "Bearer error=\"invalid_format\""},
        )

    # Enforce transport security on LAN/remote callers: Bearer tokens require HTTPS.
    # Only trust X-Forwarded-Proto inside managed cloud reverse proxy deployments (Render), never on direct LAN.
    raw_client_host = getattr(request.client, "host", None) if getattr(request, "client", None) else None
    client_ip = raw_client_host if isinstance(raw_client_host, str) else "unknown"
    if not LANSecurityManager.is_loopback(client_ip):
        settings = get_settings()
        scheme = request.url.scheme.lower() if hasattr(request, "url") and hasattr(request.url, "scheme") else "http"
        forwarded_proto = (
            request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
            if settings.is_cloud_deployment
            else ""
        )
        if scheme != "https" and forwarded_proto != "https":
            logger.warning(f"Insecure transport blocked: remote client {client_ip} transmitted Bearer token over unencrypted HTTP")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insecure transport: Bearer tokens cannot be transmitted over unencrypted LAN HTTP. HTTPS is required (HVK-NET-002).",
            )

    raw_token = parts[1].strip()
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now_str = datetime.now(timezone.utc).isoformat()

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, device_name, device_type, status, permissions_json, ip_address, owner_id
            FROM paired_devices
            WHERE auth_token_hash = ?
        """, (token_hash,))
        row = cur.fetchone()

        if not row:
            logger.warning(f"Authentication failure: Unknown token presented on {request.url.path}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or unrecognized device token.",
                headers={"WWW-Authenticate": "Bearer error=\"invalid_token\""},
            )

        if row["status"] != "active":
            logger.warning(f"Authentication failure: Revoked/inactive device {row['id']} on {request.url.path}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Device access is {row['status']}. Re-pairing required.",
                headers={"WWW-Authenticate": "Bearer error=\"token_revoked\""},
            )

        # Update last seen timestamp & observed client IP
        raw_client_host = getattr(request.client, "host", None) if getattr(request, "client", None) else None
        client_ip = raw_client_host if isinstance(raw_client_host, str) else row["ip_address"]
        conn.execute(
            "UPDATE paired_devices SET last_seen_at = ?, ip_address = ? WHERE id = ?",
            (now_str, client_ip, row["id"])
        )
        conn.commit()

        permissions = json.loads(row["permissions_json"]) if row["permissions_json"] else {}

        owner_id = row["owner_id"] if "owner_id" in row.keys() and row["owner_id"] else "primary_user"
        return {
            "id": row["id"],
            "device_name": row["device_name"],
            "device_type": row["device_type"],
            "status": row["status"],
            "permissions": permissions,
            "ip_address": client_ip,
            "owner_id": owner_id,
        }
    finally:
        conn.close()


def require_device_permission(permission_key: str) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """FastAPI dependency factory: Ensure authenticated device holds a specific permission."""
    def dependency(device: Dict[str, Any] = Depends(get_authenticated_device)) -> Dict[str, Any]:
        permissions = device.get("permissions", {})
        if not permissions.get(permission_key, False):
            logger.warning(f"Permission denied: Device {device.get('id')} lacks '{permission_key}'")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Device does not have permission for '{permission_key}'.",
            )
        return device
    return dependency


def verify_device_ownership(authenticated_device: Dict[str, Any], claimed_device_id: Optional[str]) -> None:
    """Validate that the claimed device_id in request matches authenticated token identity.
    
    Prevents cross-device impersonation where Device A sends mutations using Device B's ID.
    """
    if claimed_device_id and claimed_device_id.strip():
        if claimed_device_id.strip() != authenticated_device["id"]:
            logger.warning(
                f"Security block: Device ownership mismatch. Token is for {authenticated_device['id']}, "
                f"but request claimed {claimed_device_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Device ID mismatch. You cannot submit or query data for another device identity.",
            )
