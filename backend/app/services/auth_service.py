"""Account authentication, cryptographic sessions, and device ownership service for HEVIKA AI."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import begin_immediate_transaction, get_connection

logger = get_logger("hevika.services.auth")

SESSION_TTL_DAYS = 30
EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
# Constant dummy scrypt digest matching format "<salt>$<hex>" to equalize timing on unknown-email login attempts
_DUMMY_PASSWORD_HASH = "0123456789abcdef0123456789abcdef$" + ("0" * 128)


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a 16-byte cryptographic salt."""
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=64,
    )
    return f"scrypt${salt}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash using constant-time comparison."""
    try:
        parts = stored_hash.split("$")
        if len(parts) != 3 or parts[0] != "scrypt":
            return False
        _, salt, expected_hex = parts
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=16384,
            r=8,
            p=1,
            dklen=64,
        )
        return hmac.compare_digest(derived.hex(), expected_hex)
    except Exception:
        return False


def hash_session_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a session Bearer token."""
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


class AuthService:
    """Manages user accounts, sessions, and owned client devices."""

    @classmethod
    def register_user(
        cls,
        email: str,
        password: str,
        display_name: str,
        device_name: str = "HEVIKA Client",
        device_type: str = "windows",
        platform: Optional[str] = None,
        app_version: Optional[str] = None,
        user_agent: Optional[str] = None,
        access_code: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        ok, _, msg, payload = cls.register_user_with_status(
            email=email,
            password=password,
            display_name=display_name,
            device_name=device_name,
            device_type=device_type,
            platform=platform,
            app_version=app_version,
            user_agent=user_agent,
            access_code=access_code,
            ip_address=ip_address,
        )
        return ok, msg, payload

    @classmethod
    def register_user_with_status(
        cls,
        email: str,
        password: str,
        display_name: str,
        device_name: str = "HEVIKA Client",
        device_type: str = "windows",
        platform: Optional[str] = None,
        app_version: Optional[str] = None,
        user_agent: Optional[str] = None,
        access_code: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        """Register a new user account only after atomically claiming a valid registration access code."""
        norm_email = email.strip().lower()
        if not EMAIL_REGEX.match(norm_email):
            return False, 400, "Please provide a valid email address.", None
        if len(password.strip()) < 8:
            return False, 400, "Password must be at least 8 non-whitespace characters long.", None
        clean_name = display_name.strip()
        if not clean_name:
            return False, 400, "Display name is required.", None
        if not (access_code or "").strip():
            return False, 400, "Registration requires a valid admin-generated access code.", None

        from app.services.access_code_service import AccessCodeService

        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=SESSION_TTL_DAYS)).isoformat()

        conn = get_connection()
        try:
            begin_immediate_transaction(conn)

            existing = conn.execute(
                "SELECT id FROM users WHERE email = ?", (norm_email,)
            ).fetchone()
            if existing:
                conn.rollback()
                return False, 409, "An account with this email already exists.", None

            code_ok, code_status, code_msg, claim_meta = AccessCodeService.validate_and_claim_registration_code_tx(
                conn,
                raw_code=access_code,
                new_user_email=norm_email,
                ip_address=ip_address,
                now=now,
            )
            if not code_ok or not claim_meta:
                conn.rollback()
                return False, code_status, code_msg, None

            user_id = f"usr_{secrets.token_hex(8)}"
            pw_hash = hash_password(password)
            try:
                conn.execute(
                    """
                    INSERT INTO users (id, email, display_name, password_hash, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (user_id, norm_email, clean_name[:80], pw_hash, now_iso, now_iso),
                )
            except Exception as exc:
                conn.rollback()
                if "unique" in str(exc).lower() or "constraint" in str(exc).lower():
                    return False, 409, "An account with this email already exists.", None
                raise

            device_id = f"dev_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO registered_devices (id, user_id, device_name, device_type, platform, app_version, created_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device_id,
                    user_id,
                    (device_name or "HEVIKA Client").strip()[:64],
                    device_type.strip().lower()[:24],
                    (platform or "")[:64],
                    (app_version or "0.4.0")[:24],
                    now_iso,
                    now_iso,
                ),
            )

            raw_token = f"hevika_usr_{secrets.token_urlsafe(32)}"
            token_hash = hash_session_token(raw_token)
            session_id = f"sess_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO user_sessions (id, user_id, device_id, token_hash, created_at, expires_at, last_used_at, user_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, user_id, device_id, token_hash, now_iso, expires_iso, now_iso, (user_agent or "")[:180]),
            )

            AccessCodeService.finalize_registration_redemption_tx(
                conn,
                claim_meta=claim_meta,
                new_user_id=user_id,
                new_user_email=norm_email,
                ip_address=ip_address,
                now_iso=now_iso,
            )

            conn.commit()

            logger.info(f"Registered new user {user_id} with initial device {device_id} via registration code {claim_meta['code_prefix']}")
            return True, 201, "Account created successfully.", {
                "access_token": raw_token,
                "token_type": "bearer",
                "expires_at": expires_iso,
                "session_id": session_id,
                "device_id": device_id,
                "user": {
                    "id": user_id,
                    "email": norm_email,
                    "display_name": clean_name[:80],
                    "created_at": now_iso,
                },
            }
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    @classmethod
    def login_user(
        cls,
        email: str,
        password: str,
        device_id: Optional[str] = None,
        device_name: str = "HEVIKA Client",
        device_type: str = "windows",
        platform: Optional[str] = None,
        app_version: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Authenticate an existing user, attach/register their device, and issue session token."""
        norm_email = email.strip().lower()
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(days=SESSION_TTL_DAYS)).isoformat()

        conn = get_connection()
        try:
            user_row = conn.execute(
                "SELECT id, email, display_name, password_hash, status, created_at FROM users WHERE email = ?",
                (norm_email,),
            ).fetchone()

            if not user_row:
                # Equalize scrypt verification CPU work to mitigate account enumeration timing side-channels
                verify_password(password, _DUMMY_PASSWORD_HASH)
                return False, "Invalid email or password.", None
            if not verify_password(password, user_row["password_hash"]):
                return False, "Invalid email or password.", None
            if user_row["status"] != "active":
                return False, "Invalid email or password.", None

            user_id = user_row["id"]
            assigned_device_id = None

            if device_id:
                existing_dev = conn.execute(
                    "SELECT id FROM registered_devices WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
                    (device_id, user_id),
                ).fetchone()
                if existing_dev:
                    assigned_device_id = existing_dev["id"]
                    conn.execute(
                        "UPDATE registered_devices SET last_seen_at = ?, app_version = COALESCE(?, app_version) WHERE id = ?",
                        (now_iso, app_version, assigned_device_id),
                    )

            if not assigned_device_id:
                assigned_device_id = f"dev_{secrets.token_hex(8)}"
                conn.execute(
                    """
                    INSERT INTO registered_devices (id, user_id, device_name, device_type, platform, app_version, created_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assigned_device_id,
                        user_id,
                        (device_name or "HEVIKA Client").strip()[:64],
                        device_type.strip().lower()[:24],
                        (platform or "")[:64],
                        (app_version or "0.4.0")[:24],
                        now_iso,
                        now_iso,
                    ),
                )

            raw_token = f"hevika_usr_{secrets.token_urlsafe(32)}"
            token_hash = hash_session_token(raw_token)
            session_id = f"sess_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO user_sessions (id, user_id, device_id, token_hash, created_at, expires_at, last_used_at, user_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, user_id, assigned_device_id, token_hash, now_iso, expires_iso, now_iso, (user_agent or "")[:180]),
            )
            conn.commit()

            return True, "Signed in successfully.", {
                "access_token": raw_token,
                "token_type": "bearer",
                "expires_at": expires_iso,
                "session_id": session_id,
                "device_id": assigned_device_id,
                "user": {
                    "id": user_id,
                    "email": user_row["email"],
                    "display_name": user_row["display_name"],
                    "created_at": user_row["created_at"],
                },
            }
        finally:
            conn.close()

    @classmethod
    def authenticate_session(cls, raw_token: str) -> Optional[Dict[str, Any]]:
        """Validate a user session Bearer token and return user + session metadata."""
        if not raw_token:
            return None
        token_hash = hash_session_token(raw_token)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT s.id AS session_id, s.user_id, s.device_id, s.expires_at, s.revoked_at,
                       u.email, u.display_name, u.status AS user_status, u.created_at AS user_created_at,
                       d.revoked_at AS device_revoked_at
                FROM user_sessions s
                JOIN users u ON u.id = s.user_id
                LEFT JOIN registered_devices d ON d.id = s.device_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            if row["revoked_at"] is not None or row["device_revoked_at"] is not None or row["user_status"] != "active":
                return None
            try:
                exp = datetime.fromisoformat(row["expires_at"])
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp <= now:
                    return None
            except Exception:
                return None

            conn.execute("UPDATE user_sessions SET last_used_at = ? WHERE id = ?", (now_iso, row["session_id"]))
            if row["device_id"]:
                conn.execute("UPDATE registered_devices SET last_seen_at = ? WHERE id = ?", (now_iso, row["device_id"]))
            conn.commit()

            return {
                "user_id": row["user_id"],
                "email": row["email"],
                "display_name": row["display_name"],
                "session_id": row["session_id"],
                "device_id": row["device_id"],
                "created_at": row["user_created_at"],
            }
        finally:
            conn.close()

    @classmethod
    def revoke_session(cls, session_id: str, user_id: str) -> bool:
        """Revoke a session owned by user_id."""
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.execute(
                "UPDATE user_sessions SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
                (now_iso, session_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @classmethod
    def list_user_devices(cls, user_id: str) -> List[Dict[str, Any]]:
        """List active registered devices belonging strictly to user_id."""
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, user_id, device_name, device_type, platform, app_version, created_at, last_seen_at
                FROM registered_devices
                WHERE user_id = ? AND revoked_at IS NULL
                ORDER BY last_seen_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    @classmethod
    def register_device_for_user(
        cls,
        user_id: str,
        device_name: str,
        device_type: str = "windows",
        platform: Optional[str] = None,
        app_version: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register an additional owned device under user_id."""
        now_iso = datetime.now(timezone.utc).isoformat()
        device_id = f"dev_{secrets.token_hex(8)}"
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO registered_devices (id, user_id, device_name, device_type, platform, app_version, created_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    device_id,
                    user_id,
                    (device_name or "HEVIKA Client").strip()[:64],
                    device_type.strip().lower()[:24],
                    (platform or "")[:64],
                    (app_version or "0.4.0")[:24],
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()
            return {
                "id": device_id,
                "user_id": user_id,
                "device_name": (device_name or "HEVIKA Client").strip()[:64],
                "device_type": device_type.strip().lower()[:24],
                "platform": platform or "",
                "app_version": app_version or "0.4.0",
                "created_at": now_iso,
                "last_seen_at": now_iso,
            }
        finally:
            conn.close()

    @classmethod
    def remove_user_device(cls, device_id: str, user_id: str) -> bool:
        """Remove a device owned by user_id and revoke all its active sessions."""
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.execute(
                "UPDATE registered_devices SET revoked_at = ? WHERE id = ? AND user_id = ? AND revoked_at IS NULL",
                (now_iso, device_id, user_id),
            )
            if cur.rowcount == 0:
                return False
            conn.execute(
                "UPDATE user_sessions SET revoked_at = ? WHERE device_id = ? AND user_id = ? AND revoked_at IS NULL",
                (now_iso, device_id, user_id),
            )
            conn.commit()
            return True
        finally:
            conn.close()

    @classmethod
    def list_user_sessions(cls, user_id: str) -> List[Dict[str, Any]]:
        """List active sessions belonging strictly to user_id (never returning token hashes)."""
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, device_id, created_at, expires_at, last_used_at, user_agent
                FROM user_sessions
                WHERE user_id = ? AND revoked_at IS NULL
                ORDER BY last_used_at DESC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
