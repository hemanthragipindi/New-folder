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

        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, title, model, created_at, updated_at, owner_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (conv_id, assigned_title, assigned_model, now, now, owner_id),
            )
            conn.commit()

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
        with get_connection() as conn:
            if owner_id:
                cursor = conn.execute(
                    """
                    SELECT c.id, c.title, c.model, c.created_at, c.updated_at,
                           COUNT(m.id) as message_count
                    FROM conversations c
                    LEFT JOIN messages m ON c.id = m.conversation_id
                    WHERE c.owner_id = ?
                    GROUP BY c.id
                    ORDER BY c.updated_at DESC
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
                    ORDER BY c.updated_at DESC
                    """
                )
            rows = cursor.fetchall()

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
    def get_conversation(
        cls, conversation_id: str, owner_id: Optional[str] = None
    ) -> Optional[ConversationWithMessages]:
        """Retrieve conversation by ID along with its chronological message history.
        Enforces ownership validation if owner_id is provided.
        """
        with get_connection() as conn:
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
                ORDER BY created_at ASC
                """,
                (conversation_id,),
            ).fetchall()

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
    def delete_conversation(cls, conversation_id: str, owner_id: Optional[str] = None) -> bool:
        """Delete a conversation and its messages. Returns False if not found or unauthorized."""
        with get_connection() as conn:
            if owner_id:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ? AND owner_id = ?",
                    (conversation_id, owner_id),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM conversations WHERE id = ?", (conversation_id,)
                )
            conn.commit()
            return cursor.rowcount > 0

    @classmethod
    def delete_all_conversations(cls, owner_id: str = "primary_user") -> int:
        """Data retention purge: deletes all conversations and cascade messages for an owner."""
        with get_connection() as conn:
            cursor = conn.execute(
                "DELETE FROM conversations WHERE owner_id = ?", (owner_id,)
            )
            conn.commit()
            return cursor.rowcount

    @classmethod
    def add_message(
        cls,
        conversation_id: str,
        role: MessageRole,
        content: str,
        tokens: Optional[int] = None,
    ) -> ChatMessage:
        """Append a message to a conversation with sensitive credential scrubbing."""
        # Scrub credentials from chat message history
        from app.services.personal_memory_service import PersonalMemoryService
        sanitized_content = PersonalMemoryService.sanitize_content(content)

        msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()

        with get_connection() as conn:
            conv_row = conn.execute(
                "SELECT id, title FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone()

            if not conv_row:
                raise ResourceNotFoundError(f"Conversation '{conversation_id}' does not exist.")

            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, created_at, tokens)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (msg_id, conversation_id, role.value, sanitized_content, now, tokens),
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
        cls, conversation_id: str, limit: Optional[int] = None
    ) -> List[ChatMessage]:
        """Fetch the last `limit` messages in chronological order for LLM context."""
        settings = get_settings()
        actual_limit = limit or settings.MAX_CONTEXT_MESSAGES

        with get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT id, conversation_id, role, content, created_at, tokens
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (conversation_id, actual_limit),
            )
            rows = cursor.fetchall()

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
