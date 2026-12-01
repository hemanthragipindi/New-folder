"""Voice interaction pipeline coordinating STT, Ollama AI, and TTS."""

import logging
import time
from typing import Optional, Dict, Any

from app.services.stt_service import SpeechToTextService
from app.services.tts_service import TextToSpeechService
from app.services.groq_service import GroqService
from app.services.ollama_service import OllamaService
from app.services.conversation_service import ConversationService
from app.services.assistant_service import AssistantService
from app.services.action_intent_service import ActionIntentService
from app.services.voice_performance_service import VoicePerformanceService
from app.models.assistant import AssistantStateUpdateRequest
from app.models.ai import MessageRole
from app.config import get_settings

logger = logging.getLogger("hevika.voice.pipeline")


class VoicePipelineService:
    """Coordinates end-to-end voice flow: Audio In -> STT -> Ollama -> TTS -> Audio Out."""

    @classmethod
    async def process_voice_turn(
        cls,
        audio_bytes: bytes,
        conversation_id: Optional[str] = None,
        model: Optional[str] = None,
        voice_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute full voice interaction pipeline with state machine synchronization and latency tracking."""
        t_total_start = time.perf_counter()

        # 1. Update assistant state to listening
        AssistantService.update_status(AssistantStateUpdateRequest(state="listening"))

        # 2. Speech-to-Text
        t_stt_start = time.perf_counter()
        try:
            stt_result = SpeechToTextService.transcribe(audio_bytes)
            user_transcript = stt_result.text.strip()
        except Exception as err:
            logger.error(f"STT error in voice pipeline: {err}")
            AssistantService.update_status(AssistantStateUpdateRequest(state="idle"))
            raise ValueError(f"Speech transcription failed: {err}")
        stt_duration_ms = (time.perf_counter() - t_stt_start) * 1000.0

        if not user_transcript:
            AssistantService.update_status(AssistantStateUpdateRequest(state="idle"))
            return {
                "transcript": "",
                "response_text": "I didn't catch that. Could you please speak again?",
                "audio_base64": None,
                "state": "idle",
            }

        # 3. Transition to thinking
        AssistantService.update_status(
            AssistantStateUpdateRequest(state="thinking", current_transcript=user_transcript)
        )

        # 4. Generate AI response via Action Intent Service or Ollama
        actual_conv_id = conversation_id
        if not actual_conv_id:
            conv = ConversationService.create_conversation(title="Voice Interaction", model=model)
            actual_conv_id = conv.id

        ConversationService.add_message(actual_conv_id, MessageRole.USER, user_transcript)

        # Check for direct System Intelligence Action Intents (Module 1-6)
        t_intent_start = time.perf_counter()
        intent_reply = ActionIntentService.evaluate_intent(user_transcript)
        intent_duration_ms = (time.perf_counter() - t_intent_start) * 1000.0

        t_ai_start = time.perf_counter()
        if intent_reply:
            ai_reply = intent_reply
            ConversationService.add_message(actual_conv_id, MessageRole.ASSISTANT, ai_reply)
            ai_duration_ms = (time.perf_counter() - t_ai_start) * 1000.0
        else:
            history = ConversationService.get_context_messages(actual_conv_id, limit=get_settings().MAX_CONTEXT_MESSAGES)
            context_payload = [{"role": "system", "content": get_settings().HEVIKA_SYSTEM_PROMPT}]
            for m in history:
                context_payload.append({"role": m.role.value, "content": m.content})

            try:
                settings = get_settings()
                if settings.AI_PROVIDER == "groq" and settings.GROQ_API_KEY:
                    ai_reply = await GroqService.chat(context_payload, model=model or settings.GROQ_MODEL)
                else:
                    ai_reply = await OllamaService.chat(context_payload, model=model)
                ConversationService.add_message(actual_conv_id, MessageRole.ASSISTANT, ai_reply)
            except Exception as ai_err:
                logger.warning(f"AI generation fallback in voice pipeline: {ai_err}")
                ai_reply = f"I heard you say: '{user_transcript}'. Cloud AI service is temporarily unreachable."
                ConversationService.add_message(actual_conv_id, MessageRole.ASSISTANT, ai_reply)
            ai_duration_ms = (time.perf_counter() - t_ai_start) * 1000.0

        # 5. Transition to speaking and synthesize speech via TTS
        AssistantService.update_status(
            AssistantStateUpdateRequest(state="speaking", last_response=ai_reply)
        )

        t_tts_start = time.perf_counter()
        tts_result = TextToSpeechService.synthesize(ai_reply, voice_id=voice_id)
        tts_duration_ms = (time.perf_counter() - t_tts_start) * 1000.0
        total_duration_ms = (time.perf_counter() - t_total_start) * 1000.0

        # Record metrics
        VoicePerformanceService.record_voice_turn(
            stt_ms=stt_duration_ms,
            intent_ms=intent_duration_ms,
            ai_ms=ai_duration_ms,
            tts_ms=tts_duration_ms,
            total_ms=total_duration_ms,
        )

        # 6. Return payload
        return {
            "transcript": user_transcript,
            "response_text": ai_reply,
            "conversation_id": actual_conv_id,
            "audio_base64": tts_result.audio_base64,
            "audio_format": tts_result.audio_format,
            "duration_seconds": tts_result.duration_seconds,
            "engine_used": tts_result.engine_used,
            "state": "speaking",
            "latency_ms": {
                "stt": round(stt_duration_ms, 1),
                "intent": round(intent_duration_ms, 1),
                "ai": round(ai_duration_ms, 1),
                "tts": round(tts_duration_ms, 1),
                "total": round(total_duration_ms, 1),
            },
        }
