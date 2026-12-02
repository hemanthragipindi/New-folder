"""Cryptographic Access Code Lifecycle, Atomic Redemption & User Entitlements Service."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from typing import Any, Dict, List, Optional, Tuple

from app.config import get_settings
from app.core.logging import get_logger
from app.db.database import begin_immediate_transaction, get_connection
from app.services.admin_service import AdminService

logger = get_logger("hevika.services.access_codes")

# Unambiguous Crockford-like uppercase charset (32 chars => 5 bits entropy per char)
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def normalize_access_code(raw_code: str) -> str:
    """Normalize user-entered access code to canonical uppercase hyphenated form if possible."""
    cleaned = "".join(ch for ch in (raw_code or "").strip().upper() if ch.isalnum())
    if cleaned.startswith("HVK") and len(cleaned) > 3:
        body = cleaned[3:]
        groups = [body[i : i + 4] for i in range(0, len(body), 4)]
        return "HVK-" + "-".join(groups)
    return (raw_code or "").strip().upper()


def hash_access_code(raw_code: str) -> str:
    """Compute keyed HMAC-SHA256 digest of a normalized access code (plaintext never stored)."""
    normalized = normalize_access_code(raw_code)
    pepper = (get_settings().ACCESS_CODE_PEPPER or "hevika-access-code-v1").encode("utf-8")
    return hmac.new(pepper, normalized.encode("utf-8"), hashlib.sha256).hexdigest()


def generate_plaintext_code() -> str:
    """Generate 60-bit CSPRNG formatted access code (HVK-XXXX-XXXX-XXXX)."""
    chars = [secrets.choice(_CODE_ALPHABET) for _ in range(12)]
    return f"HVK-{''.join(chars[0:4])}-{''.join(chars[4:8])}-{''.join(chars[8:12])}"


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _compute_code_status(row: Any, now: datetime) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    exp = _parse_iso(row["expires_at"])
    if exp is not None and exp <= now:
        return "expired"
    if int(row["uses_count"]) >= int(row["max_uses"]):
        return "exhausted"
    if int(row["uses_count"]) > 0:
        return "active_partial"
    return "unused"


class AccessCodeService:
    """Manages cryptographically hashed access codes, atomic redemptions, and user entitlements."""

    @classmethod
    def create_access_codes(
        cls,
        *,
        count: int,
        max_uses: int,
        tier: str,
        entitlements: List[str],
        expires_in_hours: Optional[int],
        expires_at: Optional[str],
        description: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
        purpose: str = "subscription",
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        clean_purpose = (purpose or "subscription").strip().lower()
        if clean_purpose not in ("subscription", "registration"):
            return False, 400, "Access code purpose must be 'subscription' or 'registration'.", None
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        resolved_exp_iso: Optional[str] = None
        if expires_in_hours is not None:
            resolved_exp_iso = (now + timedelta(hours=expires_in_hours)).isoformat()
        elif expires_at:
            parsed = _parse_iso(expires_at)
            if parsed is None:
                return False, 400, "Invalid expires_at ISO-8601 timestamp.", None
            if parsed <= now:
                return False, 400, "Expiration timestamp must be in the future.", None
            resolved_exp_iso = parsed.isoformat()

        clean_tier = tier.strip().lower()
        clean_features = [str(f).strip()[:64] for f in (entitlements or []) if str(f).strip()]
        if not clean_features:
            clean_features = [f"tier:{clean_tier}"]
        features_json = json.dumps(clean_features)
        batch_id = f"batch_{secrets.token_hex(6)}" if count > 1 else None

        created_items: List[Dict[str, Any]] = []
        conn = get_connection()
        try:
            begin_immediate_transaction(conn)
            for _ in range(count):
                raw_code = generate_plaintext_code()
                code_hash = hash_access_code(raw_code)
                code_prefix = raw_code[:8]  # e.g., "HVK-XXXX"
                code_id = f"code_{secrets.token_hex(8)}"
                conn.execute(
                    """
                    INSERT INTO access_codes (
                        id, code_hash, code_prefix, batch_id, purpose, tier, entitlements_json, description,
                        max_uses, uses_count, expires_at, revoked_at, revoked_by, revoked_reason,
                        created_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, NULL, NULL, NULL, ?, ?, ?)
                    """,
                    (
                        code_id,
                        code_hash,
                        code_prefix,
                        batch_id,
                        clean_purpose,
                        clean_tier,
                        features_json,
                        (description or "").strip()[:240] or None,
                        max_uses,
                        resolved_exp_iso,
                        admin_ctx["email"],
                        now_iso,
                        now_iso,
                    ),
                )
                created_items.append({
                    "id": code_id,
                    "code_prefix": code_prefix,
                    "plaintext_code": raw_code,  # Returned strictly once on creation
                    "batch_id": batch_id,
                    "purpose": clean_purpose,
                    "tier": clean_tier,
                    "entitlements": clean_features,
                    "description": (description or "").strip()[:240] or None,
                    "max_uses": max_uses,
                    "uses_count": 0,
                    "expires_at": resolved_exp_iso,
                    "created_at": now_iso,
                })

            AdminService.record_audit_event(
                action="access_code_generated",
                target_type="access_code",
                target_id=batch_id or created_items[0]["id"],
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={
                    "count": count,
                    "purpose": clean_purpose,
                    "tier": clean_tier,
                    "max_uses": max_uses,
                    "prefixes": [item["code_prefix"] for item in created_items[:10]],
                },
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 201, f"Generated {count} access code(s).", {
                "batch_id": batch_id,
                "count": len(created_items),
                "codes": created_items,
            }
        except Exception as err:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"Access code creation error: {type(err).__name__}")
            return False, 500, "Failed to generate access codes.", None
        finally:
            conn.close()

    @classmethod
    def list_access_codes(
        cls,
        *,
        status_filter: Optional[str] = None,
        tier_filter: Optional[str] = None,
        purpose_filter: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        conn = get_connection()
        try:
            clauses: List[str] = []
            params: List[Any] = []
            if tier_filter and tier_filter.strip():
                clauses.append("tier = ?")
                params.append(tier_filter.strip().lower())
            if purpose_filter and purpose_filter.strip():
                clauses.append("purpose = ?")
                params.append(purpose_filter.strip().lower())
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"""
                SELECT id, code_prefix, batch_id, purpose, tier, entitlements_json, description,
                       max_uses, uses_count, expires_at, revoked_at, revoked_by, revoked_reason,
                       created_by, created_at, updated_at
                FROM access_codes
                {where_sql}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple([*params, limit]),
            ).fetchall()

            codes: List[Dict[str, Any]] = []
            for r in rows:
                computed = _compute_code_status(r, now)
                if status_filter and status_filter.strip() and computed != status_filter.strip().lower():
                    continue
                codes.append({
                    "id": r["id"],
                    "code_prefix": r["code_prefix"],
                    "masked_code": f"{r['code_prefix']}-****-****",
                    "batch_id": r["batch_id"],
                    "purpose": r["purpose"] if "purpose" in r.keys() and r["purpose"] else "subscription",
                    "tier": r["tier"],
                    "entitlements": json.loads(r["entitlements_json"] or "[]"),
                    "description": r["description"],
                    "max_uses": int(r["max_uses"]),
                    "uses_count": int(r["uses_count"]),
                    "remaining_uses": max(0, int(r["max_uses"]) - int(r["uses_count"])),
                    "computed_status": computed,
                    "expires_at": r["expires_at"],
                    "revoked_at": r["revoked_at"],
                    "revoked_by": r["revoked_by"],
                    "revoked_reason": r["revoked_reason"],
                    "created_by": r["created_by"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                })
            return {"codes": codes, "total": len(codes)}
        finally:
            conn.close()

    @classmethod
    def get_access_code(cls, code_id: str) -> Optional[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        conn = get_connection()
        try:
            r = conn.execute(
                """
                SELECT id, code_prefix, batch_id, purpose, tier, entitlements_json, description,
                       max_uses, uses_count, expires_at, revoked_at, revoked_by, revoked_reason,
                       created_by, created_at, updated_at
                FROM access_codes WHERE id = ?
                """,
                (code_id,),
            ).fetchone()
            if not r:
                return None
            return {
                "id": r["id"],
                "code_prefix": r["code_prefix"],
                "masked_code": f"{r['code_prefix']}-****-****",
                "batch_id": r["batch_id"],
                "purpose": r["purpose"] if "purpose" in r.keys() and r["purpose"] else "subscription",
                "tier": r["tier"],
                "entitlements": json.loads(r["entitlements_json"] or "[]"),
                "description": r["description"],
                "max_uses": int(r["max_uses"]),
                "uses_count": int(r["uses_count"]),
                "remaining_uses": max(0, int(r["max_uses"]) - int(r["uses_count"])),
                "computed_status": _compute_code_status(r, now),
                "expires_at": r["expires_at"],
                "revoked_at": r["revoked_at"],
                "revoked_by": r["revoked_by"],
                "revoked_reason": r["revoked_reason"],
                "created_by": r["created_by"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
        finally:
            conn.close()

    @classmethod
    def revoke_access_code(
        cls,
        *,
        code_id: str,
        reason: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str]:
        now_iso = _iso_now()
        conn = get_connection()
        try:
            row = conn.execute("SELECT id, code_prefix, revoked_at FROM access_codes WHERE id = ?", (code_id,)).fetchone()
            if not row:
                return False, 404, "Access code not found."
            if row["revoked_at"] is not None:
                return True, 200, "Access code is already revoked."

            conn.execute(
                """
                UPDATE access_codes
                SET revoked_at = ?, revoked_by = ?, revoked_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (now_iso, admin_ctx["email"], (reason or "Revoked by administrator.")[:240], now_iso, code_id),
            )
            AdminService.record_audit_event(
                action="access_code_revoked",
                target_type="access_code",
                target_id=code_id,
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"code_prefix": row["code_prefix"], "reason": reason or ""},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 200, f"Access code '{row['code_prefix']}-****-****' revoked."
        finally:
            conn.close()

    @classmethod
    def regenerate_access_code(
        cls,
        *,
        code_id: str,
        max_uses: Optional[int],
        expires_in_hours: Optional[int],
        description: Optional[str],
        admin_ctx: Dict[str, Any],
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        """Revoke old code and issue a new replacement without ever revealing the old plaintext."""
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()
        conn = get_connection()
        try:
            begin_immediate_transaction(conn)
            old = conn.execute(
                """
                SELECT id, code_prefix, purpose, tier, entitlements_json, description, max_uses, expires_at, revoked_at
                FROM access_codes WHERE id = ?
                """,
                (code_id,),
            ).fetchone()
            if not old:
                conn.rollback()
                return False, 404, "Original access code not found.", None
            old_purpose = old["purpose"] if "purpose" in old.keys() and old["purpose"] else "subscription"

            if old["revoked_at"] is None:
                conn.execute(
                    """
                    UPDATE access_codes
                    SET revoked_at = ?, revoked_by = ?, revoked_reason = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (now_iso, admin_ctx["email"], "Regenerated into replacement code.", now_iso, code_id),
                )

            new_raw = generate_plaintext_code()
            new_hash = hash_access_code(new_raw)
            new_prefix = new_raw[:8]
            new_id = f"code_{secrets.token_hex(8)}"
            new_max_uses = max_uses if max_uses is not None else int(old["max_uses"])
            new_exp = (now + timedelta(hours=expires_in_hours)).isoformat() if expires_in_hours is not None else old["expires_at"]
            new_desc = description if description is not None else old["description"]

            conn.execute(
                """
                INSERT INTO access_codes (
                    id, code_hash, code_prefix, batch_id, purpose, tier, entitlements_json, description,
                    max_uses, uses_count, expires_at, revoked_at, revoked_by, revoked_reason,
                    created_by, created_at, updated_at
                ) VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, 0, ?, NULL, NULL, NULL, ?, ?, ?)
                """,
                (
                    new_id,
                    new_hash,
                    new_prefix,
                    old_purpose,
                    old["tier"],
                    old["entitlements_json"],
                    new_desc,
                    new_max_uses,
                    new_exp,
                    admin_ctx["email"],
                    now_iso,
                    now_iso,
                ),
            )
            AdminService.record_audit_event(
                action="access_code_regenerated",
                target_type="access_code",
                target_id=new_id,
                success=True,
                actor_admin_id=admin_ctx["admin_id"],
                actor_user_id=admin_ctx["user_id"],
                actor_email=admin_ctx["email"],
                actor_role=admin_ctx["role"],
                details={"replaced_code_id": code_id, "replaced_prefix": old["code_prefix"], "new_prefix": new_prefix, "purpose": old_purpose},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 201, "Access code regenerated; previous code revoked.", {
                "replaced_code_id": code_id,
                "new_code": {
                    "id": new_id,
                    "code_prefix": new_prefix,
                    "plaintext_code": new_raw,
                    "purpose": old_purpose,
                    "tier": old["tier"],
                    "entitlements": json.loads(old["entitlements_json"] or "[]"),
                    "description": new_desc,
                    "max_uses": new_max_uses,
                    "uses_count": 0,
                    "expires_at": new_exp,
                    "created_at": now_iso,
                },
            }
        except Exception as err:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"Access code regeneration failed: {type(err).__name__}")
            return False, 500, "Failed to regenerate access code.", None
        finally:
            conn.close()

    @classmethod
    def list_redemptions(cls, *, code_id: Optional[str] = None, limit: int = 100) -> Dict[str, Any]:
        conn = get_connection()
        try:
            clauses: List[str] = []
            params: List[Any] = []
            if code_id:
                clauses.append("r.code_id = ?")
                params.append(code_id)
            where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"""
                SELECT r.id, r.code_id, r.user_id, r.tier, r.status, r.ip_address, r.redeemed_at,
                       c.code_prefix, c.purpose, u.email AS user_email, u.display_name AS user_name
                FROM access_code_redemptions r
                JOIN access_codes c ON c.id = r.code_id
                JOIN users u ON u.id = r.user_id
                {where_sql}
                ORDER BY r.redeemed_at DESC
                LIMIT ?
                """,
                tuple([*params, limit]),
            ).fetchall()
            return {
                "redemptions": [
                    {
                        "id": r["id"],
                        "code_id": r["code_id"],
                        "code_prefix": r["code_prefix"],
                        "purpose": r["purpose"] if "purpose" in r.keys() and r["purpose"] else "subscription",
                        "user_id": r["user_id"],
                        "user_email": r["user_email"],
                        "user_name": r["user_name"],
                        "tier": r["tier"],
                        "status": r["status"],
                        "ip_address": r["ip_address"],
                        "redeemed_at": r["redeemed_at"],
                    }
                    for r in rows
                ],
                "total": len(rows),
            }
        finally:
            conn.close()

    @classmethod
    def redeem_access_code(
        cls,
        *,
        user_id: str,
        user_email: str,
        raw_code: str,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        """Atomically verify and redeem an access code inside a serialized/locked DB transaction."""
        code_hash = hash_access_code(raw_code)
        now = datetime.now(timezone.utc)
        now_iso = now.isoformat()

        conn = get_connection()
        try:
            begin_immediate_transaction(conn)

            code_row = conn.execute(
                """
                SELECT id, code_prefix, purpose, tier, entitlements_json, max_uses, uses_count, expires_at, revoked_at
                FROM access_codes
                WHERE code_hash = ?
                """,
                (code_hash,),
            ).fetchone()

            if not code_row:
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "invalid_code"},
                    ip_address=ip_address,
                )
                return False, 404, "Access code is invalid or unavailable.", None

            code_id = code_row["id"]
            prefix = code_row["code_prefix"]
            code_purpose = code_row["purpose"] if "purpose" in code_row.keys() and code_row["purpose"] else "subscription"
            if code_purpose != "subscription":
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    target_id=code_id,
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "wrong_purpose", "purpose": code_purpose, "code_prefix": prefix},
                    ip_address=ip_address,
                )
                return False, 400, "Registration codes authorize new account signup and cannot be redeemed as subscription upgrades.", None

            if code_row["revoked_at"] is not None:
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    target_id=code_id,
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "revoked", "code_prefix": prefix},
                    ip_address=ip_address,
                )
                return False, 400, "This access code has been revoked.", None

            exp_dt = _parse_iso(code_row["expires_at"])
            if exp_dt is not None and exp_dt <= now:
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    target_id=code_id,
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "expired", "code_prefix": prefix},
                    ip_address=ip_address,
                )
                return False, 400, "This access code has expired.", None

            dup_row = conn.execute(
                "SELECT id FROM access_code_redemptions WHERE code_id = ? AND user_id = ?",
                (code_id, user_id),
            ).fetchone()
            if dup_row:
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    target_id=code_id,
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "duplicate_user_redemption", "code_prefix": prefix},
                    ip_address=ip_address,
                )
                return False, 409, "You have already redeemed this access code.", None

            # Atomic slot claim guarded by DB predicates
            upd = conn.execute(
                """
                UPDATE access_codes
                SET uses_count = uses_count + 1, updated_at = ?
                WHERE id = ? AND purpose = 'subscription' AND revoked_at IS NULL AND uses_count < max_uses AND (expires_at IS NULL OR expires_at > ?)
                """,
                (now_iso, code_id, now_iso),
            )
            if int(upd.rowcount) != 1:
                conn.rollback()
                AdminService.record_audit_event(
                    action="access_code_redeem_failed",
                    target_type="access_code",
                    target_id=code_id,
                    success=False,
                    actor_user_id=user_id,
                    actor_email=user_email,
                    details={"reason": "usage_limit_reached", "code_prefix": prefix},
                    ip_address=ip_address,
                )
                return False, 409, "Access code redemption limit has been reached.", None

            redemption_id = f"red_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO access_code_redemptions (id, code_id, user_id, tier, status, ip_address, redeemed_at)
                VALUES (?, ?, ?, ?, 'redeemed', ?, ?)
                """,
                (redemption_id, code_id, user_id, code_row["tier"], (ip_address or "")[:64] or None, now_iso),
            )

            ent_id = f"ent_{secrets.token_hex(8)}"
            features_list = json.loads(code_row["entitlements_json"] or "[]")
            conn.execute(
                """
                INSERT INTO user_entitlements (
                    id, user_id, tier, features_json, source_type, source_code_id,
                    status, granted_at, expires_at, revoked_at, updated_at
                ) VALUES (?, ?, ?, ?, 'access_code', ?, 'active', ?, ?, NULL, ?)
                """,
                (
                    ent_id,
                    user_id,
                    code_row["tier"],
                    json.dumps(features_list),
                    code_id,
                    now_iso,
                    code_row["expires_at"],
                    now_iso,
                ),
            )

            AdminService.record_audit_event(
                action="access_code_redeemed",
                target_type="access_code",
                target_id=code_id,
                success=True,
                actor_user_id=user_id,
                actor_email=user_email,
                details={"redemption_id": redemption_id, "tier": code_row["tier"], "code_prefix": prefix},
                ip_address=ip_address,
                conn=conn,
            )
            conn.commit()
            return True, 200, f"Access code redeemed! Tier '{code_row['tier']}' is now active.", {
                "redemption_id": redemption_id,
                "entitlement": {
                    "id": ent_id,
                    "tier": code_row["tier"],
                    "features": features_list,
                    "status": "active",
                    "granted_at": now_iso,
                    "expires_at": code_row["expires_at"],
                },
            }
        except Exception as err:
            try:
                conn.rollback()
            except Exception:
                pass
            logger.error(f"Redemption rollback triggered: {type(err).__name__}")
            return False, 409, "Unable to complete access code redemption safely.", None
        finally:
            conn.close()

    @classmethod
    def list_user_entitlements(cls, user_id: str) -> List[Dict[str, Any]]:
        """Strictly retrieve entitlements belonging to user_id."""
        now = datetime.now(timezone.utc)
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, user_id, tier, features_json, source_type, source_code_id,
                       status, granted_at, expires_at, revoked_at, updated_at
                FROM user_entitlements
                WHERE user_id = ?
                ORDER BY granted_at DESC
                """,
                (user_id,),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                exp = _parse_iso(r["expires_at"])
                is_active = (
                    r["status"] == "active"
                    and r["revoked_at"] is None
                    and (exp is None or exp > now)
                )
                out.append({
                    "id": r["id"],
                    "user_id": r["user_id"],
                    "tier": r["tier"],
                    "features": json.loads(r["features_json"] or "[]"),
                    "source_type": r["source_type"],
                    "source_code_id": r["source_code_id"],
                    "status": "active" if is_active else ("revoked" if r["revoked_at"] else "expired"),
                    "granted_at": r["granted_at"],
                    "expires_at": r["expires_at"],
                    "revoked_at": r["revoked_at"],
                })
            return out
        finally:
            conn.close()

    @classmethod
    def list_all_entitlements(cls, limit: int = 100) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT e.id, e.user_id, e.tier, e.features_json, e.source_type, e.source_code_id,
                       e.status, e.granted_at, e.expires_at, e.revoked_at,
                       u.email AS user_email, u.display_name AS user_name
                FROM user_entitlements e
                JOIN users u ON u.id = e.user_id
                ORDER BY e.granted_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            items: List[Dict[str, Any]] = []
            for r in rows:
                exp = _parse_iso(r["expires_at"])
                is_active = r["status"] == "active" and r["revoked_at"] is None and (exp is None or exp > now)
                items.append({
                    "id": r["id"],
                    "user_id": r["user_id"],
                    "user_email": r["user_email"],
                    "user_name": r["user_name"],
                    "tier": r["tier"],
                    "features": json.loads(r["features_json"] or "[]"),
                    "source_type": r["source_type"],
                    "source_code_id": r["source_code_id"],
                    "status": "active" if is_active else ("revoked" if r["revoked_at"] else "expired"),
                    "granted_at": r["granted_at"],
                    "expires_at": r["expires_at"],
                    "revoked_at": r["revoked_at"],
                })
            return {"entitlements": items, "total": len(items)}
        finally:
            conn.close()

    @classmethod
    def _fail_registration_code(
        cls,
        conn: Any,
        *,
        status_code: int,
        message: str,
        reason: str,
        new_user_email: str,
        code_id: Optional[str] = None,
        code_prefix: Optional[str] = None,
        extra_details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> Tuple[bool, int, str, None]:
        """Release any open write lock before logging a failed code attempt cleanly."""
        try:
            conn.rollback()
        except Exception:
            pass
        details: Dict[str, Any] = {"reason": reason}
        if code_prefix:
            details["code_prefix"] = code_prefix
        if extra_details:
            details.update(extra_details)
        AdminService.record_audit_event(
            action="registration_code_failed",
            target_type="access_code",
            target_id=code_id,
            success=False,
            actor_email=new_user_email,
            details=details,
            ip_address=ip_address,
        )
        return False, status_code, message, None

    @classmethod
    def validate_and_claim_registration_code_tx(
        cls,
        conn: Any,
        *,
        raw_code: Optional[str],
        new_user_email: str,
        ip_address: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Tuple[bool, int, str, Optional[Dict[str, Any]]]:
        """Validate and atomically claim one slot on an admin registration code inside an open DB transaction.

        Never stores or logs plaintext codes. Caller MUST call commit() or rollback() on conn.
        """
        cleaned = (raw_code or "").strip()
        if not cleaned:
            return False, 400, "A valid admin-generated registration access code is required.", None

        now_dt = now or datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        code_hash = hash_access_code(cleaned)

        code_row = conn.execute(
            """
            SELECT id, code_prefix, purpose, tier, entitlements_json, max_uses, uses_count, expires_at, revoked_at
            FROM access_codes
            WHERE code_hash = ?
            """,
            (code_hash,),
        ).fetchone()

        if not code_row:
            return cls._fail_registration_code(
                conn,
                status_code=403,
                message="Invalid or unavailable registration access code.",
                reason="invalid_code",
                new_user_email=new_user_email,
                ip_address=ip_address,
            )

        code_id = code_row["id"]
        prefix = code_row["code_prefix"]
        purpose = code_row["purpose"] if "purpose" in code_row.keys() and code_row["purpose"] else "subscription"

        if purpose != "registration":
            return cls._fail_registration_code(
                conn,
                status_code=403,
                message="This access code is not authorized for new account registration.",
                reason="wrong_purpose",
                new_user_email=new_user_email,
                code_id=code_id,
                code_prefix=prefix,
                extra_details={"purpose": purpose},
                ip_address=ip_address,
            )

        if code_row["revoked_at"] is not None:
            return cls._fail_registration_code(
                conn,
                status_code=403,
                message="This registration access code has been revoked.",
                reason="revoked",
                new_user_email=new_user_email,
                code_id=code_id,
                code_prefix=prefix,
                ip_address=ip_address,
            )

        exp_dt = _parse_iso(code_row["expires_at"])
        if exp_dt is not None and exp_dt <= now_dt:
            return cls._fail_registration_code(
                conn,
                status_code=400,
                message="This registration access code has expired.",
                reason="expired",
                new_user_email=new_user_email,
                code_id=code_id,
                code_prefix=prefix,
                ip_address=ip_address,
            )

        if int(code_row["uses_count"]) >= int(code_row["max_uses"]):
            return cls._fail_registration_code(
                conn,
                status_code=409,
                message="This registration access code has already been redeemed.",
                reason="already_redeemed",
                new_user_email=new_user_email,
                code_id=code_id,
                code_prefix=prefix,
                ip_address=ip_address,
            )

        upd = conn.execute(
            """
            UPDATE access_codes
            SET uses_count = uses_count + 1, updated_at = ?
            WHERE id = ? AND purpose = 'registration' AND revoked_at IS NULL AND uses_count < max_uses AND (expires_at IS NULL OR expires_at > ?)
            """,
            (now_iso, code_id, now_iso),
        )
        if int(upd.rowcount) != 1:
            return cls._fail_registration_code(
                conn,
                status_code=409,
                message="This registration access code has already been redeemed.",
                reason="concurrent_exhaustion",
                new_user_email=new_user_email,
                code_id=code_id,
                code_prefix=prefix,
                ip_address=ip_address,
            )

        return True, 200, "OK", {
            "code_id": code_id,
            "code_prefix": prefix,
            "tier": code_row["tier"],
            "entitlements": json.loads(code_row["entitlements_json"] or "[]"),
            "expires_at": code_row["expires_at"],
        }

    @classmethod
    def finalize_registration_redemption_tx(
        cls,
        conn: Any,
        *,
        claim_meta: Dict[str, Any],
        new_user_id: str,
        new_user_email: str,
        ip_address: Optional[str] = None,
        now_iso: Optional[str] = None,
    ) -> str:
        """Record registration redemption and audit log after new user row exists inside same DB transaction."""
        ts = now_iso or _iso_now()
        redemption_id = f"reg_{secrets.token_hex(8)}"
        code_id = claim_meta["code_id"]
        prefix = claim_meta["code_prefix"]
        tier = (claim_meta.get("tier") or "standard").strip().lower()
        features = claim_meta.get("entitlements") or []

        conn.execute(
            """
            INSERT INTO access_code_redemptions (id, code_id, user_id, tier, status, ip_address, redeemed_at)
            VALUES (?, ?, ?, ?, 'redeemed', ?, ?)
            """,
            (redemption_id, code_id, new_user_id, tier, (ip_address or "")[:64] or None, ts),
        )

        # Grant associated entitlement only when a non-standard tier is explicitly attached
        if tier not in ("standard", "registration") and features:
            ent_id = f"ent_{secrets.token_hex(8)}"
            conn.execute(
                """
                INSERT INTO user_entitlements (
                    id, user_id, tier, features_json, source_type, source_code_id,
                    status, granted_at, expires_at, revoked_at, updated_at
                ) VALUES (?, ?, ?, ?, 'registration_code', ?, 'active', ?, ?, NULL, ?)
                """,
                (
                    ent_id,
                    new_user_id,
                    tier,
                    json.dumps(features),
                    code_id,
                    ts,
                    claim_meta.get("expires_at"),
                    ts,
                ),
            )

        AdminService.record_audit_event(
            action="registration_code_redeemed",
            target_type="access_code",
            target_id=code_id,
            success=True,
            actor_user_id=new_user_id,
            actor_email=new_user_email,
            details={"redemption_id": redemption_id, "code_prefix": prefix, "tier": tier},
            ip_address=ip_address,
            conn=conn,
        )
        return redemption_id
