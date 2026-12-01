"""Assistant service managing state transitions for the floating assistant."""

from datetime import datetime, timezone
import threading
from typing import Optional
from app.models.assistant import AssistantStateEnum, AssistantStateUpdateRequest, AssistantStatus


class AssistantService:
    """Thread-safe state manager for the floating assistant experience."""

    _lock = threading.Lock()
    _wake_counter: int = 0
    _status: AssistantStatus = AssistantStatus(
        state=AssistantStateEnum.IDLE,
        overlay_visible=False,
        wake_word_active=False,
        wake_event_id=0,
        wake_phrase="Hey HEVIKA",
        current_transcript=None,
        last_response="HEVIKA AI is on standby. Ready for your voice command.",
    )

    @classmethod
    def get_status(cls) -> AssistantStatus:
        with cls._lock:
            return cls._status.model_copy()

    @classmethod
    def update_status(cls, update: AssistantStateUpdateRequest) -> AssistantStatus:
        with cls._lock:
            data = cls._status.model_dump()
            if update.state is not None:
                data["state"] = update.state
            if update.overlay_visible is not None:
                data["overlay_visible"] = update.overlay_visible
            if update.wake_word_active is not None:
                data["wake_word_active"] = update.wake_word_active
            if update.wake_event_id is not None:
                data["wake_event_id"] = update.wake_event_id
            if update.wake_phrase is not None:
                data["wake_phrase"] = update.wake_phrase
            if update.current_transcript is not None:
                data["current_transcript"] = update.current_transcript
            if update.last_response is not None:
                data["last_response"] = update.last_response

            data["updated_at"] = datetime.now(timezone.utc).isoformat()
            cls._status = AssistantStatus(**data)
            return cls._status.model_copy()

    @classmethod
    def trigger_wake_word(cls, wake_phrase: Optional[str] = None) -> AssistantStatus:
        """Record wake word activation and move assistant into listening state."""
        with cls._lock:
            cls._wake_counter += 1
            cls._status = AssistantStatus(
                state=AssistantStateEnum.LISTENING,
                overlay_visible=True,
                wake_word_active=True,
                wake_event_id=cls._wake_counter,
                wake_phrase=wake_phrase or cls._status.wake_phrase or "Hey HEVIKA",
                current_transcript="Listening...",
                last_response=None,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            return cls._status.model_copy()

    @classmethod
    def dismiss_to_idle(cls) -> AssistantStatus:
        """Return assistant to idle standby and hide overlay."""
        with cls._lock:
            cls._status = AssistantStatus(
                state=AssistantStateEnum.IDLE,
                overlay_visible=False,
                wake_word_active=cls._status.wake_word_active,
                wake_event_id=cls._wake_counter,
                wake_phrase=cls._status.wake_phrase,
                current_transcript=None,
                last_response=cls._status.last_response or "Standby",
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            return cls._status.model_copy()
