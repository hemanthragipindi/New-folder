"""Comprehensive verification probe for all HEVIKA AI endpoints across Phases 1, 2, and 3."""

import asyncio
import sys
import base64
import io
import wave
import numpy as np
from pathlib import Path

# Force unbuffered stdout for instant streaming feedback
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

# Add backend directory to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import httpx
from app.main import app




def create_test_wav(duration: float = 1.0) -> bytes:
    t = np.linspace(0, duration, int(16000 * duration), endpoint=False)
    audio = (0.3 * np.sin(2 * np.pi * 400.0 * t) * 32767).astype(np.int16)
    bio = io.BytesIO()
    with wave.open(bio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(audio.tobytes())
    return bio.getvalue()


async def verify() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
        print("=== HEVIKA AI COMPLETE ENDPOINT VERIFICATION (PHASE 1 + 2 + 3) ===\n")

        # 1. GET /
        r_root = await client.get("/")
        assert r_root.status_code == 200
        print(f"[OK] GET / -> Status {r_root.status_code} | Product: {r_root.json().get('product')}")

        # 2. GET /health
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        print(f"[OK] GET /health -> Status {r_health.status_code} | Server: {r_health.json().get('status')}")

        # 3. GET /api/v1/info
        r_info = await client.get("/api/v1/info")
        assert r_info.status_code == 200
        print(f"[OK] GET /api/v1/info -> Status {r_info.status_code} | Version: {r_info.json().get('version')}")

        # 4. GET /api/v1/assistant/state
        r_ast = await client.get("/api/v1/assistant/state")
        assert r_ast.status_code == 200
        print(f"[OK] GET /api/v1/assistant/state -> Status {r_ast.status_code} | State: {r_ast.json().get('state')}")

        # 5. POST /api/v1/assistant/wake
        r_wake = await client.post("/api/v1/assistant/wake")
        assert r_wake.status_code == 200
        print(f"[OK] POST /api/v1/assistant/wake -> Status {r_wake.status_code} | State: {r_wake.json().get('state')}")

        # 6. POST /api/v1/assistant/dismiss
        r_dismiss = await client.post("/api/v1/assistant/dismiss")
        assert r_dismiss.status_code == 200
        print(f"[OK] POST /api/v1/assistant/dismiss -> Status {r_dismiss.status_code} | State: {r_dismiss.json().get('state')}")

        # === Phase 2: Local AI Endpoints ===
        # 7. GET /api/v1/ai/status
        r_aistat = await client.get("/api/v1/ai/status")
        assert r_aistat.status_code == 200
        stat_data = r_aistat.json()
        print(f"[OK] GET /api/v1/ai/status -> Status 200 | Ollama Connected: {stat_data.get('is_connected')}")

        # 8. GET /api/v1/ai/models
        r_models = await client.get("/api/v1/ai/models")
        assert r_models.status_code == 200
        print(f"[OK] GET /api/v1/ai/models -> Status 200 | Locally Discovered Models: {r_models.json().get('count')}")

        # 9. POST /api/v1/ai/conversations
        r_conv_create = await client.post(
            "/api/v1/ai/conversations",
            json={"title": "Verification Probe Conversation", "model": "llama3.2:latest"},
        )
        assert r_conv_create.status_code == 201
        conv_id = r_conv_create.json().get("id")
        print(f"[OK] POST /api/v1/ai/conversations -> Status 201 | Created Thread: {conv_id}")

        # 10. GET /api/v1/ai/conversations
        r_conv_list = await client.get("/api/v1/ai/conversations")
        assert r_conv_list.status_code == 200
        print(f"[OK] GET /api/v1/ai/conversations -> Status 200 | Total Threads: {len(r_conv_list.json())}")

        # 11. DELETE /api/v1/ai/conversations/{id}
        r_conv_del = await client.delete(f"/api/v1/ai/conversations/{conv_id}")
        assert r_conv_del.status_code == 200
        print(f"[OK] DELETE /api/v1/ai/conversations/{conv_id} -> Status 200 | Success: {r_conv_del.json().get('success')}")

        # === Phase 3: Voice Intelligence Endpoints ===
        # 12. GET /api/v1/voice/status
        r_vstat = await client.get("/api/v1/voice/status")
        assert r_vstat.status_code == 200
        vdata = r_vstat.json()
        print(f"[OK] GET /api/v1/voice/status -> Status 200 | STT: {vdata['stt_status']['engine']} | TTS: {vdata['tts_status']['active_engine']}")

        # 13. GET /api/v1/voice/devices
        r_dev = await client.get("/api/v1/voice/devices")
        assert r_dev.status_code == 200
        print(f"[OK] GET /api/v1/voice/devices -> Status 200 | Audio Devices Detected: {r_dev.json().get('device_count')}")

        # 14. GET /api/v1/voice/stt/status
        r_stt_stat = await client.get("/api/v1/voice/stt/status")
        assert r_stt_stat.status_code == 200
        print(f"[OK] GET /api/v1/voice/stt/status -> Status 200 | Whisper Model: {r_stt_stat.json().get('model_size')}")

        # 15. GET /api/v1/voice/tts/voices
        r_voices = await client.get("/api/v1/voice/tts/voices")
        assert r_voices.status_code == 200
        print(f"[OK] GET /api/v1/voice/tts/voices -> Status 200 | Available Voices: {len(r_voices.json().get('voices'))}")

        # 16. POST /api/v1/voice/tts
        r_tts = await client.post(
            "/api/v1/voice/tts",
            json={"text": "HEVIKA Voice intelligence verification probe.", "rate": 1.0, "volume": 1.0},
        )
        assert r_tts.status_code == 200
        tts_res = r_tts.json()
        print(f"[OK] POST /api/v1/voice/tts -> Status 200 | Duration: {tts_res.get('duration_seconds')}s | Engine: {tts_res.get('engine_used')}")

        # 17. GET /api/v1/voice/wakeword/status
        r_ww = await client.get("/api/v1/voice/wakeword/status")
        assert r_ww.status_code == 200
        print(f"[OK] GET /api/v1/voice/wakeword/status -> Status 200 | Phrase: '{r_ww.json().get('wake_phrase')}'")

        # 18. POST /api/v1/voice/wakeword/control
        r_ww_ctrl = await client.post(
            "/api/v1/voice/wakeword/control",
            json={"enabled": True, "threshold": 0.5},
        )
        assert r_ww_ctrl.status_code == 200
        print(f"[OK] POST /api/v1/voice/wakeword/control -> Status 200 | Listening Active: {r_ww_ctrl.json().get('is_active')}")

        # Turn it back off for privacy
        await client.post("/api/v1/voice/wakeword/control", json={"enabled": False})

        # 19. GET /api/v1/voice/speaker/status
        r_spk = await client.get("/api/v1/voice/speaker/status")
        assert r_spk.status_code == 200
        print(f"[OK] GET /api/v1/voice/speaker/status -> Status 200 | Biometric Tech: {r_spk.json().get('technology')}")

        # 20. POST /api/v1/voice/speaker/enroll
        test_wav = create_test_wav(1.0)
        b64_wav = base64.b64encode(test_wav).decode("ascii")
        r_enroll = await client.post(
            "/api/v1/voice/speaker/enroll",
            json={"speaker_name": "Probe Commander", "audio_base64": b64_wav},
        )
        assert r_enroll.status_code == 200
        print(f"[OK] POST /api/v1/voice/speaker/enroll -> Status 200 | Enrolled ID: {r_enroll.json().get('profile_id')}")

    print("\n>>> ALL 20 API ENDPOINTS (Phases 1 + 2 + 3) VERIFIED AND COMPLIANT! <<<\n")


if __name__ == "__main__":
    asyncio.run(verify())
