# HEVIKA AI — Stage 2 Test & Verification Report

**Date:** 2026-12-02  
**Test Isolation:** [`backend/tests/conftest.py`](file:///A:/New%20folder/backend/tests/conftest.py) isolates pytest runs onto a temporary local SQLite database (`HEVIKA_TEST_USE_CLOUD_DB != "1"`) so production Neon PostgreSQL is never accessed or modified.

---

## 1. Executed Test & Build Ledger

| Check | Scope | Execution Type | Command | Observed Result |
| :--- | :--- | :--- | :--- | :--- |
| **Core Stage 2 Backend Pytest** | `H-018`..`H-021`, Health, Root, V2 Cloud contracts, App Intelligence | Automated Unit & ASGI Integration (real PyAV WebM/OGG/WAV decode; mocked Whisper/Groq/GUI popups) | `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_voice_stt.py backend\tests\test_voice_pipeline.py backend\tests\test_voice_speaker.py backend\tests\test_ai_chat.py backend\tests\test_ai_status.py backend\tests\test_health.py backend\tests\test_root.py backend\tests\test_module2_application_intelligence.py backend\tests\test_cloud_ecosystem_v2.py -v` | **48 passed, 0 failed** (44.14s) |
| **Voice Devices, TTS, WakeWord & System Batch 1** | Audio devices, SAPI5 TTS, WakeWord, File sandbox, Intents | Automated Integration | `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_voice_devices.py backend\tests\test_voice_tts.py backend\tests\test_voice_wakeword.py backend\tests\test_batch1_file_and_system.py -v` | **31 passed, 0 failed** (within 45-item combined run) |
| **Frontend Unit Regression Suite** | `H-018` upload MIME, `H-019` classification & retry/backoff, `H-020` reconciliation/StatusBar, `H-022` labels | Automated `node --test` compiled via `esbuild` (mocked `fetch`) | `npm --prefix frontend test` | **5 passed, 0 failed** (895.9ms) |
| **Frontend TypeScript & Production Build** | Strict TS check (`tsc -b`) + Vite static build | Build Verification | `npm --prefix frontend run build` | **Passed (exit 0, 17.70s)** — 1,623 modules bundled |
| **Tauri Rust Crate Unit Tests** | `runtime_manager::tests` (`H-020`) & `updater::tests` | Native MSVC Rust `cargo test --lib` | `cmd /c "\"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat\" && cargo test --manifest-path frontend\src-tauri\Cargo.toml --lib"` | **5 passed, 0 failed** (7.97s) |
| **Windows App Discovery Runtime Probe** | `WindowsAppService.discover_installed_applications` (`H-021`) | Local Windows OS Runtime | `backend\.venv\Scripts\python.exe -c "...discover_installed_applications(force_refresh=True)..."` | **Passed** — `171` apps (`98` Start Menu, `64` Registry, `9` builtin; `164` executable targets) |

---

## 2. Pre-Existing Out-of-Scope Test Failures Observed

1. `backend/tests/test_runtime_manager.py` (**7 failed, 7 passed**): Legacy Phase 2 tests expect a running Ollama daemon on `http://127.0.0.1:11434`.
2. `backend/tests/test_phase10_module3_windows_security.py` (**17 passed, 1 failed**): `test_13_csp_configuration_and_origin_safety` rejects `https://ai.hevikafunds.in` in shared `ALLOWED_ORIGINS` (local vs cloud CORS separation is scheduled for Stage 4).

---

## 3. Deferred Runtime Items

- Live desktop GUI microphone recording/playback and frozen PyInstaller `hevika-backend.exe` `av` bundling verification (Stages 3 & 9).
- Render deployment & live production cold-start soak (Stage 12 upon explicit approval).
