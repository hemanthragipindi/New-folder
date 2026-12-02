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


def _encode_real_container_audio(fmt: str, codec: str, duration: float = 1.25, sample_rate: int = 48000) -> bytes:
    """Synthesize a real encoded audio container (WebM/Opus or OGG/Opus) using PyAV."""
    import av

    buf = io.BytesIO()
    container = av.open(buf, mode="w", format=fmt)
    stream = container.add_stream(codec, rate=sample_rate, layout="mono")
    total_samples = int(duration * sample_rate)
    t = np.linspace(0, duration, total_samples, endpoint=False)
    tone = (0.4 * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32)

    chunk_size = 960
    for start in range(0, len(tone), chunk_size):
        seg = tone[start : start + chunk_size]
        if len(seg) < chunk_size:
            seg = np.pad(seg, (0, chunk_size - len(seg)))
        frame = av.AudioFrame.from_ndarray(seg.reshape(1, -1), format="flt", layout="mono")
        frame.sample_rate = sample_rate
        for packet in stream.encode(frame):
            container.mux(packet)
    for packet in stream.encode(None):
        container.mux(packet)
    container.close()
    return buf.getvalue()


@pytest.mark.asyncio
async def test_transcribe_upload_real_webm_opus_and_mislabeled_extension():
    """H-018: Decode real WebM/Opus browser recordings cleanly (including legacy .wav filename)."""
    webm_bytes = _encode_real_container_audio("webm", "libopus", duration=1.5, sample_rate=48000)
    assert webm_bytes.startswith(b"\x1a\x45\xdf\xa3")

    with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for fname, ctype in [
                ("recording.webm", "audio/webm;codecs=opus"),
                ("audio.wav", "audio/webm"),
            ]:
                response = await client.post(
                    "/api/v1/voice/stt/upload",
                    files={"file": (fname, webm_bytes, ctype)},
                    data={"language": "en"},
                )
                assert response.status_code == 200
                data = response.json()
                assert data["text"] == "Hello HEVIKA voice test"
                assert data["duration_seconds"] >= 1.2


@pytest.mark.asyncio
async def test_transcribe_upload_real_ogg_opus():
    """H-018: Decode real OGG/Opus browser recordings cleanly."""
    ogg_bytes = _encode_real_container_audio("ogg", "libopus", duration=1.0, sample_rate=48000)
    assert ogg_bytes.startswith(b"OggS")

    with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/v1/voice/stt/upload",
                files={"file": ("recording.ogg", ogg_bytes, "audio/ogg;codecs=opus")},
                data={"language": "en"},
            )
            assert response.status_code == 200
            assert response.json()["duration_seconds"] >= 0.8


def test_decode_audio_resamples_without_truncation():
    """H-018: Verify multi-channel 44.1kHz WAV resamples cleanly to 16kHz mono without truncation."""
    sample_rate = 44100
    duration = 12.0  # Longer than short clips to verify zero truncation
    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    left = (0.3 * np.sin(2 * np.pi * 440.0 * t) * 32767).astype(np.int16)
    right = (0.3 * np.sin(2 * np.pi * 880.0 * t) * 32767).astype(np.int16)
    stereo = np.column_stack([left, right])

    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(stereo.tobytes())

    audio_16k, decoded_duration = SpeechToTextService.decode_audio_bytes(
        bio.getvalue(), filename="long.wav", content_type="audio/wav"
    )
    assert decoded_duration == pytest.approx(duration, abs=0.05)
    assert len(audio_16k) == pytest.approx(int(16000 * duration), abs=50)


@pytest.mark.asyncio
async def test_transcribe_base64_webm_data_url_and_validation_errors():
    """H-018: Verify base64 data URL WebM upload succeeds and malformed inputs return explicit HTTP errors."""
    webm_bytes = _encode_real_container_audio("webm", "libopus", duration=0.8, sample_rate=48000)
    data_url = "data:audio/webm;codecs=opus;base64," + base64.b64encode(webm_bytes).decode("ascii")

    with patch.object(SpeechToTextService, "_model", MockWhisperModel()):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            ok_res = await client.post(
                "/api/v1/voice/stt",
                json={"audio_base64": data_url, "language": "en"},
            )
            assert ok_res.status_code == 200

            corrupt_webm = await client.post(
                "/api/v1/voice/stt/upload",
                files={"file": ("broken.webm", b"\x1a\x45\xdf\xa3corrupted_webm_payload_bytes_here", "audio/webm")},
                data={"language": "en"},
            )
            assert corrupt_webm.status_code == 422
            assert "WEBM" in corrupt_webm.json()["error"]["message"]

            odd_pcm = await client.post(
                "/api/v1/voice/stt/upload",
                files={"file": ("raw.pcm", b"\x00\x01" * 20 + b"\x01", "audio/pcm")},
                data={"language": "en"},
            )
            assert odd_pcm.status_code == 422

            wrong_mime = await client.post(
                "/api/v1/voice/stt/upload",
                files={"file": ("notes.txt", b"hello world " * 10, "text/plain")},
                data={"language": "en"},
            )
            assert wrong_mime.status_code == 415
