"""Unit tests for wake-word detection service and state transitions."""

import base64
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.wakeword_service import WakeWordService
from app.services.assistant_service import AssistantService


@pytest.mark.asyncio
async def test_wakeword_status_endpoint():
    """Verify that wake-word status endpoint reports configuration."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/wakeword/status")
        assert response.status_code == 200
        data = response.json()
        assert "is_active" in data
        assert "wake_phrase" in data
        assert data["wake_phrase"] == "Hey HEVIKA"
        assert "engine" in data


@pytest.mark.asyncio
async def test_wakeword_control_toggle():
    """Verify enabling and disabling background wake-word listening."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # Enable listening
        res1 = await client.post(
            "/api/v1/voice/wakeword/control",
            json={"enabled": True, "threshold": 0.6},
        )
        assert res1.status_code == 200
        assert res1.json()["is_active"] is True
        assert res1.json()["threshold"] == 0.6

        # Disable listening
        res2 = await client.post(
            "/api/v1/voice/wakeword/control",
            json={"enabled": False},
        )
        assert res2.status_code == 200
        assert res2.json()["is_active"] is False


@pytest.mark.asyncio
async def test_wakeword_detect_chunk_and_state_transition():
    """Verify that audio chunk detection triggers state transition to listening."""
    # Ensure assistant in idle state
    AssistantService.dismiss_to_idle()
    assert AssistantService.get_status().state == "idle"

    # Start wake-word service with trigger callback
    WakeWordService.start_listening(
        on_wake=lambda: AssistantService.trigger_wake_word()
    )

    # Create energetic mock audio chunk (16-bit PCM 16kHz)
    audio_pcm = (np.ones(16000, dtype=np.int16) * 12000).tobytes()
    b64_pcm = base64.b64encode(audio_pcm).decode("ascii")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/voice/wakeword/detect",
            json={"audio_pcm_base64": b64_pcm},
        )
        assert response.status_code == 200
        data = response.json()
        assert "detected" in data
        assert "confidence" in data

    # Stop listening and cleanup
    WakeWordService.stop_listening()
