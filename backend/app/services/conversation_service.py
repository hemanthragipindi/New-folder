"""Conversation service managing persistent chat history, context retrieval, and personal data security."""

import uuid
from datetime import datetime, timezone
from typing import List, Optional
from app.config import get_settings
from app.core.errors import ResourceNotFoundError
from app.db.database import get_connection
from app.models.ai import (
    ChatMessage,
    Conversation,
    ConversationWithMessages,
    MessageRole,
)


class ConversationService:
    """Data access, security, and context management for conversations."""

    @staticmethod
    def _record_sync(
        entity_type: str,
        entity_id: str,
        operation: str,
        data: dict,
        owner_id: str = "primary_user",
        idempotency_key: Optional[str] = None,
    ) -> None:
        """Emit best-effort delta sync change log without breaking local writes."""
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
                idempotency_key=idempotency_key,
            )
        except Exception:
            pass

    @classmethod
    def create_conversation(
        cls,
        title: Optional[str] = None,
        model: Optional[str] = None,
        owner_id: str = "primary_user",
    ) -> Conversation:
        settings = get_settings()
        conv_id = f"conv_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        assigned_title = title.strip() if title and title.strip() else "New Conversation"
        assigned_model = model.strip() if model and model.strip() else settings.DEFAULT_OLLAMA_MODEL

        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO conversations (id, title, model, created_at, updated_at, owner_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (conv_id, assigned_title, assigned_model, now, now, owner_id),
            )
            conn.commit()
        finally:
            conn.close()

        cls._record_sync(
            "conversation",
            conv_id,
            "insert",
            {
                "id": conv_id,
                "title": assigned_title,
                "model": assigned_model,
                "created_at": now,
                "updated_at": now,
            },
            owner_id=owner_id,
        )

        return Conversation(
            id=conv_id,
            title=assigned_title,
            model=assigned_model,
            created_at=now,
            updated_at=now,
            message_count=0,
        )

    @classmethod
    def list_conversations(cls, owner_id: Optional[str] = None) -> List[Conversation]:
        """List conversations ordered by updated_at descending, filtered by owner if provided."""
        conn = get_connection()
        try:
            if owner_id:
                cursor = conn.execute(
                    """
                    SELECT c.id, c.title, c.model, c.created_at, c.updated_at,
                           COUNT(m.id) as message_count
                    FROM conversations c
                    LEFT JOIN messages m ON c.id = m.conversation_id
                    WHERE c.owner_id = ?
                    GROUP BY c.id
                    ORDER BY c.updated_at DESC, c.id DESC
                    """,
                    (owner_id,),
                )
            else:
                cursor = conn.execute(
                    """
                    SELECT c.id, c.title, c.model, c.created_at, c.updated_at,
                           COUNT(m.id) as message_count
                    FROM conversations c
                    LEFT JOIN messages m ON c.id = m.conversation_id
                    GROUP BY c.id
                    ORDER BY c.updated_at DESC, c.id DESC
                    """
                )
            rows = cursor.fetchall()
        finally:
            conn.close()

        return [
            Conversation(
                id=row["id"],
                title=row["title"],
                model=row["model"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                message_count=row["message_count"],
            )
            for row in rows
        ]

    @classmethod
    def conversation_exists(cls, conversation_id: str) -> bool:
        """Check whether a conversation ID exists across any owner (without returning its contents)."""
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            return row is not None
        finally:
            conn.close()

    @classmethod
    def get_conversation(
        cls, conversation_id: str, owner_id: Optional[str] = None
    ) -> Optional[ConversationWithMessages]:
        """Retrieve conversation by ID along with its chronological message history.
        Enforces ownership validation if owner_id is provided.
        """
        conn = get_connection()
        try:
            if owner_id:
                conv_row = conn.execute(
                    "SELECT * FROM conversations WHERE id = ? AND owner_id = ?",
                    (conversation_id, owner_id),
                ).fetchone()
            else:
                conv_row = conn.execute(
                    "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
                ).fetchone()

            if not conv_row:
                return None

            msg_rows = conn.execute(
                """
                SELECT id, conversation_id, role, content, created_at, tokens
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at ASC, id ASC
                """,
                (conversation_id,),
            ).fetchall()
        finally:
            conn.close()

        messages = [
            ChatMessage(
                id=m["id"],
                conversation_id=m["conversation_id"],
                role=MessageRole(m["role"]),
                content=m["content"],
                created_at=m["created_at"],
                tokens=m["tokens"],
            )
            for m in msg_rows
        ]

        return ConversationWithMessages(
            id=conv_row["id"],
            title=conv_row["title"],
            model=conv_row["model"],
            created_at=conv_row["created_at"],
            updated_at=conv_row["updated_at"],
            message_count=len(messages),
            messages=messages,
        )

    @classmethod
    def update_conversation_title(
        cls, conversation_id: str, title: str, owner_id: Optional[str] = None
    ) -> Optional[Conversation]:
        """Rename a conversation safely and propagate to sync change log."""
        clean_title = (title or "").strip()[:120]
        if not clean_title:
            return None
        now = datetime.now(timezone.utc).isoformat()
        conn = get_connection()
        try:
            if owner_id:
                cursor = conn.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
                    (clean_title, now, conversation_id, owner_id),
                )
            else:
                cursor = conn.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                    (clean_title, now, conversation_id),
                )
            if cursor.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT id, title, model, created_at, updated_at, owner_id FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()
            conn.commit()
        finally:
            conn.close()

        if not row:
            return None

        resolved_owner = row["owner_id"] if "owner_id" in row.keys() and row["owner_id"] else (owner_id or "primary_user")
        cls._record_sync(
            "conversation",
            conversation_id,
            "update",
            {
                "id": row["id"],
                "title": row["title"],
                "model": row["model"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            },
            owner_id=resolved_owner,
        )
        return Conversation(
            id=row["id"],
            title=row["title"],
            model=row["model"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            message_count=0,
        )

    @classmethod
    def delete_conversation(cls, conversation_id: str, owner_id: Optional[str] = None) -> bool:
        """Delete a conversation and its messages. Returns False if not found or unauthorized."""
        resolved_owner = owner_id or "primary_user"
        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT owner_id FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if existing and "owner_id" in existing.keys() and existing["owner_id"]:
                resolved_owner = existing["owner_id"]

            if owner_id:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ? AND owner_id = ?",
                    (conversation_id, owner_id),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ?", (conversation_id,)
                )
            deleted = cursor.rowcount > 0
            conn.commit()
        finally:
            conn.close()

        if deleted:
            cls._record_sync(
                "conversation",
                conversation_id,
                "delete",
                {"id": conversation_id, "deleted_at": datetime.now(timezone.utc).isoformat()},
                owner_id=resolved_owner,
            )
        return deleted

    @classmethod
    def delete_all_conversations(cls, owner_id: str = "primary_user") -> int:
        """Data retention purge: deletes all conversations and cascade messages for an owner."""
        conn = get_connection()
        try:
            ids = [
                r["id"]
                for r in conn.execute("SELECT id FROM conversations WHERE owner_id = ?", (owner_id,)).fetchall()
            ]
            cursor = conn.execute(
                "DELETE FROM conversations WHERE owner_id = ?", (owner_id,)
            )
            count = cursor.rowcount
            conn.commit()
        finally:
            conn.close()

        for cid in ids:
            cls._record_sync(
                "conversation",
                cid,
                "delete",
                {"id": cid, "deleted_at": datetime.now(timezone.utc).isoformat()},
                owner_id=owner_id,
            )
        return count

    @classmethod
    def delete_message(
        cls, conversation_id: str, message_id: str, owner_id: Optional[str] = None
    ) -> bool:
        """Delete a single message with ownership check and propagate tombstone."""
        conn = get_connection()
        try:
            conv_row = conn.execute(
                "SELECT id, owner_id FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()
            if not conv_row:
                return False
            conv_owner = conv_row["owner_id"] if "owner_id" in conv_row.keys() and conv_row["owner_id"] else "primary_user"
            if owner_id and conv_owner != owner_id:
                return False
            cursor = conn.execute(
                "DELETE FROM messages WHERE id = ? AND conversation_id = ?",
                (message_id, conversation_id),
            )
            deleted = cursor.rowcount > 0
            if deleted:
                conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (datetime.now(timezone.utc).isoformat(), conversation_id),
                )
            conn.commit()
        finally:
            conn.close()

        if deleted:
            cls._record_sync(
                "message",
                message_id,
                "delete",
                {"id": message_id, "conversation_id": conversation_id},
                owner_id=conv_owner,
            )
        return deleted

    @classmethod
    def add_message(
        cls,
        conversation_id: str,
        role: MessageRole,
        content: str,
        tokens: Optional[int] = None,
        owner_id: Optional[str] = None,
        client_message_id: Optional[str] = None,
    ) -> ChatMessage:
        """Append a message to a conversation with ownership verification, deduplication, and credential scrubbing."""
        from app.services.personal_memory_service import PersonalMemoryService
        sanitized_content = PersonalMemoryService.sanitize_content(content)

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()

        conn = get_connection()
        try:
            if owner_id:
                conv_row = conn.execute(
                    "SELECT id, title, owner_id FROM conversations WHERE id = ? AND owner_id = ?",
                    (conversation_id, owner_id),
                ).fetchone()
            else:
                conv_row = conn.execute(
                    "SELECT id, title, owner_id FROM conversations WHERE id = ?", (conversation_id,)
                ).fetchone()

            if not conv_row:
                raise ResourceNotFoundError(f"Conversation '{conversation_id}' does not exist.")

            resolved_owner = conv_row["owner_id"] if "owner_id" in conv_row.keys() and conv_row["owner_id"] else (owner_id or "primary_user")

            if client_message_id:
                existing_msg = conn.execute(
                    """
                    SELECT id, conversation_id, role, content, created_at, tokens
                    FROM messages
                    WHERE conversation_id = ? AND client_message_id = ?
                    """,
                    (conversation_id, client_message_id),
                ).fetchone()
                if existing_msg:
                    return ChatMessage(
                        id=existing_msg["id"],
                        conversation_id=existing_msg["conversation_id"],
                        role=MessageRole(existing_msg["role"]),
                        content=existing_msg["content"],
                        created_at=existing_msg["created_at"],
                        tokens=existing_msg["tokens"],
                    )

            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, created_at, tokens, client_message_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, conversation_id, role.value, sanitized_content, now, tokens, client_message_id),
            )

            # Auto-update title from first user message if title is default
            new_title = conv_row["title"]
            if conv_row["title"] == "New Conversation" and role == MessageRole.USER:
                clean_content = " ".join(sanitized_content.strip().split())
                new_title = clean_content[:40] + ("..." if len(clean_content) > 40 else "")

            conn.execute(
                """
                UPDATE conversations
                SET updated_at = ?, title = ?
                WHERE id = ?
                """,
                (now, new_title, conversation_id),
            )
            conn.commit()
        finally:
            conn.close()

        cls._record_sync(
            "message",
            msg_id,
            "insert",
            {
                "id": msg_id,
                "conversation_id": conversation_id,
                "role": role.value,
                "content": sanitized_content,
                "created_at": now,
                "tokens": tokens,
            },
            owner_id=resolved_owner,
            idempotency_key=client_message_id,
        )

        return ChatMessage(
            id=msg_id,
            conversation_id=conversation_id,
            role=role,
            content=sanitized_content,
            created_at=now,
            tokens=tokens,
        )

    @classmethod
    def get_context_messages(
        cls,
        conversation_id: str,
        limit: Optional[int] = None,
        owner_id: Optional[str] = None,
    ) -> List[ChatMessage]:
        """Fetch the last `limit` messages in chronological order for LLM context."""
        settings = get_settings()
        actual_limit = limit or settings.MAX_CONTEXT_MESSAGES

        conn = get_connection()
        try:
            if owner_id:
                owned = conn.execute(
                    "SELECT 1 FROM conversations WHERE id = ? AND owner_id = ?",
                    (conversation_id, owner_id),
                ).fetchone()
                if not owned:
                    return []

            cursor = conn.execute(
                """
                SELECT id, conversation_id, role, content, created_at, tokens
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
                """,
                (conversation_id, actual_limit),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()

        messages = [
            ChatMessage(
                id=m["id"],
                conversation_id=m["conversation_id"],
                role=MessageRole(m["role"]),
                content=m["content"],
                created_at=m["created_at"],
                tokens=m["tokens"],
            )
            for m in reversed(rows)
        ]
        return messages
