"""Unit tests for Text-to-Speech (TTS) service, voices, and synthesis."""

import io
import wave
import base64
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.tts_service import TextToSpeechService


@pytest.mark.asyncio
async def test_list_tts_voices_endpoint():
    """Verify listing available TTS voices across active and fallback engines."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/tts/voices")
        assert response.status_code == 200
        data = response.json()
        assert "voices" in data
        assert "selected_voice_id" in data
        assert "active_engine" in data
        assert len(data["voices"]) > 0


@pytest.mark.asyncio
async def test_synthesize_speech_success():
    """Verify synthesizing text into a base64 encoded WAV audio response."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/voice/tts",
            json={
                "text": "Hello, I am HEVIKA AI desktop assistant.",
                "rate": 1.0,
                "volume": 0.9,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "audio_base64" in data
        assert data["audio_format"] == "audio/wav"
        assert data["duration_seconds"] > 0
        assert "engine_used" in data

        # Verify decoded bytes form a valid WAV file
        wav_bytes = base64.b64decode(data["audio_base64"])
        with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
            assert wav.getnchannels() in [1, 2]
            assert wav.getframerate() > 0


@pytest.mark.asyncio
async def test_synthesize_stream_wav():
    """Verify streaming raw binary audio/wav output."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/voice/tts/stream",
            json={"text": "Streaming voice test."},
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert len(response.content) > 44  # Valid WAV header + frames


@pytest.mark.asyncio
async def test_synthesize_rejects_empty_text():
    """Verify that synthesizing empty text is rejected with 422 or 400 validation error."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/voice/tts",
            json={"text": ""},
        )
        assert response.status_code in [400, 422]
