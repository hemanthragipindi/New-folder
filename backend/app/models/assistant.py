"""Assistant state models for HEVIKA AI Floating Assistant."""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class AssistantStateEnum(str, Enum):
    """Lifecycle states of the floating voice assistant."""

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"


class AssistantStatus(BaseModel):
    """Current runtime state of the floating assistant."""

    state: AssistantStateEnum = AssistantStateEnum.IDLE
    overlay_visible: bool = False
    wake_word_active: bool = False
    wake_event_id: int = 0
    wake_phrase: str = "Hey HEVIKA"
    current_transcript: Optional[str] = None
    last_response: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AssistantStateUpdateRequest(BaseModel):
    """Payload to update the assistant interaction state."""

    state: Optional[AssistantStateEnum] = None
    overlay_visible: Optional[bool] = None
    wake_word_active: Optional[bool] = None
    wake_event_id: Optional[int] = None
    wake_phrase: Optional[str] = None
    current_transcript: Optional[str] = None
    last_response: Optional[str] = None
