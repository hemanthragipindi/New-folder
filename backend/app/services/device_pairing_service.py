"""Device Pairing Service for HEVIKA Phase 9.

Implements zero-trust cryptographic pairing between Windows Desktop and Android companion.
Features:
- Single-use 6-digit PIN and cryptographic QR token.
- Automatic session expiry (5 minutes).
- Mutual confirmation with desktop-side user approval.
- SHA-256 hashed bearer tokens stored in SQLite.
- Instant revocation capability.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
import socket
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.cross_device import (
    DeviceStatusEnum,
    DeviceTypeEnum,
    PairedDeviceItem,
    PairingClientStatusResponse,
    PairingStartResponse,
    PendingPairingRequest,
)

logger = get_logger("hevika.services.device_pairing")

SESSION_TTL_SECONDS = 300  # 5 minutes


class DevicePairingService:
    """Manages secure pairing ceremonies and authenticated mobile devices."""

    @classmethod
    def _get_local_ips(cls) -> List[str]:
        """Discover available LAN IP addresses for mobile connectivity."""
        ips = ["127.0.0.1"]
        try:
            # Query external interface through dummy UDP socket without sending packets
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.5)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
            if lan_ip not in ips:
                ips.insert(0, lan_ip)
        except Exception:
            pass

        # Also get all socket addresses from hostname
        try:
            host_ips = socket.gethostbyname_ex(socket.gethostname())[2]
            for ip in host_ips:
                if not ip.startswith("127.") and ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
        return ips

    @classmethod
    def start_pairing_session(cls, owner_id: str = "primary_user") -> PairingStartResponse:
        """Initialize a new pairing ceremony on Windows desktop."""
        cls.cleanup_expired_sessions()
        clean_owner = (owner_id or "primary_user").strip() or "primary_user"
        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        # Generate 6-digit numeric PIN
        session_code = f"{secrets.randbelow(900000) + 100000}"
        qr_token = secrets.token_urlsafe(32)

        now_dt = datetime.now(timezone.utc)
        expires_dt = now_dt + timedelta(seconds=SESSION_TTL_SECONDS)
        now_str = now_dt.isoformat()
        expires_str = expires_dt.isoformat()

        from app.core.security import LANSecurityManager
        from app.services.lan_tls_service import LanTlsService
        lan_active = LANSecurityManager.is_lan_access_enabled()
        cert_fingerprint = LanTlsService.get_certificate_fingerprint()

        if lan_active:
            local_ips = cls._get_local_ips()
            server_urls = [f"https://{ip}:8000" for ip in local_ips]
            primary_server = server_urls[0] if server_urls else "https://127.0.0.1:8000"
        else:
            server_urls = ["http://127.0.0.1:8000"]
            primary_server = "http://127.0.0.1:8000"

        qr_payload = f"hevika://pair?session={session_id}&code={session_code}&token={qr_token}&server={primary_server}&fp={cert_fingerprint}"

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO pairing_sessions (
                    id, session_code, qr_token, status, expires_at, created_at, client_metadata_json, owner_id
                ) VALUES (?, ?, ?, 'pending', ?, ?, '{}', ?)
            """, (session_id, session_code, qr_token, expires_str, now_str, clean_owner))
            conn.commit()
            logger.info(f"Started pairing ceremony session {session_id}")
        finally:
            conn.close()

        return PairingStartResponse(
            session_id=session_id,
            session_code=session_code,
            qr_token=qr_token,
            qr_payload=qr_payload,
            expires_at=expires_str,
            server_urls=server_urls,
            cert_fingerprint=cert_fingerprint,
        )

    @classmethod
    def request_pairing(
        cls,
        session_code: str,
        qr_token: str,
        device_name: str,
        device_type: DeviceTypeEnum = DeviceTypeEnum.ANDROID,
        device_model: Optional[str] = None,
        os_version: Optional[str] = None,
        public_key: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[str]]:
        """Process mobile pairing request submitted via QR scan or manual PIN."""
        cls.cleanup_expired_sessions()
        now_str = datetime.now(timezone.utc).isoformat()
        clean_code = (session_code or "").strip()
        clean_qr = (qr_token or "").strip()
        conn = get_connection()
        try:
            cur = conn.cursor()
            if clean_qr and clean_qr.lower() != "manual" and clean_code:
                cur.execute("""
                    SELECT id, session_code, qr_token, status, expires_at 
                    FROM pairing_sessions 
                    WHERE session_code = ? AND qr_token = ? AND status = 'pending' AND expires_at > ?
                """, (clean_code, clean_qr, now_str))
            elif clean_qr and clean_qr.lower() != "manual":
                cur.execute("""
                    SELECT id, session_code, qr_token, status, expires_at 
                    FROM pairing_sessions 
                    WHERE qr_token = ? AND status = 'pending' AND expires_at > ?
                """, (clean_qr, now_str))
            elif clean_code:
                cur.execute("""
                    SELECT id, session_code, qr_token, status, expires_at 
                    FROM pairing_sessions 
                    WHERE session_code = ? AND status = 'pending' AND expires_at > ?
                """, (clean_code, now_str))
            else:
                return False, "Invalid, expired, or already used pairing session code.", None
            row = cur.fetchone()

            if not row:
                return False, "Invalid, expired, or already used pairing session code.", None

            session_id = row["id"]
            client_data = {
                "device_name": device_name,
                "device_type": device_type.value if hasattr(device_type, "value") else str(device_type),
                "device_model": device_model or "Android Device",
                "os_version": os_version or "Android",
                "public_key": public_key,
                "metadata": metadata or {},
                "ip_address": ip_address,
                "requested_at": now_str,
            }

            conn.execute("""
                UPDATE pairing_sessions
                SET status = 'awaiting_approval',
                    client_metadata_json = ?
                WHERE id = ?
            """, (json.dumps(client_data), session_id))
            conn.commit()
            logger.info(f"Pairing request received for session {session_id} from {device_name} ({ip_address})")
            return True, "Pairing request sent. Awaiting approval on Windows desktop.", session_id
        finally:
            conn.close()

    @classmethod
    def get_pending_requests(cls, owner_id: Optional[str] = None) -> List[PendingPairingRequest]:
        """List active pairing requests awaiting desktop user approval."""
        cls.cleanup_expired_sessions()
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        pending = []
        try:
            cur = conn.cursor()
            if owner_id:
                cur.execute("""
                    SELECT id, session_code, expires_at, created_at, client_metadata_json
                    FROM pairing_sessions
                    WHERE status = 'awaiting_approval' AND expires_at > ? AND owner_id = ?
                    ORDER BY created_at DESC
                """, (now_str, owner_id))
            else:
                cur.execute("""
                    SELECT id, session_code, expires_at, created_at, client_metadata_json
                    FROM pairing_sessions
                    WHERE status = 'awaiting_approval' AND expires_at > ?
                    ORDER BY created_at DESC
                """, (now_str,))
            rows = cur.fetchall()
            for r in rows:
                meta = json.loads(r["client_metadata_json"] or "{}")
                pending.append(PendingPairingRequest(
                    session_id=r["id"],
                    session_code=r["session_code"],
                    device_name=meta.get("device_name", "Android Device"),
                    device_type=meta.get("device_type", "android"),
                    device_model=meta.get("device_model"),
                    os_version=meta.get("os_version"),
                    ip_address=meta.get("ip_address"),
                    created_at=r["created_at"],
                    expires_at=r["expires_at"],
                ))
            return pending
        finally:
            conn.close()

    @classmethod
    def decide_pairing(
        cls,
        session_id: str,
        approved: bool,
        permissions: Optional[Dict[str, bool]] = None,
        owner_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Approve or reject a pending pairing session on desktop."""
        cls.cleanup_expired_sessions()
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, status, client_metadata_json, expires_at, owner_id
                FROM pairing_sessions
                WHERE id = ?
            """, (session_id,))
            row = cur.fetchone()
            if not row:
                return False, f"Pairing session {session_id} not found."

            session_owner = row["owner_id"] if "owner_id" in row.keys() and row["owner_id"] else "primary_user"
            if owner_id and session_owner != owner_id:
                logger.warning(f"Security block: cross-account pairing approval blocked for session {session_id}")
                return False, "Access denied: cannot approve or reject another user's pairing session."

            if row["status"] != "awaiting_approval":
                return False, f"Session is in '{row['status']}' state, cannot approve/reject."

            meta = json.loads(row["client_metadata_json"] or "{}")

            if not approved:
                conn.execute("""
                    UPDATE pairing_sessions
                    SET status = 'rejected'
                    WHERE id = ?
                """, (session_id,))
                conn.commit()
                logger.info(f"Desktop rejected pairing session {session_id}")
                return True, "Pairing request rejected."

            # Approved: Generate device ID and bearer token bound to desktop owner
            device_id = f"dev_{uuid.uuid4().hex[:12]}"
            raw_token = f"hvk_dev_{secrets.token_hex(24)}"
            token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

            perms = permissions or {
                "chat": True,
                "tasks": True,
                "memories": True,
                "workflows_approve": True,
                "workflows_view": True,
                "notifications": True,
            }

            conn.execute("""
                INSERT INTO paired_devices (
                    id, device_name, device_type, public_key, auth_token_hash,
                    paired_at, last_seen_at, status, permissions_json,
                    ip_address, device_model, os_version, owner_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
            """, (
                device_id,
                meta.get("device_name", "Android Companion"),
                meta.get("device_type", "android"),
                meta.get("public_key"),
                token_hash,
                now_str,
                now_str,
                json.dumps(perms),
                meta.get("ip_address"),
                meta.get("device_model", "Android"),
                meta.get("os_version", "Android"),
                session_owner,
            ))

            # Store the raw token ephemerally in the session so mobile can fetch it once
            meta["device_id"] = device_id
            meta["auth_token"] = raw_token
            conn.execute("""
                UPDATE pairing_sessions
                SET status = 'approved',
                    client_metadata_json = ?
                WHERE id = ?
            """, (json.dumps(meta), session_id))
            conn.commit()
            logger.info(f"Desktop approved device pairing: {device_id} ({meta.get('device_name')})")
            return True, "Device paired successfully."
        finally:
            conn.close()

    @classmethod
    def check_pairing_status(cls, session_id: str) -> PairingClientStatusResponse:
        """Polled by mobile while awaiting desktop approval."""
        cls.cleanup_expired_sessions()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, status, client_metadata_json, expires_at 
                FROM pairing_sessions 
                WHERE id = ?
            """, (session_id,))
            row = cur.fetchone()
            if not row:
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="expired",
                    message="Pairing session does not exist or expired.",
                )

            status = row["status"]
            meta = json.loads(row["client_metadata_json"] or "{}")

            if status in ("expired", "cancelled"):
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="expired",
                    message="Pairing session has expired or been cancelled.",
                )

            if status == "approved":
                token = meta.pop("auth_token", None)
                dev_id = meta.get("device_id")
                # Purge plaintext bearer token after single-time delivery so polling/replay cannot leak it again
                conn.execute("""
                    UPDATE pairing_sessions
                    SET status = 'completed',
                        client_metadata_json = ?
                    WHERE id = ?
                """, (json.dumps(meta), session_id))
                conn.commit()
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="approved",
                    device_id=dev_id,
                    auth_token=token,
                    message="Pairing approved by Windows desktop.",
                )
            elif status == "completed":
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="completed",
                    device_id=meta.get("device_id"),
                    auth_token=None,
                    message="Pairing token was already delivered to the paired device.",
                )
            elif status == "rejected":
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="rejected",
                    message="Pairing was rejected by the Windows desktop user.",
                )
            elif status == "awaiting_approval":
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="pending_approval",
                    message="Awaiting user confirmation on Windows desktop...",
                )
            else:
                return PairingClientStatusResponse(
                    session_id=session_id,
                    status="pending",
                    message="Waiting for pairing request submission.",
                )
        finally:
            conn.close()

    @classmethod
    def cancel_pairing_session(cls, session_id: str, owner_id: Optional[str] = None) -> Tuple[bool, str]:
        """Cancel an open pending/awaiting pairing ceremony on desktop."""
        conn = get_connection()
        try:
            row = conn.execute("SELECT id, status, owner_id FROM pairing_sessions WHERE id = ?", (session_id,)).fetchone()
            if not row:
                return False, "Pairing session not found."
            session_owner = row["owner_id"] if "owner_id" in row.keys() and row["owner_id"] else "primary_user"
            if owner_id and session_owner != owner_id:
                return False, "Access denied: cannot cancel another account's pairing session."
            if row["status"] in ("pending", "awaiting_approval"):
                conn.execute("UPDATE pairing_sessions SET status = 'cancelled' WHERE id = ?", (session_id,))
                conn.commit()
            return True, "Pairing session cancelled."
        finally:
            conn.close()

    @classmethod
    def list_paired_devices(cls, owner_id: Optional[str] = None) -> List[PairedDeviceItem]:
        """List all active and historical paired companion devices."""
        conn = get_connection()
        devices = []
        try:
            cur = conn.cursor()
            if owner_id:
                cur.execute("""
                    SELECT id, device_name, device_type, device_model, os_version,
                           ip_address, status, paired_at, last_seen_at, permissions_json
                    FROM paired_devices
                    WHERE owner_id = ?
                    ORDER BY paired_at DESC
                """, (owner_id,))
            else:
                cur.execute("""
                    SELECT id, device_name, device_type, device_model, os_version,
                           ip_address, status, paired_at, last_seen_at, permissions_json
                    FROM paired_devices
                    ORDER BY paired_at DESC
                """)
            rows = cur.fetchall()
            for r in rows:
                devices.append(PairedDeviceItem(
                    id=r["id"],
                    device_name=r["device_name"],
                    device_type=r["device_type"],
                    device_model=r["device_model"],
                    os_version=r["os_version"],
                    ip_address=r["ip_address"],
                    status=DeviceStatusEnum(r["status"]) if r["status"] in DeviceStatusEnum._value2member_map_ else DeviceStatusEnum.ACTIVE,
                    paired_at=r["paired_at"],
                    last_seen_at=r["last_seen_at"],
                    permissions=json.loads(r["permissions_json"] or "{}"),
                ))
            return devices
        finally:
            conn.close()

    @classmethod
    def revoke_device(cls, device_id: str, owner_id: Optional[str] = None) -> bool:
        """Revoke a paired device, immediately terminating access."""
        conn = get_connection()
        try:
            if owner_id:
                cur = conn.execute("""
                    UPDATE paired_devices
                    SET status = 'revoked'
                    WHERE id = ? AND owner_id = ?
                """, (device_id, owner_id))
            else:
                cur = conn.execute("""
                    UPDATE paired_devices
                    SET status = 'revoked'
                    WHERE id = ?
                """, (device_id,))
            conn.commit()
            if cur.rowcount == 0:
                return False
            logger.info(f"Revoked mobile device {device_id}")
            return True
        finally:
            conn.close()

    @classmethod
    def rotate_device_token(cls, device_id: str) -> Tuple[bool, str, Optional[str]]:
        """Rotate bearer token for an active paired companion device, invalidating the previous token."""
        raw_token = f"hvk_dev_{secrets.token_hex(24)}"
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, status FROM paired_devices WHERE id = ?", (device_id,))
            row = cur.fetchone()
            if not row:
                return False, f"Device '{device_id}' not found.", None
            if row["status"] != "active":
                return False, f"Cannot rotate token for {row['status']} device.", None

            conn.execute(
                "UPDATE paired_devices SET auth_token_hash = ?, last_seen_at = ? WHERE id = ?",
                (token_hash, now_str, device_id),
            )
            conn.commit()
            logger.info(f"Rotated bearer token for device {device_id}")
            return True, "Device bearer token successfully rotated.", raw_token
        finally:
            conn.close()

    @classmethod
    def authenticate_device(cls, auth_token: str) -> Optional[Dict[str, Any]]:
        """Verify device bearer token and update last_seen_at timestamp."""
        if not auth_token:
            return None
        token_hash = hashlib.sha256(auth_token.strip().encode("utf-8")).hexdigest()
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, device_name, device_type, status, permissions_json, owner_id
                FROM paired_devices
                WHERE auth_token_hash = ? AND status = 'active'
            """, (token_hash,))
            row = cur.fetchone()
            if not row:
                return None

            conn.execute("UPDATE paired_devices SET last_seen_at = ? WHERE id = ?", (now_str, row["id"]))
            conn.commit()

            owner_id = row["owner_id"] if "owner_id" in row.keys() and row["owner_id"] else "primary_user"
            return {
                "id": row["id"],
                "device_name": row["device_name"],
                "device_type": row["device_type"],
                "owner_id": owner_id,
                "permissions": json.loads(row["permissions_json"] or "{}"),
            }
        finally:
            conn.close()

    @classmethod
    def cleanup_expired_sessions(cls) -> None:
        """Mark stale pairing ceremonies as expired."""
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE pairing_sessions
                SET status = 'expired'
                WHERE status IN ('pending', 'awaiting_approval') AND expires_at < ?
            """, (now_str,))
            conn.commit()
        except Exception:
            pass
        finally:
            conn.close()
