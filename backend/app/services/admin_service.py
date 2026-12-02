"""Server-side Admin Authentication, RBAC, User/Device Governance & Audit Logging Service."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from app.config import get_settings
from app.core.logging import get_logger, redact_sensitive_text
from app.db.database import begin_immediate_transaction, check_database_health, get_connection
from app.services.auth_service import EMAIL_REGEX, AuthService, hash_password, hash_session_token, verify_password

logger = get_logger("hevika.services.admin")

ADMIN_TOKEN_PREFIX = "hvk_adm_"
# Full CPU-cost scrypt dummy hash (3-part scrypt$<salt>$<64-byte hex>) to prevent timing enumeration
_DUMMY_ADMIN_PASSWORD_HASH = f"scrypt$0123456789abcdef0123456789abcdef${'0' * 128}"

ADMIN_ROLES: Tuple[str, ...] = ("super_admin", "admin", "support", "viewer")

# Explicit server-side RBAC capability matrix (never trust client-supplied role claims)
ROLE_PERMISSIONS: Dict[str, FrozenSet[str]] = {
    "super_admin": frozenset({
        "dashboard:view",
        "users:view",
        "users:suspend",
        "codes:view",
        "codes:create",
        "codes:revoke",
        "devices:view",
        "devices:revoke",
        "devices:revoke_any",
        "admins:manage",
        "audit:view",
        "audit:view_sensitive",
        "settings:manage",
    }),
    "admin": frozenset({
        "dashboard:view",
        "users:view",
        "users:suspend",
        "codes:view",
        "codes:create",
        "codes:revoke",
        "devices:view",
        "devices:revoke",
        "audit:view",
    }),
    "support": frozenset({
        "dashboard:view",
        "users:view",
        "codes:view",
        "devices:view",
        "devices:revoke",
        "audit:view",
    }),
    "viewer": frozenset({
        "dashboard:view",
        "users:view",
        "devices:view",
        "audit:view",
    }),
}

ROLE_MATRIX_DISPLAY: List[Dict[str, str]] = [
    {"capability": "View dashboard", "super_admin": "Yes", "admin": "Yes", "support": "Yes", "viewer": "Yes"},
    {"capability": "View users", "super_admin": "Yes", "admin": "Yes", "support": "Yes", "viewer": "Yes"},
    {"capability": "Suspend / reactivate users", "super_admin": "Yes", "admin": "Yes", "support": "No", "viewer": "No"},
    {"capability": "Manage access codes", "super_admin": "Yes", "admin": "Yes", "support": "Limited (Read-Only)", "viewer": "No"},
    {"capability": "Revoke devices", "super_admin": "Yes", "admin": "Yes", "support": "Limited (Non-Admin Users)", "viewer": "No"},
    {"capability": "Manage administrators", "super_admin": "Yes", "admin": "No", "support": "No", "viewer": "No"},
    {"capability": "View audit logs", "super_admin": "Yes", "admin": "Yes", "support": "Limited (Operational)", "viewer": "Limited (Summary)"},
    {"capability": "Change system settings", "super_admin": "Yes", "admin": "No", "support": "No", "viewer": "No"},
]

SENSITIVE_AUDIT_KEYS = frozenset({
    "password",
    "password_hash",
    "token",
    "auth_token",
    "access_token",
    "admin_token",
    "bootstrap_token",
    "x_admin_secret",
    "secret",
    "raw_code",
    "plaintext_code",
    "code",
})


def _sanitize_audit_details(details: Optional[Dict[str, Any]]) -> str:
    """Recursively strip secrets/tokens/raw codes before writing admin_audit_logs."""
    def _clean(obj: Any) -> Any:
        if isinstance(obj, dict):
            cleaned: Dict[str, Any] = {}
            for k, v in obj.items():
                kl = str(k).strip().lower()
                if kl in SENSITIVE_AUDIT_KEYS or "secret" in kl or "token" in kl or "password" in kl:
                    cleaned[str(k)] = "[REDACTED]"
                else:
                    cleaned[str(k)] = _clean(v)
            return cleaned
        if isinstance(obj, list):
            return [_clean(item) for item in obj]
        if isinstance(obj, str):
            return redact_sensitive_text(obj)[:500]
        return obj

    return json.dumps(_clean(details or {}))


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


class AdminService:
    """Handles administrator authentication, RBAC verification, dashboard stats, user/device governance, and audits."""

    @classmethod
    def has_permission(cls, role: str, permission: str) -> bool:
        return permission in ROLE_PERMISSIONS.get(role, frozenset())

    @classmethod
    def get_permissions_for_role(cls, role: str) -> List[str]:
        return sorted(ROLE_PERMISSIONS.get(role, frozenset()))

    @classmethod
    def record_audit_event(
        cls,
        *,
        action: str,
        target_type: str,
        target_id: Optional[str] = None,
        success: bool = True,
        actor_admin_id: Optional[str] = None,
        actor_user_id: Optional[str] = None,
        actor_email: Optional[str] = None,
        actor_role: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        conn: Any = None,
    ) -> str:
        """Persist an immutable sanitized audit log event."""
        audit_id = f"aud_{secrets.token_hex(10)}"
        now_iso = _iso_now()
        details_json = _sanitize_audit_details(details)
        own_conn = conn is None
        db = conn or get_connection()
        try:
            db.execute(
                """
                INSERT INTO admin_audit_logs (
                    id, actor_admin_id, actor_user_id, actor_email, actor_role,
                    action, target_type, target_id, success, details_json, ip_address, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    actor_admin_id,
                    actor_user_id,
                    (actor_email or "")[:120] or None,
                    actor_role,
                    action[:80],
                    target_type[:64],
                    target_id,
                    1 if success else 0,
                    details_json,
                    (ip_address or "")[:64] or None,
                    now_iso,
                ),
            )
            if own_conn:
                db.commit()
            return audit_id
        finally:
            if own_conn:
                db.close()

    @classmethod
    def sync_env_admin_account(cls) -> Optional[Dict[str, Any]]:
        """Provision or update the primary super_admin account directly from server .env credentials.

        Activated only when ADMIN_EMAIL (or ADMIN_BOOTSTRAP_EMAIL) and ADMIN_PASSWORD are both configured.
        Never stores plaintext passwords in DB or logs.
        """
        settings = get_settings()
        raw_email = (settings.ADMIN_EMAIL or settings.ADMIN_BOOTSTRAP_EMAIL or "").strip().lower()
        raw_password = (settings.ADMIN_PASSWORD or "").strip()
        if not raw_email or not raw_password:
            return None
        if not EMAIL_REGEX.match(raw_email):
            logger.warning("ADMIN_EMAIL in environment configuration is not a valid email address; skipping sync.")
            return None
        if len(raw_password) < 8:
            logger.warning("ADMIN_PASSWORD in environment configuration must be at least 8 characters; skipping sync.")
            return None

        display_name = (settings.ADMIN_DISPLAY_NAME or "HEVIKA Super Admin").strip()[:80] or "HEVIKA Super Admin"
        now_iso = _iso_now()
        conn = get_connection()
        try:
            begin_immediate_transaction(conn)
            user_row = conn.execute(
                "SELECT id, display_name, password_hash, status FROM users WHERE email = ?",
                (raw_email,),
            ).fetchone()

            if user_row:
                user_id = user_row["id"]
                pw_matches = verify_password(raw_password, user_row["password_hash"])
                if not pw_matches or user_row["status"] != "active" or user_row["display_name"] != display_name:
                    new_hash = user_row["password_hash"] if pw_matches else hash_password(raw_password)
                    conn.execute(
                        """
                        UPDATE users
                        SET display_name = ?, password_hash = ?, status = 'active', updated_at = ?
                        WHERE id = ?
                        """,
                        (display_name, new_hash, now_iso, user_id),
                    )
            else:
                user_id = f"usr_{secrets.token_hex(8)}"
                pw_hash = hash_password(raw_password)
                conn.execute(
                    """
                    INSERT INTO users (id, email, display_name, password_hash, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (user_id, raw_email, display_name, pw_hash, now_iso, now_iso),
                )

            admin_row = conn.execute(
                "SELECT id, role, is_active FROM admin_users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            if admin_row:
                admin_id = admin_row["id"]
                if admin_row["role"] != "super_admin" or not bool(admin_row["is_active"]):
                    conn.execute(
                        """
                        UPDATE admin_users
                        SET role = 'super_admin', is_active = 1, granted_by = 'env_config', updated_at = ?
                        WHERE id = ?
                        """,
                        (now_iso, admin_id),
                    )
            else:
                admin_id = f"adm_{secrets.token_hex(8)}"
                conn.execute(
                    """
                    INSERT INTO admin_users (id, user_id, role, is_active, granted_by, notes, created_at, updated_at)
                    VALUES (?, ?, 'super_admin', 1, 'env_config', 'Provisioned from server .env credentials', ?, ?)
                    """,
                    (admin_id, user_id, now_iso, now_iso),
                )

            conn.commit()
            return {"admin_id": admin_id, "user_id": user_id, "email": raw_email, "role": "super_admin"}
        except Exception as err:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"Environment admin account sync failed: {type(err).__name__}")
            return None
        finally:
            conn.close()

    @classmethod
    def has_any_super_admin(cls) -> bool:
        cls.sync_env_admin_account()
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM admin_users WHERE role = 'super_admin' AND is_active = 1"
            ).fetchone()
            return int(row["cnt"] if row else 0) > 0
        finally:
            conn.close()

    @classmethod
    def bootstrap_initial_admin(
        cls,
        *,
        email: str,
        password: str,
        display_name: str,
        bootstrap_token: str,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        """Safely bootstrap the very first super_admin using explicit deployment-time config.

        Returns (ok, http_status, message, payload). Never prints secrets to logs.
        """
        settings = get_settings()
        configured_token = (settings.ADMIN_BOOTSTRAP_TOKEN or "").strip()
        if len(configured_token) < 24:
            cls.record_audit_event(
                action="admin_bootstrap_rejected",
                target_type="system",
                success=False,
                actor_email=email.strip().lower(),
                details={"reason": "bootstrap_token_not_configured"},
                ip_address=ip_address,
            )
            return False, 503, "Admin bootstrap is disabled until deployment bootstrap configuration is set.", None

        norm_email = email.strip().lower()
        if not EMAIL_REGEX.match(norm_email):
            return False, 400, "Valid administrator email address is required.", None

        configured_email = (settings.ADMIN_BOOTSTRAP_EMAIL or "").strip().lower()
        if configured_email and not hmac.compare_digest(norm_email, configured_email):
            cls.record_audit_event(
                action="admin_bootstrap_rejected",
                target_type="admin_user",
                success=False,
                actor_email=norm_email,
                details={"reason": "email_mismatch"},
                ip_address=ip_address,
            )
            return False, 403, "Bootstrap credentials rejected.", None

        if not hmac.compare_digest(bootstrap_token.strip(), configured_token):
            cls.record_audit_event(
                action="admin_bootstrap_rejected",
                target_type="admin_user",
                success=False,
                actor_email=norm_email,
                details={"reason": "invalid_bootstrap_token"},
                ip_address=ip_address,
            )
            return False, 403, "Bootstrap credentials rejected.", None

        if len(password.strip()) < 12 or not any(c.isdigit() for c in password) or not any(c.isalpha() for c in password):
            return False, 400, "Administrator password must be at least 12 characters with letters and numbers.", None

        now_iso = _iso_now()
        conn = get_connection()
        try:
            begin_immediate_transaction(conn)
            existing_admins = conn.execute("SELECT COUNT(*) AS cnt FROM admin_users").fetchone()
            if int(existing_admins["cnt"] if existing_admins else 0) > 0:
                conn.rollback()
                cls.record_audit_event(
                    action="admin_bootstrap_blocked_already_initialized",
                    target_type="admin_user",
                    success=False,
                    actor_email=norm_email,
                    details={"reason": "admin_already_exists"},
                    ip_address=ip_address,
                )
                return False, 409, "Initial administrator already exists. Use super_admin management to add admins.", None

            user_row = conn.execute(
                "SELECT id, password_hash, status FROM users WHERE email = ?",
                (norm_email,),
            ).fetchone()
            if user_row:
                if user_row["status"] != "active" or not verify_password(password, user_row["password_hash"]):
                    conn.rollback()
                    return False, 403, "Existing account password verification failed.", None
                user_id = user_row["id"]
            else:
                user_id = f"usr_{secrets.token_hex(8)}"
                pw_hash = hash_password(password)
                conn.execute(
                    """
                    INSERT INTO users (id, email, display_name, password_hash, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (user_id, norm_email, display_name.strip()[:80], pw_hash, now_iso, now_iso),
                )

            admin_id = f"adm_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO admin_users (id, user_id, role, is_active, granted_by, notes, created_at, updated_at)
                VALUES (?, ?, 'super_admin', 1, 'bootstrap', 'Initial administrator bootstrap', ?, ?)
                """,
                (admin_id, user_id, now_iso, now_iso),
            )
            cls.record_audit_event(
                action="admin_bootstrap_completed",
                target_type="admin_user",
                target_id=admin_id,
                success=True,
                actor_admin_id=admin_id,
                actor_user_id=user_id,
                actor_email=norm_email,
                actor_role="super_admin",
                details={"role": "super_admin"},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 201, "Initial super administrator configured.", {
                "admin_id": admin_id,
                "user_id": user_id,
                "email": norm_email,
                "role": "super_admin",
            }
        except Exception as err:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"Admin bootstrap error: {type(err).__name__}")
            return False, 500, "Failed to initialize administrator.", None
        finally:
            conn.close()

    @classmethod
    def login_admin(
        cls,
        *,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Authenticate an active administrator and issue a dedicated short-lived hvk_adm_ session."""
        norm_email = email.strip().lower()
        settings = get_settings()
        env_admin_email = (settings.ADMIN_EMAIL or settings.ADMIN_BOOTSTRAP_EMAIL or "").strip().lower()
        if env_admin_email and (settings.ADMIN_PASSWORD or "").strip() and hmac.compare_digest(norm_email, env_admin_email):
            cls.sync_env_admin_account()
        ttl_hours = max(1, min(24, int(settings.ADMIN_SESSION_TTL_HOURS or 8)))
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(hours=ttl_hours)).isoformat()

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT u.id AS user_id, u.email, u.display_name, u.password_hash, u.status AS user_status,
                       a.id AS admin_id, a.role, a.is_active AS admin_active
                FROM users u
                LEFT JOIN admin_users a ON a.user_id = u.id
                WHERE u.email = ?
                """,
                (norm_email,),
            ).fetchone()

            if not row:
                verify_password(password, _DUMMY_ADMIN_PASSWORD_HASH)
                cls.record_audit_event(
                    action="admin_login_failed",
                    target_type="admin_session",
                    success=False,
                    actor_email=norm_email,
                    details={"reason": "unknown_account"},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return False, "Invalid administrator credentials.", None

            if not verify_password(password, row["password_hash"]):
                cls.record_audit_event(
                    action="admin_login_failed",
                    target_type="admin_session",
                    target_id=row["admin_id"],
                    success=False,
                    actor_user_id=row["user_id"],
                    actor_email=norm_email,
                    actor_role=row["role"],
                    details={"reason": "bad_password"},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return False, "Invalid administrator credentials.", None

            if row["user_status"] != "active" or not row["admin_id"] or not bool(row["admin_active"]) or row["role"] not in ROLE_PERMISSIONS:
                cls.record_audit_event(
                    action="admin_login_denied",
                    target_type="admin_session",
                    target_id=row["admin_id"],
                    success=False,
                    actor_user_id=row["user_id"],
                    actor_email=norm_email,
                    actor_role=row["role"],
                    details={"reason": "not_active_admin"},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return False, "Administrator access denied for this account.", None

            raw_token = f"{ADMIN_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
            token_hash = hash_session_token(raw_token)
            sess_id = f"asess_{secrets.token_hex(8)}"

            conn.execute(
                """
                INSERT INTO admin_sessions (
                    id, admin_id, user_id, token_hash, ip_address, user_agent,
                    created_at, expires_at, last_used_at, revoked_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    sess_id,
                    row["admin_id"],
                    row["user_id"],
                    token_hash,
                    (ip_address or "")[:64] or None,
                    (user_agent or "")[:180] or None,
                    now_iso,
                    expires_iso,
                    now_iso,
                ),
            )
            cls.record_audit_event(
                action="admin_login_succeeded",
                target_type="admin_session",
                target_id=sess_id,
                success=True,
                actor_admin_id=row["admin_id"],
                actor_user_id=row["user_id"],
                actor_email=row["email"],
                actor_role=row["role"],
                details={"role": row["role"]},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()

            return True, "Administrator signed in.", {
                "access_token": raw_token,
                "token_type": "bearer",
                "expires_at": expires_iso,
                "session_id": sess_id,
                "admin": {
                    "admin_id": row["admin_id"],
                    "user_id": row["user_id"],
                    "email": row["email"],
                    "display_name": row["display_name"],
                    "role": row["role"],
                    "permissions": cls.get_permissions_for_role(row["role"]),
                },
            }
        finally:
            conn.close()

    @classmethod
    def authenticate_admin_session(cls, raw_token: str) -> Optional[Dict[str, Any]]:
        """Validate an admin session token fail-closed; checks expiration, revocation, user active, admin active."""
        if not raw_token or not raw_token.startswith(ADMIN_TOKEN_PREFIX):
            return None
        token_hash = hash_session_token(raw_token)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT s.id AS session_id, s.admin_id, s.user_id, s.expires_at, s.revoked_at,
                       a.role, a.is_active AS admin_active,
                       u.email, u.display_name, u.status AS user_status
                FROM admin_sessions s
                JOIN admin_users a ON a.id = s.admin_id
                JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            if row["revoked_at"] is not None:
                return None
            if not bool(row["admin_active"]) or row["user_status"] != "active":
                return None
            if row["role"] not in ROLE_PERMISSIONS:
                return None

            exp = _parse_iso(row["expires_at"])
            if exp is None or exp <= now:
                return None

            conn.execute("UPDATE admin_sessions SET last_used_at = ? WHERE id = ?", (now_iso, row["session_id"]))
            conn.commit()

            return {
                "session_id": row["session_id"],
                "admin_id": row["admin_id"],
                "user_id": row["user_id"],
                "email": row["email"],
                "display_name": row["display_name"],
                "role": row["role"],
                "permissions": cls.get_permissions_for_role(row["role"]),
                "expires_at": row["expires_at"],
            }
        finally:
            conn.close()

    @classmethod
    def revoke_admin_session(
        cls,
        session_id: str,
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> bool:
        now_iso = _iso_now()
        conn = get_connection()
        try:
            cur = conn.execute(
                "UPDATE admin_sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                (now_iso, session_id),
            )
            cls.record_audit_event(
                action="admin_logout",
                target_type="admin_session",
                target_id=session_id,
                success=cur.rowcount > 0,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    @classmethod
    def get_dashboard_overview(cls, admin_ctx: Dict[str, Any]) -> Dict[str, Any]:
        """Compute live authenticated dashboard metrics from database tables (zero hardcoded stats)."""
        now_iso = _iso_now()
        conn = get_connection()
        try:
            u_total = int(conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"])
            u_active = int(conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE status = 'active'").fetchone()["cnt"])
            u_disabled = int(conn.execute("SELECT COUNT(*) AS cnt FROM users WHERE status != 'active'").fetchone()["cnt"])

            reg_total = int(conn.execute("SELECT COUNT(*) AS cnt FROM registered_devices").fetchone()["cnt"])
            reg_active = int(conn.execute("SELECT COUNT(*) AS cnt FROM registered_devices WHERE revoked_at IS NULL").fetchone()["cnt"])
            paired_total = int(conn.execute("SELECT COUNT(*) AS cnt FROM paired_devices").fetchone()["cnt"])
            paired_active = int(conn.execute("SELECT COUNT(*) AS cnt FROM paired_devices WHERE status = 'active'").fetchone()["cnt"])

            c_total = int(conn.execute("SELECT COUNT(*) AS cnt FROM access_codes").fetchone()["cnt"])
            c_redeemed = int(conn.execute("SELECT COUNT(*) AS cnt FROM access_codes WHERE uses_count > 0").fetchone()["cnt"])
            c_revoked = int(conn.execute("SELECT COUNT(*) AS cnt FROM access_codes WHERE revoked_at IS NOT NULL").fetchone()["cnt"])
            c_expired = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM access_codes WHERE revoked_at IS NULL AND expires_at IS NOT NULL AND expires_at <= ?",
                    (now_iso,),
                ).fetchone()["cnt"]
            )
            c_unused = int(
                conn.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM access_codes
                    WHERE uses_count = 0 AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)
                    """,
                    (now_iso,),
                ).fetchone()["cnt"]
            )
            total_redemptions = int(conn.execute("SELECT COUNT(*) AS cnt FROM access_code_redemptions").fetchone()["cnt"])
            active_entitlements = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_entitlements WHERE status = 'active' AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)",
                    (now_iso,),
                ).fetchone()["cnt"]
            )

            recent_audit = cls.list_audit_logs(admin_ctx=admin_ctx, limit=10)["logs"]
        finally:
            conn.close()

        settings = get_settings()
        return {
            "users": {
                "total": u_total,
                "active": u_active,
                "disabled_or_suspended": u_disabled,
            },
            "devices": {
                "total": reg_total + paired_total,
                "active": reg_active + paired_active,
                "cloud_registered": reg_total,
                "cloud_active": reg_active,
                "lan_paired": paired_total,
                "lan_active": paired_active,
            },
            "access_codes": {
                "total": c_total,
                "redeemed": c_redeemed,
                "unused": c_unused,
                "expired": c_expired,
                "revoked": c_revoked,
                "total_redemptions": total_redemptions,
                "active_entitlements": active_entitlements,
            },
            "recent_activity": recent_audit,
            "service_health": {
                "database_ready": check_database_health(),
                "cloud_mode": bool(settings.is_cloud_deployment),
                "ai_provider": settings.AI_PROVIDER,
                "primary_model": settings.GROQ_MODEL,
                "groq_configured": bool((settings.GROQ_API_KEY or "").strip()),
                "environment": settings.ENVIRONMENT,
                "checked_at": now_iso,
            },
        }

    @classmethod
    def list_users(
        cls,
        *,
        search: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        conn = get_connection()
        now_iso = _iso_now()
        try:
            clauses: List[str] = []
            params: List[Any] = []
            if search and search.strip():
                q = f"%{search.strip().lower()}%"
                clauses.append("(LOWER(u.email) LIKE ? OR LOWER(u.id) LIKE ? OR LOWER(u.display_name) LIKE ?)")
                params.extend([q, q, q])
            if status_filter and status_filter in ("active", "suspended", "disabled"):
                clauses.append("u.status = ?")
                params.append(status_filter)

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            count_row = conn.execute(f"SELECT COUNT(*) AS cnt FROM users u {where_sql}", tuple(params)).fetchone()
            total = int(count_row["cnt"] if count_row else 0)

            rows = conn.execute(
                f"""
                SELECT u.id, u.email, u.display_name, u.status, u.created_at, u.updated_at,
                       a.role AS admin_role, a.is_active AS admin_active
                FROM users u
                LEFT JOIN admin_users a ON a.user_id = u.id
                {where_sql}
                ORDER BY u.created_at DESC
                LIMIT ? OFFSET ?
                """,
                tuple([*params, limit, offset]),
            ).fetchall()

            users_out: List[Dict[str, Any]] = []
            for r in rows:
                uid = r["id"]
                dev_cnt = int(
                    conn.execute(
                        "SELECT COUNT(*) AS cnt FROM registered_devices WHERE user_id = ? AND revoked_at IS NULL",
                        (uid,),
                    ).fetchone()["cnt"]
                )
                ent_rows = conn.execute(
                    """
                    SELECT tier FROM user_entitlements
                    WHERE user_id = ? AND status = 'active' AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)
                    ORDER BY granted_at DESC
                    """,
                    (uid, now_iso),
                ).fetchall()
                users_out.append({
                    "id": uid,
                    "email": r["email"],
                    "display_name": r["display_name"],
                    "status": r["status"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "admin_role": r["admin_role"] if bool(r["admin_active"]) else None,
                    "active_devices_count": dev_cnt,
                    "active_tiers": [er["tier"] for er in ent_rows],
                })
            return {"users": users_out, "total": total}
        finally:
            conn.close()

    @classmethod
    def get_user_details(cls, user_id: str) -> Optional[Dict[str, Any]]:
        conn = get_connection()
        now_iso = _iso_now()
        try:
            r = conn.execute(
                """
                SELECT u.id, u.email, u.display_name, u.status, u.created_at, u.updated_at,
                       a.id AS admin_id, a.role AS admin_role, a.is_active AS admin_active
                FROM users u
                LEFT JOIN admin_users a ON a.user_id = u.id
                WHERE u.id = ?
                """,
                (user_id,),
            ).fetchone()
            if not r:
                return None

            devices = conn.execute(
                """
                SELECT id, device_name, device_type, platform, app_version, created_at, last_seen_at, revoked_at
                FROM registered_devices
                WHERE user_id = ?
                ORDER BY last_seen_at DESC
                """,
                (user_id,),
            ).fetchall()
            entitlements = conn.execute(
                """
                SELECT id, tier, features_json, source_type, source_code_id, status, granted_at, expires_at, revoked_at
                FROM user_entitlements
                WHERE user_id = ?
                ORDER BY granted_at DESC
                """,
                (user_id,),
            ).fetchall()
            active_sessions_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_sessions WHERE user_id = ? AND revoked_at IS NULL AND expires_at > ?",
                    (user_id, now_iso),
                ).fetchone()["cnt"]
            )
            return {
                "id": r["id"],
                "email": r["email"],
                "display_name": r["display_name"],
                "status": r["status"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "admin_role": r["admin_role"] if bool(r["admin_active"]) else None,
                "active_sessions_count": active_sessions_cnt,
                "devices": [dict(d) for d in devices],
                "entitlements": [
                    {
                        "id": e["id"],
                        "tier": e["tier"],
                        "features": json.loads(e["features_json"] or "[]"),
                        "source_type": e["source_type"],
                        "source_code_id": e["source_code_id"],
                        "status": e["status"],
                        "granted_at": e["granted_at"],
                        "expires_at": e["expires_at"],
                        "revoked_at": e["revoked_at"],
                    }
                    for e in entitlements
                ],
            }
        finally:
            conn.close()

    @classmethod
    def update_user_status(
        cls,
        *,
        target_user_id: str,
        new_status: str,
        reason: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str]:
        if target_user_id == admin_ctx["user_id"] and new_status != "active":
            return False, 400, "Administrators cannot suspend or disable their own active account."

        now_iso = _iso_now()
        conn = get_connection()
        try:
            target = conn.execute(
                """
                SELECT u.id, u.email, u.status, a.role AS admin_role
                FROM users u
                LEFT JOIN admin_users a ON a.user_id = u.id AND a.is_active = 1
                WHERE u.id = ?
                """,
                (target_user_id,),
            ).fetchone()
            if not target:
                return False, 404, "User account not found."

            # Non-super_admin cannot suspend a super_admin account
            if target["admin_role"] == "super_admin" and admin_ctx["role"] != "super_admin":
                cls.record_audit_event(
                    action="user_status_change_denied",
                    target_type="user",
                    target_id=target_user_id,
                    success=False,
                    actor_admin_id=admin_ctx["admin_id"],
                    actor_user_id=admin_ctx["user_id"],
                    actor_email=admin_ctx["email"],
                    actor_role=admin_ctx["role"],
                    details={"reason": "protected_super_admin"},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return False, 403, "Only super_admin can alter a super_admin user status."

            conn.execute(
                "UPDATE users SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now_iso, target_user_id),
            )
            if new_status != "active":
                conn.execute(
                    "UPDATE user_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now_iso, target_user_id),
                )
                conn.execute(
                    "UPDATE admin_sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                    (now_iso, target_user_id),
                )

            cls.record_audit_event(
                action=f"user_status_{new_status}",
                target_type="user",
                target_id=target_user_id,
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"target_email": target["email"], "previous_status": target["status"], "new_status": new_status, "reason": reason or ""},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 200, f"User status updated to '{new_status}'."
        finally:
            conn.close()

    @classmethod
    def list_devices(cls, *, search: Optional[str] = None, limit: int = 100) -> Dict[str, Any]:
        conn = get_connection()
        try:
            q = f"%{search.strip().lower()}%" if (search and search.strip()) else None
            cloud_sql = """
                SELECT d.id, d.user_id, d.device_name, d.device_type, d.platform, d.app_version,
                       d.created_at, d.last_seen_at, d.revoked_at,
                       u.email AS user_email, u.display_name AS user_name
                FROM registered_devices d
                JOIN users u ON u.id = d.user_id
            """
            cloud_params: List[Any] = []
            if q:
                cloud_sql += " WHERE (LOWER(d.device_name) LIKE ? OR LOWER(d.id) LIKE ? OR LOWER(u.email) LIKE ?)"
                cloud_params.extend([q, q, q])
            cloud_sql += " ORDER BY d.last_seen_at DESC LIMIT ?"
            cloud_params.append(limit)
            cloud_rows = conn.execute(cloud_sql, tuple(cloud_params)).fetchall()

            paired_sql = """
                SELECT id, owner_id AS user_id, device_name, device_type,
                       device_model AS platform, os_version AS app_version,
                       paired_at AS created_at, last_seen_at, status
                FROM paired_devices
            """
            paired_params: List[Any] = []
            if q:
                paired_sql += " WHERE (LOWER(device_name) LIKE ? OR LOWER(id) LIKE ? OR LOWER(owner_id) LIKE ?)"
                paired_params.extend([q, q, q])
            paired_sql += " ORDER BY last_seen_at DESC LIMIT ?"
            paired_params.append(limit)
            paired_rows = conn.execute(paired_sql, tuple(paired_params)).fetchall()

            devices: List[Dict[str, Any]] = []
            for r in cloud_rows:
                devices.append({
                    "id": r["id"],
                    "source": "cloud",
                    "user_id": r["user_id"],
                    "user_email": r["user_email"],
                    "user_name": r["user_name"],
                    "device_name": r["device_name"],
                    "device_type": r["device_type"],
                    "platform": r["platform"],
                    "app_version": r["app_version"],
                    "status": "revoked" if r["revoked_at"] else "active",
                    "created_at": r["created_at"],
                    "last_seen_at": r["last_seen_at"],
                    "revoked_at": r["revoked_at"],
                })
            for r in paired_rows:
                devices.append({
                    "id": r["id"],
                    "source": "paired",
                    "user_id": r["user_id"],
                    "user_email": None,
                    "user_name": r["user_id"],
                    "device_name": r["device_name"],
                    "device_type": r["device_type"],
                    "platform": r["platform"],
                    "app_version": r["app_version"],
                    "status": r["status"],
                    "created_at": r["created_at"],
                    "last_seen_at": r["last_seen_at"],
                    "revoked_at": None if r["status"] == "active" else r["last_seen_at"],
                })
            return {"devices": devices, "total": len(devices)}
        finally:
            conn.close()

    @classmethod
    def revoke_device(
        cls,
        *,
        device_id: str,
        source: str,
        reason: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str]:
        now_iso = _iso_now()
        conn = get_connection()
        try:
            if source == "paired":
                row = conn.execute("SELECT id, owner_id, status FROM paired_devices WHERE id = ?", (device_id,)).fetchone()
                if not row:
                    return False, 404, "Paired device not found."
                conn.execute(
                    "UPDATE paired_devices SET status = 'revoked', last_seen_at = ? WHERE id = ?",
                    (now_iso, device_id),
                )
                cls.record_audit_event(
                    action="device_revoked",
                    target_type="paired_device",
                    target_id=device_id,
                    success=True,
                    actor_admin_id=admin_ctx["admin_id"],
                    actor_user_id=admin_ctx["user_id"],
                    actor_email=admin_ctx["email"],
                    actor_role=admin_ctx["role"],
                    details={"source": "paired", "owner_id": row["owner_id"], "reason": reason or ""},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return True, 200, f"Paired device '{device_id}' revoked."

            row = conn.execute(
                """
                SELECT d.id, d.user_id, d.revoked_at, a.role AS owner_admin_role
                FROM registered_devices d
                LEFT JOIN admin_users a ON a.user_id = d.user_id AND a.is_active = 1
                WHERE d.id = ?
                """,
                (device_id,),
            ).fetchone()
            if not row:
                return False, 404, "Registered device not found."

            if row["owner_admin_role"] and not cls.has_permission(admin_ctx["role"], "devices:revoke_any") and admin_ctx["role"] == "support":
                cls.record_audit_event(
                    action="device_revoke_denied",
                    target_type="registered_device",
                    target_id=device_id,
                    success=False,
                    actor_admin_id=admin_ctx["admin_id"],
                    actor_user_id=admin_ctx["user_id"],
                    actor_email=admin_ctx["email"],
                    actor_role=admin_ctx["role"],
                    details={"reason": "support_cannot_revoke_admin_device"},
                    ip_address=ip_address,
                    conn=conn,
                )
                conn.commit()
                return False, 403, "Support role cannot revoke administrator devices."

            conn.execute(
                "UPDATE registered_devices SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ?",
                (now_iso, device_id),
            )
            cur_sess = conn.execute(
                "UPDATE user_sessions SET revoked_at = ? WHERE device_id = ? AND revoked_at IS NULL",
                (now_iso, device_id),
            )
            cls.record_audit_event(
                action="device_revoked",
                target_type="registered_device",
                target_id=device_id,
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"source": "cloud", "owner_id": row["user_id"], "invalidated_sessions": int(cur_sess.rowcount), "reason": reason or ""},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 200, f"Device '{device_id}' and its sessions were revoked."
        finally:
            conn.close()

    @classmethod
    def list_administrators(cls) -> List[Dict[str, Any]]:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT a.id AS admin_id, a.user_id, a.role, a.is_active, a.granted_by, a.notes,
                       a.created_at, a.updated_at, u.email, u.display_name, u.status AS user_status
                FROM admin_users a
                JOIN users u ON u.id = a.user_id
                ORDER BY a.created_at ASC
                """
            ).fetchall()
            return [
                {
                    "admin_id": r["admin_id"],
                    "user_id": r["user_id"],
                    "email": r["email"],
                    "display_name": r["display_name"],
                    "user_status": r["user_status"],
                    "role": r["role"],
                    "is_active": bool(r["is_active"]),
                    "granted_by": r["granted_by"],
                    "notes": r["notes"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]
        finally:
            conn.close()

    @classmethod
    def assign_or_update_admin(
        cls,
        *,
        email: str,
        role: str,
        is_active: bool,
        notes: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        if role not in ROLE_PERMISSIONS:
            return False, 400, "Invalid administrator role.", None

        norm_email = email.strip().lower()
        now_iso = _iso_now()
        conn = get_connection()
        try:
            user_row = conn.execute(
                "SELECT id, email, display_name, status FROM users WHERE email = ?",
                (norm_email,),
            ).fetchone()
            if not user_row:
                return False, 404, "Target user account must register first before granting an admin role.", None

            if user_row["id"] == admin_ctx["user_id"] and (role != "super_admin" or not is_active):
                return False, 400, "Super administrator cannot demote or deactivate themselves.", None

            existing = conn.execute("SELECT id, role FROM admin_users WHERE user_id = ?", (user_row["id"],)).fetchone()
            if existing and existing["role"] == "super_admin" and (role != "super_admin" or not is_active):
                other_super = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM admin_users WHERE role = 'super_admin' AND is_active = 1 AND id != ?",
                    (existing["id"],),
                ).fetchone()
                if int(other_super["cnt"] if other_super else 0) == 0:
                    return False, 400, "At least one active super_admin must remain.", None

            if existing:
                admin_id = existing["id"]
                conn.execute(
                    """
                    UPDATE admin_users
                    SET role = ?, is_active = ?, notes = COALESCE(?, notes), updated_at = ?
                    WHERE id = ?
                    """,
                    (role, 1 if is_active else 0, notes, now_iso, admin_id),
                )
                if not is_active:
                    conn.execute(
                        "UPDATE admin_sessions SET revoked_at = ? WHERE admin_id = ? AND revoked_at IS NULL",
                        (now_iso, admin_id),
                    )
                action_name = "admin_role_updated"
            else:
                admin_id = f"adm_{secrets.token_hex(8)}"
                conn.execute(
                    """
                    INSERT INTO admin_users (id, user_id, role, is_active, granted_by, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (admin_id, user_row["id"], role, 1 if is_active else 0, admin_ctx["email"], notes, now_iso, now_iso),
                )
                action_name = "admin_role_granted"

            cls.record_audit_event(
                action=action_name,
                target_type="admin_user",
                target_id=admin_id,
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"target_email": norm_email, "role": role, "is_active": is_active},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 200, f"Administrator role '{role}' saved for {norm_email}.", {
                "admin_id": admin_id,
                "user_id": user_row["id"],
                "email": norm_email,
                "role": role,
                "is_active": is_active,
            }
        finally:
            conn.close()

    @classmethod
    def list_audit_logs(
        cls,
        *,
        admin_ctx: Dict[str, Any],
        action: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        conn = get_connection()
        try:
            clauses: List[str] = []
            params: List[Any] = []
            if action and action.strip():
                clauses.append("action = ?")
                params.append(action.strip())

            # Limited audit scope for viewer / support: hide system settings & admin role mutations
            if not cls.has_permission(admin_ctx["role"], "audit:view_sensitive") and admin_ctx["role"] in ("viewer", "support"):
                clauses.append("target_type NOT IN ('system', 'admin_user', 'update_policy')")

            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"""
                SELECT id, actor_admin_id, actor_user_id, actor_email, actor_role,
                       action, target_type, target_id, success, details_json, ip_address, created_at
                FROM admin_audit_logs
                {where_sql}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple([*params, limit]),
            ).fetchall()
            logs = [
                {
                    "id": r["id"],
                    "actor_admin_id": r["actor_admin_id"],
                    "actor_email": r["actor_email"],
                    "actor_role": r["actor_role"],
                    "action": r["action"],
                    "target_type": r["target_type"],
                    "target_id": r["target_id"],
                    "success": bool(r["success"]),
                    "details": json.loads(r["details_json"] or "{}"),
                    "ip_address": r["ip_address"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
            return {"logs": logs, "count": len(logs)}
        finally:
            conn.close()
