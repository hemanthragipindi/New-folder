"""Data models for AI chat, Ollama integration, and conversation memory."""

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class MessageRole(str, Enum):
    """Roles in an AI conversation."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(BaseModel):
    """Single message in a conversation thread."""

    id: str
    conversation_id: str
    role: MessageRole
    content: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tokens: Optional[int] = None


class Conversation(BaseModel):
    """Metadata summary of a conversation."""

    id: str
    title: str
    model: str
    created_at: str
    updated_at: str
    message_count: int = 0


class ConversationWithMessages(Conversation):
    """Full conversation with message history."""

    messages: List[ChatMessage] = []


class CreateConversationRequest(BaseModel):
    """Request payload to create a new conversation."""

    title: Optional[str] = None
    model: Optional[str] = None


class ChatRequest(BaseModel):
    """Payload to send a message to the AI assistant."""

    message: str = Field(..., min_length=1, max_length=10000, description="User prompt text")
    conversation_id: Optional[str] = Field(None, description="Target conversation ID (creates new if omitted)")
    model: Optional[str] = Field(None, description="Optional override model name")
    client_message_id: Optional[str] = Field(None, max_length=128, description="Optional client idempotency ID for retry deduplication")


class ChatResponse(BaseModel):
    """Synchronous AI response schema."""

    response: str
    conversation_id: str
    model: str
    done: bool = True
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ModelInfo(BaseModel):
    """Metadata of an installed Ollama model."""

    name: str
    size: int = 0
    modified_at: str = ""
    parameter_size: Optional[str] = None
    quantization_level: Optional[str] = None


class ModelsListResponse(BaseModel):
    """List of locally discovered Ollama models."""

    models: List[ModelInfo]
    count: int


class AIStatusResponse(BaseModel):
    """Diagnostic status of the AI provider connection and model readiness."""

    is_connected: bool
    ollama_host: str
    selected_model: str
    model_available: bool
    installed_models: List[str]
    ollama_version: Optional[str] = None
    guidance: Optional[str] = None
    provider: str = "ollama"
    provider_ready: bool = False
    database_ready: bool = True
    auth_valid: bool = False
    auth_status: str = "anonymous"
    error_code: Optional[str] = None
