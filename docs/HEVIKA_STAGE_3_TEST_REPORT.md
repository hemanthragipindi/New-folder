# HEVIKA AI — Stage 3 Verification & Test Report

**Date:** 2026-12-02  
**Scope:** Stage 3 (`H-023`, `H-024`, `H-025`, and deferred frozen sidecar `H-018` audio verification)  
**Test Isolation:** Backend unit/integration runs use temporary SQLite via [`backend/tests/conftest.py`](file:///A:/New%20folder/backend/tests/conftest.py). Frozen sidecar and desktop runtime checks used isolated temp DB/logs with no changes to GitHub releases, Render, DNS, or Neon PostgreSQL.

---

## 1. Executed Automated & Runtime Verification Matrix

| Check | Target Scope | Execution Type | Command / Script | Observed Result |
| :--- | :--- | :--- | :--- | :--- |
| **Stage 2 + Stage 3 Backend Pytest Suite** | `H-023` `/_internal/shutdown`, `_resolve_whisper_download_root`, `H-018`..`H-021`, Health, V2 cloud contracts | Automated Unit & ASGI Integration (`pytest`) | `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_stage3_lifecycle.py backend\tests\test_voice_stt.py backend\tests\test_voice_pipeline.py backend\tests\test_voice_speaker.py backend\tests\test_ai_chat.py backend\tests\test_ai_status.py backend\tests\test_health.py backend\tests\test_module2_application_intelligence.py backend\tests\test_cloud_ecosystem_v2.py -v` | **49 passed, 0 failed** (42.78s) |
| **Tauri Rust Crate Unit Tests** | `WindowsJob` without `SILENT_BREAKAWAY_OK`, shutdown tokens, PID filter, `H-020`, `updater` | Native MSVC `cargo test --lib` | `cmd /c "\"C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat\" && cargo test --manifest-path frontend\src-tauri\Cargo.toml --lib"` | **8 passed, 0 failed** (14.23s) |
| **Frontend Regression Suite** | `H-018` MIME, `H-019` retries/classification, `H-020` StatusBar, `H-022` labels | Automated `node --test` via `esbuild` | `npm --prefix frontend test` | **5 passed, 0 failed** (560.75ms) |
| **Frontend TypeScript & Vite Production Build** | Strict `tsc -b` + `React.lazy` 16-page bundle split | Production Build | `npm --prefix frontend run build` | **Passed (exit 0, 40.73s)** — 1,623 modules, `index` `305.28 kB` |
| **Desktop Release Binary Compile** | `hevika-desktop.exe` (`--release`) | Native MSVC Tauri/Rust Release Build | `cargo build --manifest-path frontend\src-tauri\Cargo.toml --release` | **Passed (exit 0, 2m 27s)** |
| **Frozen Sidecar Audio & Graceful Shutdown** | Bundled PyInstaller `av` DLLs, 62 Windows audio devices, real WebM/OGG/WAV/Base64/400/415/422, `/_internal/shutdown` `_MEI*` cleanup | Live Windows Binary Verification (`HF_HUB_OFFLINE=1`, loopback) | `scratch\verify_frozen_backend.py` (`BypassSandbox: true`) | **Passed** — `FROZEN_BOOT_SECONDS=16.049`, `ALL_FROZEN_AUDIO_CHECKS_PASSED=True`, `SHUTDOWN_UNAUTH_STATUS=403`, `SHUTDOWN_AUTH_STATUS=200`, `GRACEFUL_EXIT_CODE=0`, **`MEI_DIRS_LEFT_AFTER_GRACEFUL_EXIT=[]`** |
| **Desktop 2-Cycle AFTER Runtime Verification** | Cold startup, `Alt+Space` log, `single_instance` exit, `/system/apps` latency, 60s tray idle CPU/RAM, Job Object kill cleanup, Cycle 2 reopen | Live Windows Binary Runtime (`hevika-desktop.exe`) | `scratch\measure_desktop_after.py` (`BypassSandbox: true`) | **Passed** — `60s idle CPU=0.52%`, `ws_mb=581.54`, `SECOND_INSTANCE_EXITED=True (0)`, zero spurious `runtime-manager.log` errors, **`LEFTOVERS_AFTER_DESKTOP_EXIT=0`** (Cycles 1 & 2) |

---

## 2. Frozen Sidecar `H-018` Details (`hevika-backend.exe`)

Verified against rebuilt `178,527,629`-byte `--onefile` binary under offline cache flag (`HF_HUB_OFFLINE=1`):
- `GET /api/v1/voice/devices` -> `200` (`62` real host audio devices).
- Real WebM/Opus (`audio/webm;codecs=opus`, `1.5s`) -> `200`.
- Mislabeled WebM uploaded as `audio.wav` -> `200`.
- Real OGG/Opus (`1.2s`) -> `200`.
- 12s stereo `44.1 kHz` WAV resampling -> `200` (`duration_seconds: 12.0`).
- WebM base64 data URL (`/api/v1/voice/stt`) -> `200`.
- Corrupt WebM -> `422`, `text/plain` -> `415`, empty JSON -> `400`.
- Note: Under `HF_HUB_OFFLINE=1`, `faster-whisper` fell back cleanly to simulation mode because no offline snapshot existed yet under `%APPDATA%\HEVIKA\models\whisper`; PyAV decoding, duration checks, and container validation executed on the real frozen FFmpeg/PyAV binaries.

---

## 3. Verification Boundaries (Honest Reporting)

- **Automated Runtime Verified:** Frozen sidecar startup & `/_internal/shutdown` `_MEI*` removal, Win32 Job Object child containment (`LEFTOVERS_AFTER_DESKTOP_EXIT=0`), `single_instance` second-launch exit (`CODE=0`), `Alt+Space` registration log, 60s idle CPU/RAM/threads/handles, and clean multi-cycle restart.
- **Pending User Interactive Desktop GUI Sign-Off:** Physical keyboard `Alt+Space` orb toggle feel, clicking the visible Dashboard window close (`X`) button to minimize to tray, clicking tray right-click `Exit HEVIKA` via the Windows shell menu, and multi-minute active microphone hardware recording.
