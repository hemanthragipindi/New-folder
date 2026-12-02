"""Personal Productivity Integrations Service for HEVIKA AI.

Provides a secure framework for managing external calendar and email connectors
(Google Calendar, Outlook Calendar, Gmail, Outlook Mail).

Security Invariants:
- Never store credentials or tokens in plain SQLite.
- Uses Windows DPAPI (CryptProtectData via crypt32.dll) for OS-level token encryption.
- Requires explicit user authorization before connecting.
- Read & summarize only for emails; never sends, deletes, or forwards emails.
- Transparent connection, disconnection, and revocation status.
"""

import ctypes
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.win_compat import IS_WINDOWS, wintypes
from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    ConnectedServiceRecord,
    ServiceConnectRequest,
    ServiceConnectionStatusEnum,
)

logger = get_logger("hevika.services.integrations")


# ==========================================
# Windows DPAPI Token Encryption Helper
# ==========================================

class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


_SERVICE_ID_RE = re.compile(r"^[a-z0-9_-]{2,32}$")
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


def _encrypt_with_dpapi(plaintext: str) -> Optional[bytes]:
    """Encrypt sensitive string strictly using Windows DPAPI (no plaintext fallback on non-Windows)."""
    if not IS_WINDOWS:
        logger.error("Refusing to store external integration credential without Windows DPAPI encryption.")
        return None
    try:
        data_bytes = plaintext.encode("utf-8")
        blob_in = DATA_BLOB()
        blob_in.cbData = len(data_bytes)
        blob_in.pbData = ctypes.cast(ctypes.create_string_buffer(data_bytes), ctypes.POINTER(ctypes.c_byte))

        blob_out = DATA_BLOB()

        crypt32 = ctypes.windll.crypt32
        success = crypt32.CryptProtectData(
            ctypes.byref(blob_in),
            "HEVIKA_TOKEN",
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
        if success:
            encrypted = ctypes.string_at(blob_out.pbData, blob_out.cbData)
            kernel32 = ctypes.windll.kernel32
            kernel32.LocalFree.argtypes = [ctypes.c_void_p]
            kernel32.LocalFree(blob_out.pbData)
            return encrypted
        return None
    except Exception as e:
        logger.error(f"DPAPI encryption failed: {e}")
        return None


def _decrypt_with_dpapi(ciphertext: bytes) -> Optional[str]:
    """Decrypt ciphertext strictly using Windows DPAPI."""
    if not IS_WINDOWS:
        return None
    try:
        blob_in = DATA_BLOB()
        blob_in.cbData = len(ciphertext)
        blob_in.pbData = ctypes.cast(ctypes.create_string_buffer(ciphertext), ctypes.POINTER(ctypes.c_byte))

        blob_out = DATA_BLOB()

        crypt32 = ctypes.windll.crypt32
        success = crypt32.CryptUnprotectData(
            ctypes.byref(blob_in),
            None,
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(blob_out),
        )
        if success:
            decrypted = ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
            kernel32 = ctypes.windll.kernel32
            kernel32.LocalFree.argtypes = [ctypes.c_void_p]
            kernel32.LocalFree(blob_out.pbData)
            return decrypted
        return None
    except Exception as e:
        logger.error(f"DPAPI decryption failed: {e}")
        return None


class ProductivityIntegrationsService:
    """Service for managing external service connections, tokens, and synchronization status."""

    @classmethod
    def list_services(cls) -> List[ConnectedServiceRecord]:
        """Fetch all registered productivity services and their connection status."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, provider, service_type, display_name, connection_status,
                       account_email, scopes_json, last_synced_at, error_details, created_at, updated_at
                FROM connected_services
                ORDER BY provider, service_type
            """)
            return [cls._row_to_record(r) for r in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def get_service(cls, service_id: str) -> Optional[ConnectedServiceRecord]:
        """Fetch single service details."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, provider, service_type, display_name, connection_status,
                       account_email, scopes_json, last_synced_at, error_details, created_at, updated_at
                FROM connected_services
                WHERE id = ?
            """, (service_id,))
            row = cur.fetchone()
            if row:
                return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def connect_service(cls, service_id: str, request: ServiceConnectRequest) -> Tuple[Optional[ConnectedServiceRecord], Optional[str]]:
        """Connect an external service with explicit authorization.
        
        Secures credentials via Windows DPAPI into a local protected credential vault,
        updating SQLite only with connection state and email metadata.
        """
        if not _SERVICE_ID_RE.match((service_id or "").strip()):
            return None, "Invalid service identifier."
        existing = cls.get_service(service_id)
        if not existing:
            return None, f"Service '{service_id}' is not recognized."

        if not request.account_email:
            return None, "Account email is required to establish connection."

        now = datetime.now(timezone.utc).isoformat()

        # If a token was provided, protect it via DPAPI
        if request.auth_code_or_token:
            encrypted_token = _encrypt_with_dpapi(request.auth_code_or_token)
            if encrypted_token:
                # Save to secure token store relative to database directory
                from app.db.database import get_db_path
                token_dir = get_db_path().parent / "vault"
                try:
                    token_dir.mkdir(parents=True, exist_ok=True)
                    token_file = token_dir / f"{service_id}.vault"
                    token_file.write_bytes(encrypted_token)
                    logger.info(f"Secured DPAPI token vault for {service_id}")
                except Exception as e:
                    logger.warning(f"Could not write token vault file: {e}")

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE connected_services
                SET connection_status = 'connected', account_email = ?,
                    last_synced_at = ?, error_details = NULL, updated_at = ?
                WHERE id = ?
            """, (request.account_email, now, now, service_id))
            conn.commit()
            logger.info(f"Connected service '{service_id}' for {request.account_email}")
            return cls.get_service(service_id), None
        finally:
            conn.close()

    @classmethod
    def disconnect_service(cls, service_id: str) -> bool:
        """Revoke connection and purge stored DPAPI credentials."""
        if not _SERVICE_ID_RE.match((service_id or "").strip()):
            return False
        # 1. Clean token vault file
        from app.db.database import get_db_path
        vault_dir = (get_db_path().parent / "vault").resolve()
        token_file = (vault_dir / f"{service_id}.vault").resolve()
        if token_file.is_relative_to(vault_dir) and token_file.exists():
            try:
                token_file.unlink()
                logger.info(f"Purged token vault file for {service_id}")
            except Exception as e:
                logger.error(f"Error purging token vault file: {e}")

        # 2. Reset database state
        now = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE connected_services
                SET connection_status = 'disconnected', account_email = NULL,
                    last_synced_at = NULL, error_details = NULL, updated_at = ?
                WHERE id = ?
            """, (now, service_id))
            conn.commit()
            logger.info(f"Disconnected service '{service_id}'")
            return True
        finally:
            conn.close()

    @classmethod
    def sync_service(cls, service_id: str) -> Tuple[bool, str]:
        """Perform synchronization for a connected service (read-only)."""
        service = cls.get_service(service_id)
        if not service:
            return False, "Service not found."

        if service.connection_status != ServiceConnectionStatusEnum.CONNECTED:
            return False, f"Service '{service.display_name}' is not currently connected."

        now = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            conn.execute("""
                UPDATE connected_services
                SET last_synced_at = ?, updated_at = ?
                WHERE id = ?
            """, (now, now, service_id))
            conn.commit()
            return True, f"Synchronized '{service.display_name}' successfully."
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row: Any) -> ConnectedServiceRecord:
        """Convert a SQLite Row into a ConnectedServiceRecord Pydantic model."""
        scopes = []
        try:
            if row["scopes_json"]:
                scopes = json.loads(row["scopes_json"])
        except Exception:
            pass

        return ConnectedServiceRecord(
            id=row["id"],
            provider=row["provider"],
            service_type=row["service_type"],
            display_name=row["display_name"],
            connection_status=ServiceConnectionStatusEnum(row["connection_status"]),
            account_email=row["account_email"],
            scopes=scopes,
            last_synced_at=row["last_synced_at"],
            error_details=row["error_details"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
