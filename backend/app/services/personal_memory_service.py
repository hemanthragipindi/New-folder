"""Personal Memory Engine Service for HEVIKA AI.

Provides persistent local-first memory management:
- Categorized memory records (facts, preferences, education, interests, projects)
- Credential & sensitive secret scrubbing (passwords, tokens, API keys)
- Bounded semantic & keyword context retrieval for conversations
- Duplicate detection
- Approval workflow for AI-suggested memories
- Archiving, restoring, and updating
"""

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger
from app.db.database import get_connection
from app.models.personal_intelligence import (
    MemoryApprovalStatusEnum,
    MemoryCategoryEnum,
    MemoryCreateRequest,
    MemoryQueryFilter,
    MemoryRecord,
    MemorySourceEnum,
    MemoryStatusEnum,
    MemoryUpdateRequest,
)

logger = get_logger("hevika.services.memory")

# Sensitive credential patterns to scrub / reject
CREDENTIAL_PATTERNS = [
    re.compile(r"(?i)\b(?:password|passwd|pwd)\s*(?:[:=]|\bis\b)\s*\S+"),
    re.compile(r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token)\s*(?:[:=]|\bis\b)\s*\S+"),
    re.compile(r"\b(?:sk-[a-zA-Z0-9_\-]{20,}|gsk_[a-zA-Z0-9_\-]{10,}|hevika_usr_[a-zA-Z0-9_\-]{10,}|hvk_dev_[a-zA-Z0-9_\-]{10,}|ghp_[a-zA-Z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[a-zA-Z0-9]{10,})\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),  # Credit card pattern
    re.compile(r"(?i)bearer\s+[a-zA-Z0-9_\-\.]{16,}"),
]


class PersonalMemoryService:
    """Service for local-first personal memory management and context retrieval."""

    @staticmethod
    def contains_credentials(text: str) -> bool:
        """Check if content appears to contain passwords, API keys, or sensitive credentials."""
        for pattern in CREDENTIAL_PATTERNS:
            if pattern.search(text):
                return True
        return False

    @classmethod
    def sanitize_content(cls, text: str) -> str:
        """Remove any inadvertent credential fragments while preserving safe content."""
        sanitized = text
        for pattern in CREDENTIAL_PATTERNS:
            sanitized = pattern.sub("[REDACTED_CREDENTIAL]", sanitized)
        return sanitized.strip()

    @classmethod
    def create_memory(
        cls,
        request: MemoryCreateRequest,
        owner_id: Optional[str] = None,
    ) -> Tuple[Optional[MemoryRecord], Optional[str]]:
        """Create a new memory record with safety checks and duplicate detection."""
        resolved_owner = (owner_id or getattr(request, "owner_id", None) or "primary_user").strip() or "primary_user"
        # 1. Credential check
        if cls.contains_credentials(request.content):
            logger.warning("Rejected memory creation containing sensitive credential patterns.")
            return None, "Memory rejected: Content appears to contain passwords, API keys, or credentials."

        cleaned_content = cls.sanitize_content(request.content)
        if not cleaned_content:
            return None, "Memory content cannot be empty."

        # 2. Duplicate detection (scoped to owner + category)
        existing = cls.find_duplicate(cleaned_content, request.category, owner_id=resolved_owner)
        if existing:
            logger.info(f"Duplicate memory detected: existing ID {existing.id}")
            return existing, "A duplicate or near-identical memory already exists."

        # 3. Determine approval status - Untrusted AI/External output CANNOT automatically be approved
        if request.source != MemorySourceEnum.USER_EXPLICIT:
            # Enforce mandatory user approval for all AI-suggested or external memories
            approval_status = MemoryApprovalStatusEnum.PENDING_APPROVAL
        elif request.approval_status:
            approval_status = request.approval_status
        else:
            approval_status = MemoryApprovalStatusEnum.APPROVED

        now = datetime.now(timezone.utc).isoformat()
        memory_id = str(uuid.uuid4())
        tags_json = json.dumps(request.tags)
        owner_id = resolved_owner

        conn = get_connection()
        try:
            conn.execute("""
                INSERT INTO personal_memories (
                    id, category, content, created_at, updated_at,
                    source, approval_status, expires_at, status, tags_json, confidence, owner_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                memory_id,
                request.category.value,
                cleaned_content,
                now,
                now,
                request.source.value,
                approval_status.value,
                request.expires_at,
                MemoryStatusEnum.ACTIVE.value,
                tags_json,
                1.0,
                owner_id,
            ))
            conn.commit()

            record = MemoryRecord(
                id=memory_id,
                category=request.category,
                content=cleaned_content,
                created_at=now,
                updated_at=now,
                source=request.source,
                approval_status=approval_status,
                expires_at=request.expires_at,
                status=MemoryStatusEnum.ACTIVE,
                tags=request.tags,
                confidence=1.0,
            )
            cls._log_audit_event("memory", memory_id, "create", actor_id=owner_id, actor_type="user" if request.source == MemorySourceEnum.USER_EXPLICIT else "ai", details={"category": request.category.value, "approval": approval_status.value})
            cls._record_sync("personal_memory", memory_id, "insert", record.model_dump(), owner_id=owner_id)
            logger.info(f"Created memory {memory_id} (category={request.category.value}, status={approval_status.value})")
            return record, None
        finally:
            conn.close()

    @classmethod
    def find_duplicate(
        cls,
        content: str,
        category: MemoryCategoryEnum,
        owner_id: str = "primary_user",
    ) -> Optional[MemoryRecord]:
        """Check for existing memory with identical normalized text for the owner in the same category."""
        normalized = re.sub(r"\s+", " ", content.strip().lower())
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, category, content, created_at, updated_at, source,
                       approval_status, expires_at, status, tags_json, confidence
                FROM personal_memories
                WHERE status = 'active' AND category = ? AND owner_id = ?
            """, (category.value, owner_id))
            for row in cur.fetchall():
                row_norm = re.sub(r"\s+", " ", row["content"].strip().lower())
                if normalized == row_norm:
                    return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def get_memory(cls, memory_id: str, owner_id: str = "primary_user") -> Optional[MemoryRecord]:
        """Retrieve a single memory record owned by owner_id."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, category, content, created_at, updated_at, source,
                       approval_status, expires_at, status, tags_json, confidence
                FROM personal_memories
                WHERE id = ? AND owner_id = ?
            """, (memory_id, owner_id))
            row = cur.fetchone()
            if row:
                return cls._row_to_record(row)
            return None
        finally:
            conn.close()

    @classmethod
    def query_memories(
        cls,
        filter_params: MemoryQueryFilter,
        owner_id: str = "primary_user",
    ) -> List[MemoryRecord]:
        """Search and filter memories owned by owner_id."""
        conn = get_connection()
        try:
            sql = """
                SELECT id, category, content, created_at, updated_at, source,
                       approval_status, expires_at, status, tags_json, confidence
                FROM personal_memories
                WHERE owner_id = ?
            """
            params: List[Any] = [owner_id]

            if filter_params.status:
                sql += " AND status = ?"
                params.append(filter_params.status.value)

            if filter_params.category:
                sql += " AND category = ?"
                params.append(filter_params.category.value)

            if filter_params.approval_status:
                sql += " AND approval_status = ?"
                params.append(filter_params.approval_status.value)

            if filter_params.query:
                sql += " AND (content LIKE ? OR tags_json LIKE ?)"
                q = f"%{filter_params.query.strip()}%"
                params.extend([q, q])

            sql += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
            params.extend([filter_params.limit, filter_params.offset])

            cur = conn.cursor()
            cur.execute(sql, params)
            return [cls._row_to_record(row) for row in cur.fetchall()]
        finally:
            conn.close()

    @classmethod
    def update_memory(
        cls,
        memory_id: str,
        request: MemoryUpdateRequest,
        owner_id: str = "primary_user",
    ) -> Tuple[Optional[MemoryRecord], Optional[str]]:
        """Update an existing owned memory record."""
        existing = cls.get_memory(memory_id, owner_id=owner_id)
        if not existing:
            return None, "Memory not found."

        new_content = existing.content
        if request.content is not None:
            if cls.contains_credentials(request.content):
                return None, "Memory update rejected: Content contains credential patterns."
            new_content = cls.sanitize_content(request.content)

        new_category = request.category.value if request.category else existing.category.value
        new_approval = request.approval_status.value if request.approval_status else existing.approval_status.value
        new_status = request.status.value if request.status else existing.status.value
        new_expires = request.expires_at if request.expires_at is not None else existing.expires_at
        new_tags = request.tags if request.tags is not None else existing.tags
        now = datetime.now(timezone.utc).isoformat()

        if new_status == "active" and (new_content != existing.content or new_category != existing.category.value):
            dup = cls.find_duplicate(new_content, MemoryCategoryEnum(new_category), owner_id=owner_id)
            if dup and dup.id != memory_id:
                return None, "Memory update rejected: A duplicate or near-identical memory already exists."

        conn = get_connection()
        try:
            conn.execute("""
                UPDATE personal_memories
                SET category = ?, content = ?, approval_status = ?, status = ?,
                    expires_at = ?, tags_json = ?, updated_at = ?
                WHERE id = ? AND owner_id = ?
            """, (
                new_category,
                new_content,
                new_approval,
                new_status,
                new_expires,
                json.dumps(new_tags),
                now,
                memory_id,
                owner_id,
            ))
            conn.commit()
            updated = cls.get_memory(memory_id, owner_id=owner_id)
            cls._log_audit_event("memory", memory_id, "update", actor_id=owner_id, details={"category": new_category, "status": new_status})
            if updated:
                cls._record_sync("personal_memory", memory_id, "update", updated.model_dump(), owner_id=owner_id)
            return updated, None
        finally:
            conn.close()

    @staticmethod
    def _record_sync(
        entity_type: str,
        entity_id: str,
        operation: str,
        data: Dict[str, Any],
        owner_id: str = "primary_user",
    ) -> None:
        try:
            from app.models.cross_device import SyncEntityTypeEnum, SyncOperationEnum
            from app.services.cross_device_sync_service import CrossDeviceSyncService

            CrossDeviceSyncService.record_change(
                entity_type=SyncEntityTypeEnum(entity_type),
                entity_id=entity_id,
                operation=SyncOperationEnum(operation),
                data=data,
                source_device_id="desktop",
                owner_id=owner_id or "primary_user",
            )
        except Exception:
            pass

    @classmethod
    def _log_audit_event(
        cls,
        entity_type: str,
        entity_id: str,
        action: str,
        actor_id: str = "primary_user",
        actor_type: str = "user",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a structured audit log entry for personal data lifecycle events."""
        try:
            conn = get_connection()
            try:
                now = datetime.now(timezone.utc).isoformat()
                log_id = f"aud_{uuid.uuid4().hex[:12]}"
                conn.execute("""
                    INSERT INTO personal_data_audit_log (
                        id, entity_type, entity_id, action, actor_id, actor_type, details_json, created_at, owner_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    log_id,
                    entity_type,
                    entity_id,
                    action,
                    actor_id,
                    actor_type,
                    json.dumps(details or {}),
                    now,
                    actor_id,
                ))
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            logger.warning(f"Failed to record audit event: {e}")

    @classmethod
    def delete_memory(
        cls,
        memory_id: str,
        permanent: bool = False,
        actor_id: str = "primary_user",
        owner_id: Optional[str] = None,
    ) -> bool:
        """Mark owned memory as deleted or permanently remove it from SQLite with audit logging."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            if permanent:
                if owner_id:
                    cur.execute("DELETE FROM personal_memories WHERE id = ? AND owner_id = ?", (memory_id, owner_id))
                else:
                    cur.execute("DELETE FROM personal_memories WHERE id = ?", (memory_id,))
            else:
                now = datetime.now(timezone.utc).isoformat()
                if owner_id:
                    cur.execute("""
                        UPDATE personal_memories
                        SET status = 'deleted', updated_at = ?
                        WHERE id = ? AND owner_id = ?
                    """, (now, memory_id, owner_id))
                else:
                    cur.execute("""
                        UPDATE personal_memories
                        SET status = 'deleted', updated_at = ?
                        WHERE id = ?
                    """, (now, memory_id))
            conn.commit()
            if cur.rowcount > 0:
                cls._log_audit_event("memory", memory_id, "permanent_delete" if permanent else "soft_delete", actor_id=actor_id)
                return True
            return False
        finally:
            conn.close()

    @classmethod
    def delete_all_memories(cls, owner_id: str = "primary_user") -> int:
        """Data retention purge: permanently delete all personal memories for owner."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM personal_memories WHERE owner_id = ?", (owner_id,))
            deleted_count = cur.rowcount
            conn.commit()
            cls._log_audit_event("memory", "all", "purge_all", actor_id=owner_id, details={"count": deleted_count})
            return deleted_count
        finally:
            conn.close()

    @classmethod
    def archive_memory(cls, memory_id: str, owner_id: str = "primary_user") -> bool:
        """Move owned memory to archived status."""
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute("""
                UPDATE personal_memories
                SET status = 'archived', updated_at = ?
                WHERE id = ? AND owner_id = ?
            """, (now, memory_id, owner_id))
            conn.commit()
            if cur.rowcount > 0:
                cls._log_audit_event("memory", memory_id, "archive", actor_id=owner_id)
                updated = cls.get_memory(memory_id, owner_id=owner_id)
                if updated:
                    cls._record_sync("personal_memory", memory_id, "update", updated.model_dump(), owner_id=owner_id)
                return True
            return False
        finally:
            conn.close()

    @classmethod
    def restore_memory(cls, memory_id: str, owner_id: str = "primary_user") -> bool:
        """Restore owned memory to active status."""
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            cur.execute("""
                UPDATE personal_memories
                SET status = 'active', updated_at = ?
                WHERE id = ? AND owner_id = ?
            """, (now, memory_id, owner_id))
            conn.commit()
            if cur.rowcount > 0:
                cls._log_audit_event("memory", memory_id, "restore", actor_id=owner_id)
                updated = cls.get_memory(memory_id, owner_id=owner_id)
                if updated:
                    cls._record_sync("personal_memory", memory_id, "update", updated.model_dump(), owner_id=owner_id)
                return True
            return False
        finally:
            conn.close()

    @classmethod
    def approve_memory(
        cls,
        memory_id: str,
        actor_id: str = "primary_user",
        owner_id: Optional[str] = None,
    ) -> bool:
        """Approve a suggested memory with audit logging and optional tenant owner check."""
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            if owner_id:
                cur.execute("""
                    UPDATE personal_memories
                    SET approval_status = 'approved', updated_at = ?
                    WHERE id = ? AND owner_id = ?
                """, (now, memory_id, owner_id))
            else:
                cur.execute("""
                    UPDATE personal_memories
                    SET approval_status = 'approved', updated_at = ?
                    WHERE id = ?
                """, (now, memory_id))
            conn.commit()
            if cur.rowcount > 0:
                cls._log_audit_event("memory", memory_id, "approve", actor_id=actor_id)
                return True
            return False
        finally:
            conn.close()

    @classmethod
    def reject_memory(
        cls,
        memory_id: str,
        actor_id: str = "primary_user",
        owner_id: Optional[str] = None,
    ) -> bool:
        """Reject a suggested memory with audit logging and optional tenant owner check."""
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).isoformat()
            cur = conn.cursor()
            if owner_id:
                cur.execute("""
                    UPDATE personal_memories
                    SET approval_status = 'rejected', status = 'archived', updated_at = ?
                    WHERE id = ? AND owner_id = ?
                """, (now, memory_id, owner_id))
            else:
                cur.execute("""
                    UPDATE personal_memories
                    SET approval_status = 'rejected', status = 'archived', updated_at = ?
                    WHERE id = ?
                """, (now, memory_id))
            conn.commit()
            if cur.rowcount > 0:
                cls._log_audit_event("memory", memory_id, "reject", actor_id=actor_id)
                return True
            return False
        finally:
            conn.close()

    @classmethod
    def get_pending_approvals(cls, limit: int = 20, owner_id: str = "primary_user") -> List[MemoryRecord]:
        """Fetch memories awaiting user review and approval for owner_id."""
        return cls.query_memories(
            MemoryQueryFilter(
                approval_status=MemoryApprovalStatusEnum.PENDING_APPROVAL,
                status=MemoryStatusEnum.ACTIVE,
                limit=limit,
            ),
            owner_id=owner_id,
        )

    @classmethod
    def get_memory_counts_by_category(cls, owner_id: str = "primary_user") -> Dict[str, int]:
        """Aggregate active approved memory counts per category for owner_id."""
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT category, COUNT(*) as count
                FROM personal_memories
                WHERE status = 'active' AND approval_status = 'approved' AND owner_id = ?
                GROUP BY category
            """, (owner_id,))
            counts: Dict[str, int] = {cat.value: 0 for cat in MemoryCategoryEnum}
            for row in cur.fetchall():
                counts[row["category"]] = row["count"]
            return counts
        finally:
            conn.close()

    @classmethod
    def retrieve_relevant_context(
        cls,
        query: str,
        limit: int = 3,
        allowed_categories: Optional[List[str]] = None,
        owner_id: str = "primary_user",
    ) -> List[MemoryRecord]:
        """Bounded, tenant-isolated retrieval of active, approved, non-expired memories."""
        if not query or not query.strip():
            return []

        tokens = [t.lower() for t in re.findall(r"\w{3,}", query) if t.lower() not in {"what", "when", "where", "how", "this", "that", "with", "have"}]
        if not tokens:
            return []

        now_iso = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT id, category, content, created_at, updated_at, source,
                       approval_status, expires_at, status, tags_json, confidence
                FROM personal_memories
                WHERE status = 'active'
                  AND approval_status = 'approved'
                  AND owner_id = ?
                  AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
            """, (owner_id, now_iso))
            candidates = [cls._row_to_record(row) for row in cur.fetchall()]

            # Score candidates with token relevance weighted by confidence and recency
            scored: List[Tuple[float, str, MemoryRecord]] = []
            for mem in candidates:
                if allowed_categories and mem.category.value not in allowed_categories:
                    continue

                mem_text = (mem.content + " " + " ".join(mem.tags)).lower()
                matches = sum(1 for token in tokens if token in mem_text)
                if matches > 0:
                    lexical = matches / len(tokens)
                    conf_weight = 0.7 + 0.3 * max(0.0, min(1.0, float(mem.confidence or 1.0)))
                    scored.append((lexical * conf_weight, mem.updated_at or mem.created_at, mem))

            scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
            return [item[2] for item in scored[:limit]]
        finally:
            conn.close()

    @staticmethod
    def _row_to_record(row: Any) -> MemoryRecord:
        """Convert a SQLite Row into a MemoryRecord Pydantic model."""
        tags = []
        try:
            if row["tags_json"]:
                tags = json.loads(row["tags_json"])
        except Exception:
            tags = []

        return MemoryRecord(
            id=row["id"],
            category=MemoryCategoryEnum(row["category"]),
            content=row["content"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            source=MemorySourceEnum(row["source"]) if row["source"] in MemorySourceEnum._value2member_map_ else MemorySourceEnum.USER_EXPLICIT,
            approval_status=MemoryApprovalStatusEnum(row["approval_status"]),
            expires_at=row["expires_at"],
            status=MemoryStatusEnum(row["status"]),
            tags=tags,
            confidence=float(row["confidence"]) if row["confidence"] is not None else 1.0,
        )
