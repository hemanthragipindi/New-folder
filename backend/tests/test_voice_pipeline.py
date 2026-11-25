"""Unit tests for the end-to-end Voice Interaction Pipeline."""

import io
import wave
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import patch, AsyncMock, MagicMock

from app.main import app
from app.services.assistant_service import AssistantService
from app.services.stt_service import SpeechToTextService


def create_mock_voice_wav(duration: float = 1.0) -> bytes:
    t = np.linspace(0, duration, int(16000 * duration), endpoint=False)
    audio = (0.4 * np.sin(2 * np.pi * 350.0 * t) * 32767).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(audio.tobytes())
    return bio.getvalue()


class MockSegment:
    def __init__(self, text: str = "Voice command test"):
        self.text = text
        self.avg_logprob = -0.1


class MockWhisperModel:
    def transcribe(self, audio_data, **kwargs):
        return [MockSegment()], MagicMock(language="en")


@pytest.mark.asyncio
async def test_full_voice_turn_pipeline():
    """Verify that posting audio to /interact processes STT, AI reply, and returns synthesized TTS."""
    wav_bytes = create_mock_voice_wav(duration=1.0)

    # Mock Ollama chat and WhisperModel
    with patch(
        "app.services.ollama_service.OllamaService.chat",
        new_callable=AsyncMock,
        return_value="I hear you clearly Commander. Voice intelligence is fully operational.",
    ):
        with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/api/v1/voice/interact",
                    files={"file": ("voice_cmd.wav", wav_bytes, "audio/wav")},
                    data={"model": "llama3.2:latest"},
                )
                assert response.status_code == 200
                data = response.json()
                assert "transcript" in data
                assert "response_text" in data
                assert "audio_base64" in data
                assert data["audio_format"] == "audio/wav"
                assert data["duration_seconds"] > 0
                assert "state" in data
                assert data["state"] == "speaking"


@pytest.mark.asyncio
async def test_voice_status_aggregate_endpoint():
    """Verify the aggregate /api/v1/voice/status endpoint returns all subsystem health."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/status")
        assert response.status_code == 200
        data = response.json()
        assert data["is_ready"] is True
        assert "stt_status" in data
        assert "tts_status" in data
        assert "wake_word_status" in data
        assert "speaker_status" in data
        assert "active_input_device" in data
