"""Unit tests for Speech-to-Text (faster-whisper) service and endpoints."""

import io
import wave
import base64
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import patch, MagicMock

from app.main import app
from app.services.stt_service import SpeechToTextService


def create_mock_wav(duration: float = 1.0, sample_rate: int = 16000) -> bytes:
    """Helper to generate a clean synthetic WAV audio buffer."""
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    # 440 Hz tone with audible amplitude
    audio = (0.5 * np.sin(2 * np.pi * 440.0 * t) * 32767).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(audio.tobytes())
    return bio.getvalue()


class MockSegment:
    def __init__(self, text: str = "Hello HEVIKA voice test"):
        self.text = text
        self.avg_logprob = -0.15


class MockWhisperModel:
    def transcribe(self, audio_data, **kwargs):
        return [MockSegment()], MagicMock(language="en")


@pytest.mark.asyncio
async def test_stt_status_endpoint():
    """Verify that the STT status endpoint returns configuration metadata."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/stt/status")
        assert response.status_code == 200
        data = response.json()
        assert "engine" in data
        assert "model_size" in data
        assert "supported_models" in data
        assert "sample_rate" in data
        assert data["sample_rate"] == 16000


@pytest.mark.asyncio
async def test_transcribe_base64_success():
    """Verify successful transcription of a base64 encoded audio payload."""
    wav_bytes = create_mock_wav(duration=1.0)
    b64_audio = base64.b64encode(wav_bytes).decode("ascii")

    # Mock WhisperModel instance to prevent downloading weights in test
    with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/v1/voice/stt",
                json={"audio_base64": b64_audio, "language": "en"},
            )
            assert response.status_code == 200
            data = response.json()
            assert "text" in data
            assert "confidence" in data
            assert "duration_seconds" in data
            assert data["duration_seconds"] > 0.5


@pytest.mark.asyncio
async def test_transcribe_upload_file():
    """Verify multipart file upload transcription."""
    wav_bytes = create_mock_wav(duration=1.2)

    with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/v1/voice/stt/upload",
                files={"file": ("test.wav", wav_bytes, "audio/wav")},
                data={"language": "en"},
            )
            assert response.status_code == 200
            data = response.json()
            assert "text" in data
            assert data["duration_seconds"] >= 1.0


@pytest.mark.asyncio
async def test_transcribe_rejects_empty_audio():
    """Verify that an empty or near-empty audio buffer returns a 400 Bad Request."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/voice/stt",
            json={"audio_base64": "", "language": "en"},
        )
        assert response.status_code == 400


def test_stt_resource_cleanup():
    """Verify model release / cleanup properly frees memory references."""
    SpeechToTextService._model = MockWhisperModel()
    SpeechToTextService._current_model_size = "base"
    SpeechToTextService.release_model()
    assert SpeechToTextService._model is None
    assert SpeechToTextService._current_model_size is None
