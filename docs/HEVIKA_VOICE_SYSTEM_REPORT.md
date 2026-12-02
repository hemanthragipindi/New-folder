# HEVIKA AI — Stage 5 Workstream C: Voice System Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 5 of 12`)  
**Scope:** Microphone Capture (`useVoiceRecorder`), PyAV Decoding & STT (`SpeechToTextService`), Wake-Word Persistence (`WakeWordService`), Text-to-Speech (`TextToSpeechService`), Voice Pipeline (`VoicePipelineService`), Desktop UI & Tray Sync, and Honest Asset Inventory.

---

## 1. Root Causes Identified & Fixed

1. **STT Mock Transcription Fallback & Container Duration Limits ([`stt_service.py`](file:///A:/New%20folder/backend/app/services/stt_service.py)):**
   - When `_model is None` (e.g., incomplete/missing local Whisper model weights), `SpeechToTextService.transcribe` previously returned fake `"Simulated speech transcription"` text instead of a structured unavailability error.
   - During container fallback inside `decode_audio_bytes`, catching `Exception` masked `AudioValidationError(status_code=413)` raised by `_decode_with_soundfile`, allowing >300s WAV audio to fall through to `_decode_with_pyav` unrejected; raw PCM also omitted the 300s duration limit.
   - Engine reporting returned a misleading Whisper engine name even when `faster-whisper` was absent.
   - **Fixes:** Raised HTTP `503` `AudioValidationError("Local speech-to-text Whisper model is unavailable or incomplete (missing model weights).")`, enforced uniform `300.0s` (`413`) duration guards across PyAV, `soundfile`, and raw PCM paths, re-raised `413` immediately, and reported `"unavailable"` when `faster-whisper` is not usable.

2. **Wake-Word Persistence & Locking ([`wakeword_service.py`](file:///A:/New%20folder/backend/app/services/wakeword_service.py), [`main.py`](file:///A:/New%20folder/backend/app/main.py)):**
   - `start_listening` enabled `_is_listening = True` without checking `load_model()` return success; `apply_configuration()` lacked `cls._lock`; enabled state was not restored on desktop boot (`_persisted_enabled`).
   - **Fixes:** Added `_persisted_enabled` + `restore_persisted_state()` invoked on startup in [`main.py`](file:///A:/New%20folder/backend/app/main.py) (outside Cloud/pytest), checked `load_model()` return status, and guarded `apply_configuration()` under `cls._lock`.

3. **Honest TTS Engine Advertising, COM Initialization & WAV Metadata ([`tts_service.py`](file:///A:/New%20folder/backend/app/services/tts_service.py)):**
   - Previously advertised nonexistent Piper TTS voices and returned synthetic rate numbers rather than actual synthesized WAV sample rates.
   - SAPI5 COM initialization in worker threads lacked explicit `CoInitialize` / `CoUninitialize` pairing.
   - **Fixes:** `is_piper_available()` now returns `False` and rejects `piper:*` voice requests; added explicit `_co_init()` / `CoUninitialize()` handling under `_pyttsx3_lock`; returned real WAV `framerate` in `TTSResponse.sample_rate`.

4. **Non-Blocking Voice Pipeline & Permissions Policy ([`voice_pipeline_service.py`](file:///A:/New%20folder/backend/app/services/voice_pipeline_service.py), [`main.py`](file:///A:/New%20folder/backend/app/main.py)):**
   - Blocking STT, intent classification, and TTS operations ran inline on FastAPI's event loop, and `Permissions-Policy` header locked down microphone permissions strictly.
   - **Fixes:** Offloaded blocking STT/Intent/TTS calls via `anyio.to_thread.run_sync`, added owner-scoped memory/profile XML boundary escaping, sanitized replies, fixed Ollama vs Cloud error phrasing, and updated `Permissions-Policy` to `camera=(), microphone=(self), geolocation=()`.

5. **Desktop Audio Recorder, Voice Settings, Overlay & Tray Sync:**
   - [`useVoiceRecorder.ts`](file:///A:/New%20folder/frontend/src/hooks/useVoiceRecorder.ts): added `cancelRecording` + unmount `audioContext` cleanup to stop track/heap leaks.
   - [`VoicePage.tsx`](file:///A:/New%20folder/frontend/src/pages/VoicePage.tsx): separated `enrollRecorder` from test recording, surfaced real `active_model` and microphone permission/device errors.
   - [`FloatingAssistantOverlay.tsx`](file:///A:/New%20folder/frontend/src/components/FloatingAssistantOverlay.tsx): added `isProcessingRef` re-entrancy guard, backend `'speaking'`/`'idle'` state sync, suppressed redundant browser `Alt+Space` listener when running inside Tauri, and fixed `hevika-auth-changed` listener cleanup.
   - [`tray.rs`](file:///A:/New%20folder/frontend/src-tauri/src/tray.rs): emitted `wakeword://updated` events after tray toggle so UI stays synchronized.

---

## 2. Honest Voice Asset & Hardware Capability Inventory

| Capability / Asset | Measured Host / Repo State | Runtime Behavior |
| :--- | :--- | :--- |
| **PyAV (`av 19.0.2`) & `soundfile 0.14.0`** | Installed & verified (`WebM/Opus`, `OGG`, `WAV`, `MP3`, `FLAC`, `M4A`, PCM) | Real 16 kHz mono float32 decoding works cleanly (`390.61 ms` total upload+decode on 1.5s WebM). |
| **Whisper Model (`backend/data/models/whisper/...`)** | Contains `config.json`, `tokenizer.json`, `vocabulary.txt`, and **0-byte `.incomplete` blob (`model.bin` missing)** | **Honest HTTP `503`** returned cleanly instead of simulated transcripts. Downloading complete `Systran/faster-whisper-base` weights restores live local STT. |
| **Wake-Word (`openwakeword` + `onnxruntime`)** | Built-in pre-trained models present (`hey_jarvis_v0.1.onnx`, `alexa_v0.1.onnx`, etc.); **no custom `hey_hevika` ONNX weight** | Functional with built-in wake models; custom `"hey_hevika"` wake model not present. |
| **Windows TTS (`pyttsx3` SAPI5)** | Host Windows probe (`BypassSandbox: true`) confirmed **`voices: 2`**; AppContainer sandbox blocked HKLM SAPI registry tokens (`COMError 0x80045039`) causing safe fallback | Desktop app outside AppContainer uses Windows SAPI5 voices natively; degraded environments safely synthesize virtual WAV chimes (`16000 Hz`, `755.49 ms`). |
| **Piper Neural TTS** | Not installed (`piper_available: false`) | Honestly reported unavailable; no fake voices advertised. |
| **Android Companion Voice (`mobile/src/services/voice.ts`)** | Fixed `cancel()` timer leak (`test_stage5_integration.test.ts` passes); **microphone capture (`expo-av`) & native TTS not implemented** | Voice Orb displays UI simulation timers on mobile until native audio capture is implemented. |
