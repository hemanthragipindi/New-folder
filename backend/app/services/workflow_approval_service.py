"""Centralized Human Approval and Safety Engine (Phase 7).

Manages single-use, time-limited confirmation tokens bound to exact
action parameters and step identities. Prevents self-approval and token replay.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.workflow_engine import (
    ApprovalStatusEnum,
    RiskLevelEnum,
    WorkflowApprovalItem,
)

logger = get_logger("hevika.services.workflow_approval")

TOKEN_LIFETIME_SECONDS = 60  # Strict 60-second expiration for sensitive operations


class WorkflowApprovalService:
    """Approval security engine enforcing human oversight for sensitive operations."""

    @classmethod
    def create_approval_request(
        cls,
        workflow_id: str,
        step_id: str,
        action_type: str,
        action_summary: str,
        parameters: Dict[str, Any],
        risk_level: RiskLevelEnum = RiskLevelEnum.MEDIUM,
        owner_id: str = "primary_user",
        lifetime_seconds: int = TOKEN_LIFETIME_SECONDS,
    ) -> WorkflowApprovalItem:
        """Generate a cryptographically secure, param-bound confirmation token."""
        approval_id = f"appr_{uuid.uuid4().hex[:12]}"
        token = secrets.token_hex(24)
        now_dt = datetime.now(timezone.utc)
        expires_dt = now_dt + timedelta(seconds=lifetime_seconds)

        now_str = now_dt.isoformat()
        expires_str = expires_dt.isoformat()

        # Compute SHA-256 fingerprint of the exact action parameters
        param_canonical = json.dumps(parameters, sort_keys=True)
        token_hash = hashlib.sha256(f"{workflow_id}:{step_id}:{action_type}:{param_canonical}:{token}".encode("utf-8")).hexdigest()

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO workflow_approvals (
                    id, workflow_id, step_id, owner_id, action_type, action_summary,
                    parameters_json, risk_level, status, confirmation_token,
                    token_hash, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                approval_id,
                workflow_id,
                step_id,
                owner_id,
                action_type,
                action_summary,
                param_canonical,
                risk_level.value,
                ApprovalStatusEnum.PENDING.value,
                token,
                token_hash,
                expires_str,
                now_str,
            ))
            conn.commit()

            return WorkflowApprovalItem(
                id=approval_id,
                workflow_id=workflow_id,
                step_id=step_id,
                owner_id=owner_id,
                action_type=action_type,
                action_summary=action_summary,
                parameters=parameters,
                risk_level=risk_level,
                status=ApprovalStatusEnum.PENDING,
                confirmation_token=token,
                expires_at=expires_str,
                created_at=now_str,
            )
        finally:
            conn.close()

    @classmethod
    def list_pending_approvals(
        cls, workflow_id: Optional[str] = None, owner_id: Optional[str] = None
    ) -> List[WorkflowApprovalItem]:
        """List active pending approvals, automatically expiring outdated tokens."""
        now_str = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            # Mark expired tokens
            conn.execute("""
                UPDATE workflow_approvals
                SET status = 'expired'
                WHERE status = 'pending' AND expires_at < ?
            """, (now_str,))
            conn.commit()

            cur = conn.cursor()
            query = "SELECT * FROM workflow_approvals WHERE status = 'pending'"
            params = []
            if workflow_id:
                query += " AND workflow_id = ?"
                params.append(workflow_id)
            if owner_id:
                query += " AND owner_id = ?"
                params.append(owner_id)
            query += " ORDER BY created_at DESC"

            cur.execute(query, params)
            rows = cur.fetchall()
            return [cls._row_to_item(r) for r in rows]
        finally:
            conn.close()

    @classmethod
    def get_approval_by_token(cls, token: str) -> Optional[WorkflowApprovalItem]:
        """Retrieve approval item by token."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workflow_approvals WHERE confirmation_token = ?", (token,))
            row = cur.fetchone()
            return cls._row_to_item(row) if row else None
        finally:
            conn.close()

    @classmethod
    def decide_approval(
        cls,
        token: str,
        decision: str,  # 'approve', 'reject', or 'cancel'
        decided_by: str = "user",
        reason: Optional[str] = None,
        expected_owner_id: Optional[str] = None,
    ) -> Tuple[bool, str, Optional[WorkflowApprovalItem]]:
        """Process explicit decision on a confirmation token. Single-use and re-validated."""
        # 1. Prevent self-approval by AI or background orchestrator
        decided_by_clean = decided_by.lower().strip()
        if decided_by_clean in ("ai", "agent", "system", "llm", "orchestrator", "autonomous_agent", "backend"):
            return False, "Security rejection: Autonomous agents cannot self-approve sensitive operations.", None

        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM workflow_approvals WHERE confirmation_token = ?", (token,))
            row = cur.fetchone()
            if not row:
                return False, "Security rejection: Invalid confirmation token.", None

            item = cls._row_to_item(row)

            # Check owner isolation if required
            if expected_owner_id and item.owner_id != expected_owner_id:
                return False, f"Security rejection: Confirmation token belongs to another owner ('{item.owner_id}').", None

            # Check status
            if item.status != ApprovalStatusEnum.PENDING:
                return False, f"Token cannot be used: status is '{item.status.value}'.", item

            # Check expiration
            expires_dt = datetime.fromisoformat(item.expires_at)
            if now_dt > expires_dt:
                conn.execute(
                    "UPDATE workflow_approvals SET status = 'expired' WHERE id = ?", (item.id,)
                )
                conn.commit()
                return False, "Security rejection: Confirmation token has expired.", item

            # Determine new status
            decision_lower = decision.lower().strip()
            if decision_lower in ("approve", "approved", "yes"):
                new_status = ApprovalStatusEnum.APPROVED
            elif decision_lower in ("reject", "rejected", "no"):
                new_status = ApprovalStatusEnum.REJECTED
            elif decision_lower in ("cancel", "cancelled"):
                new_status = ApprovalStatusEnum.CANCELLED
            else:
                return False, f"Invalid decision '{decision}'. Expected 'approve', 'reject', or 'cancel'.", item

            # Update approval record atomically (single-use)
            cur = conn.execute("""
                UPDATE workflow_approvals
                SET status = ?, decision_by = ?, decision_reason = ?, decided_at = ?
                WHERE id = ? AND status = 'pending'
            """, (
                new_status.value,
                decided_by,
                reason,
                now_str,
                item.id,
            ))
            conn.commit()
            if cur.rowcount == 0:
                return False, "Security rejection: Confirmation token has already been used.", item

            item.status = new_status
            item.decision_by = decided_by
            item.decision_reason = reason
            item.decided_at = now_str

            logger.info(f"Approval {item.id} decided as '{new_status.value}' by {decided_by}.")
            return True, f"Action successfully {new_status.value}.", item
        finally:
            conn.close()

    @classmethod
    def revalidate_parameters(cls, token: str, live_parameters: Dict[str, Any]) -> bool:
        """Immediately revalidate that parameters have not been tampered with since approval."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT workflow_id, step_id, action_type, token_hash, expires_at
                FROM workflow_approvals
                WHERE confirmation_token = ? AND status = 'approved'
            """, (token,))
            row = cur.fetchone()
            if not row:
                return False

            workflow_id, step_id, action_type, stored_hash, expires_at = row

            # Reject if expired
            now_dt = datetime.now(timezone.utc)
            if now_dt > datetime.fromisoformat(expires_at):
                conn.execute("UPDATE workflow_approvals SET status = 'expired' WHERE confirmation_token = ?", (token,))
                conn.commit()
                return False

            param_canonical = json.dumps(live_parameters, sort_keys=True)
            computed_hash = hashlib.sha256(
                f"{workflow_id}:{step_id}:{action_type}:{param_canonical}:{token}".encode("utf-8")
            ).hexdigest()

            return computed_hash == stored_hash
        finally:
            conn.close()

    @classmethod
    def consume_approval_for_step(
        cls,
        workflow_id: str,
        step_id: str,
        token: str,
        live_parameters: Dict[str, Any],
        expected_owner_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Atomically verify and consume an approved confirmation token upon execution.

        Enforces:
        - Must be in 'approved' status (fails if already 'consumed', preventing token replay).
        - Must not be expired (enforces strict 60-second window).
        - Must match cryptographic parameter fingerprint (SHA-256).
        - Transitions status to 'consumed' in a single atomic transaction.
        """
        now_dt = datetime.now(timezone.utc)
        now_str = now_dt.isoformat()

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, workflow_id, step_id, action_type, token_hash, expires_at, status, owner_id
                FROM workflow_approvals
                WHERE confirmation_token = ?
            """, (token,))
            row = cur.fetchone()
            if not row:
                return False, "Security rejection: Invalid confirmation token."

            appr_id, wf_id, st_id, action_type, stored_hash, expires_at, status, owner_id = (
                row[0], row[1], row[2], row[3], row[4], row[5], row[6],
                row[7] if len(row) > 7 else "primary_user"
            )

            if wf_id != workflow_id or st_id != step_id:
                return False, "Security rejection: Confirmation token step or workflow binding mismatch."

            if expected_owner_id and owner_id != expected_owner_id:
                return False, f"Security rejection: Confirmation token owner mismatch ('{owner_id}' vs '{expected_owner_id}')."

            if status == ApprovalStatusEnum.CONSUMED.value:
                return False, "Security rejection: Confirmation token has already been consumed and cannot be replayed."

            if status != ApprovalStatusEnum.APPROVED.value:
                return False, f"Security rejection: Confirmation token is not in 'approved' state (current: '{status}')."

            # Check expiration
            if now_dt > datetime.fromisoformat(expires_at):
                conn.execute("UPDATE workflow_approvals SET status = 'expired' WHERE id = ?", (appr_id,))
                conn.commit()
                return False, "Security rejection: Confirmation token expired before execution."

            # Verify parameter integrity
            param_canonical = json.dumps(live_parameters, sort_keys=True)
            computed_hash = hashlib.sha256(
                f"{workflow_id}:{step_id}:{action_type}:{param_canonical}:{token}".encode("utf-8")
            ).hexdigest()

            if computed_hash != stored_hash:
                return False, "Security rejection: Action parameters modified after approval."

            # Atomically consume the token
            cur.execute("""
                UPDATE workflow_approvals
                SET status = 'consumed', decided_at = COALESCE(decided_at, ?)
                WHERE id = ? AND status = 'approved'
            """, (now_str, appr_id))
            conn.commit()

            if cur.rowcount == 0:
                return False, "Security rejection: Token consumption race condition; token may have already been consumed."

            logger.info(f"Approval token {appr_id} successfully consumed for workflow {workflow_id} step {step_id}.")
            return True, "Confirmation token verified and consumed."
        finally:
            conn.close()

    @classmethod
    def _row_to_item(cls, row: Any) -> WorkflowApprovalItem:
        row_keys = row.keys() if hasattr(row, "keys") else []
        return WorkflowApprovalItem(
            id=row["id"],
            workflow_id=row["workflow_id"],
            step_id=row["step_id"],
            owner_id=row["owner_id"] if "owner_id" in row_keys else "primary_user",
            action_type=row["action_type"],
            action_summary=row["action_summary"],
            parameters=json.loads(row["parameters_json"]) if row["parameters_json"] else {},
            risk_level=RiskLevelEnum(row["risk_level"]),
            status=ApprovalStatusEnum(row["status"]),
            confirmation_token=row["confirmation_token"],
            expires_at=row["expires_at"],
            decision_by=row["decision_by"],
            decision_reason=row["decision_reason"],
            created_at=row["created_at"],
            decided_at=row["decided_at"],
        )
