"""Unit tests for Biometric Speaker Verification service and endpoints."""

import io
import wave
import base64
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


def create_speaker_audio_sample(freq: float = 220.0, duration: float = 1.0) -> bytes:
    """Helper to generate an audio sample with specific acoustic timbre."""
    t = np.linspace(0, duration, int(16000 * duration), endpoint=False)
    audio = (0.5 * np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(audio.tobytes())
    return bio.getvalue()


@pytest.mark.asyncio
async def test_speaker_status_and_evaluation():
    """Verify that speaker status endpoint returns research and limitation notices."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/voice/speaker/status")
        assert response.status_code == 200
        data = response.json()
        assert "enabled" in data
        assert "research_evaluation" in data
        assert "False Acceptance" in data["research_evaluation"]
        assert "False Rejection" in data["research_evaluation"]


@pytest.mark.asyncio
async def test_speaker_opt_in_enrollment_and_verification():
    """Verify explicit opt-in enrollment and subsequent acoustic matching."""
    sample_a = create_speaker_audio_sample(freq=300.0, duration=1.0)
    b64_a = base64.b64encode(sample_a).decode("ascii")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        # 1. Enroll speaker
        enroll_res = await client.post(
            "/api/v1/voice/speaker/enroll",
            json={"speaker_name": "Test Commander", "audio_base64": b64_a},
        )
        assert enroll_res.status_code == 200
        profile = enroll_res.json()
        assert profile["speaker_name"] == "Test Commander"
        assert "profile_id" in profile
        profile_id = profile["profile_id"]

        # 2. Verify with matching audio
        verify_res = await client.post(
            "/api/v1/voice/speaker/verify",
            json={"profile_id": profile_id, "audio_base64": b64_a},
        )
        assert verify_res.status_code == 200
        vdata = verify_res.json()
        assert "matched" in vdata
        assert "similarity_score" in vdata
        assert vdata["matched"] is True
        assert vdata["similarity_score"] >= 0.75
