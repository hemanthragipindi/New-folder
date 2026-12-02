# HEVIKA AI — Windows Lifecycle & Process Management Report (Stage 3)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 3 — Windows Lifecycle, Process Management & Performance Optimization (`H-023`, `H-025`, plus deferred frozen `H-018` audio verification)  
**Date:** 2026-12-02  
**Status Summary:** Root causes for `H-023` and `H-025` were isolated against the real `hevika-desktop.exe` and frozen PyInstaller `--onefile` `hevika-backend.exe` binaries on Windows 11, fixed cleanly, and runtime-verified across cold startup, single-instance locking, Job Object termination, and graceful `/_internal/shutdown` cleanup. Interactive GUI mouse/hotkey acceptance (tray right-click `Exit HEVIKA`, visible window `WM_CLOSE`, and physical `Alt+Space` keypress) remains candidly documented for user desktop sign-off.

---

## Issue 1: `H-023` — PyInstaller `--onefile` Backend Lifecycle, Proxy-Hijacked Health Loops, Job Object Breakaway & `_MEI*` Cleanup

### 1. Severity & Component
- **Severity:** High
- **Component:** Tauri 2 Rust process manager (`frontend/src-tauri/src/backend.rs`, `runtime_manager.rs`, `tray.rs`) + PyInstaller `--onefile` FastAPI sidecar (`backend/run_sidecar.py`, `backend/app/main.py`, `backend/hevika-backend.spec`)

### 2. Evidence Observed in Baseline Runtime
- **Expected Two-Process `--onefile` Architecture:** Launching `hevika-backend.exe` created 2 processes with a legitimate parent-child relationship: bootloader parent (`ws_mb=8.35`, `priv_mb=1.45`, 4 threads) and unpacked child worker (`ws_mb=106.09`, `priv_mb=312.07`, 16 threads).
- **Root Cause 1 — Proxy-Hijacked Loopback Health Checks:** `backend.rs` (`is_backend_alive`) and `tray.rs` built `reqwest::Client` instances without `.no_proxy()`. On Windows environments with a host proxy configured, requests to `http://127.0.0.1:8000/health` routed through the proxy and failed continuously every `15s`, flooding `runtime-manager.log` with false `Local Windows Agent health failed during monitoring. Attempting recovery...` errors and repeatedly re-entering `start_or_verify_backend`.
- **Root Cause 2 — Cold `--onefile` Unpack Timeout (`15s` < `15.9s`–`20.2s`):** Baseline frozen startup measured `15.892s` standalone and `20.232s` via desktop launch, causing `backend.rs`'s `15s` (`30 * 500ms`) poll loop to time out cleanly into spurious retries even while PyInstaller was finishing extraction.
- **Root Cause 3 — `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK` Child Escape:** `WindowsJob::new()` in `backend.rs` combined `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK` (`0x3000`). Direct Win32 verification showed that `0x3000` causes child processes created inside the job (specifically the PyInstaller worker child) to silently break out (`child_in_job = 0`), leaving the Python worker (`ws_mb=107.44`, 16 threads) alive as an orphan when `hevika-desktop.exe` terminated alone without `/T` (`CYCLE_1_LEFTOVERS_AFTER_DESKTOP_EXIT=1`). Removing `SILENT_BREAKAWAY_OK` (`0x2000` only) kept `child_in_job = 1` and produced `LEFTOVERS_AFTER_DESKTOP_EXIT=0` across both cycles.
- **Root Cause 4 — Hard `taskkill /F /T` Preventing `_MEI*` Cleanup:** Killing the PyInstaller bootloader forcefully on normal exit bypassed bootloader temp cleanup, leaving `_MEI*` folders behind in `%TEMP%`.

### 3. Exact Fixes Implemented
1. **[`frontend/src-tauri/src/backend.rs`](file:///A:/New%20folder/frontend/src-tauri/src/backend.rs):**
   - Added shared `.no_proxy()` loopback HTTP client `loopback_client()` (`OnceLock<reqwest::Client>`, `1200ms` timeout).
   - Removed `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`; kept `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (`0x2000`) so both bootloader parent and Python worker child stay inside `WindowsJob`.
   - Generated a per-launch 32-char hex token (`generate_shutdown_token`) injected via `HEVIKA_SIDECAR_SHUTDOWN_TOKEN`.
   - Extended cold-boot polling to `35s` (`70 * 500ms`) while preserving `IS_STARTING`, `MANAGED_BACKEND_PID` (`get_managed_backend_pid()`), and premature-exit checks.
   - Updated `stop_backend()` to attempt `POST /_internal/shutdown` (with `X-Hevika-Shutdown-Token`) over `127.0.0.1:8000` and wait up to `2.5s` for clean `_MEI*` removal before falling back to `kill_process_tree` + `WindowsJob` drop.
2. **[`backend/app/main.py`](file:///A:/New%20folder/backend/app/main.py) & [`backend/run_sidecar.py`](file:///A:/New%20folder/backend/run_sidecar.py):**
   - Stored Uvicorn `Server` reference on `app.state.sidecar_server`.
   - Added loopback-only (`LANSecurityManager.is_loopback`) token-gated (`hmac.compare_digest`) `POST /_internal/shutdown` setting `server.should_exit = True`, triggering clean FastAPI `lifespan` teardown (`WakeWordService.stop_listening()` and `SpeechToTextService.release_model()`).
3. **Architecture Decision (`--onefile` vs `--onedir`):** Preserved PyInstaller `--onefile` because fixing `loopback_client()`, cold-boot timeout (`35s`), `WindowsJob`, and `/_internal/shutdown` eliminated false restarts, child orphans, and `_MEI*` accumulation without breaking NSIS sidecar packaging assumptions.

### 4. Verification & Results
- **Standalone frozen sidecar graceful shutdown (`verify_frozen_backend.py`):** Unauthorized `/_internal/shutdown` returned `403`; matching token returned `200`, `GRACEFUL_EXIT_CODE=0`, **`MEI_DIRS_LEFT_AFTER_GRACEFUL_EXIT=[]`**.
- **Desktop runtime 2-cycle AFTER measurement (`measure_desktop_after.py`):** Both Cycle 1 and Cycle 2 recorded `CYCLE_1_LEFTOVERS_AFTER_DESKTOP_EXIT=0` and `CYCLE_2_LEFTOVERS_AFTER_DESKTOP_EXIT=0` after single-process desktop kill (`taskkill /F /PID`), with zero spurious health failures in `runtime-manager.log` and `Backend successfully initialized and verified on port 8000` in `backend-startup.log`.

---

## Issue 2: `H-025` — Floating Assistant, System Tray, `Alt+Space` Hotkey & Single-Instance Guard

### 1. Severity & Component
- **Severity:** Medium
- **Component:** [`frontend/src-tauri/src/lib.rs`](file:///A:/New%20folder/frontend/src-tauri/src/lib.rs), [`frontend/src-tauri/src/tray.rs`](file:///A:/New%20folder/frontend/src-tauri/src/tray.rs), [`frontend/src-tauri/src/runtime_manager.rs`](file:///A:/New%20folder/frontend/src-tauri/src/runtime_manager.rs)

### 2. Root Causes Found
- **`Alt+Space` Double-Toggle Bug:** `lib.rs` global shortcut handler called `toggle_assistant_window_internal` on both key press (`ShortcutState::Pressed`) and key release (`ShortcutState::Released`), causing a rapid toggle flicker on keypress.
- **Tray Double-Click Missing:** `tray.rs` handled `TrayIconEvent::Click` (`MouseButton::Left`) to summon the Dashboard, omitting `TrayIconEvent::DoubleClick`.
- **Tray Loopback Control Client Proxy Issue:** `pause_voice` and `resume_voice` in `tray.rs` built `reqwest::Client` without `.no_proxy()`.

### 3. Exact Fixes Implemented
1. **[`frontend/src-tauri/src/lib.rs`](file:///A:/New%20folder/frontend/src-tauri/src/lib.rs):** Filtered `on_shortcut("Alt+Space", ...)` strictly to `event.state() == ShortcutState::Pressed` and logged `Global shortcut 'Alt+Space' registered successfully.` to `runtime-manager.log`.
2. **[`frontend/src-tauri/src/tray.rs`](file:///A:/New%20folder/frontend/src-tauri/src/tray.rs):** Added `TrayIconEvent::DoubleClick` (`MouseButton::Left`) handling to show/focus Dashboard and switched voice pause/resume calls to `crate::backend::loopback_client()`.
3. **Preserved Existing Controls:** `CloseRequested` minimize-to-tray behavior (`!IS_EXITING` hides window), `IS_EXITING` atomic gate, `tauri_plugin_single_instance` orb summoning + focus handoff, and `quit_application` -> `crate::backend::stop_backend()`.

### 4. Verification & Remaining Interactive Checks
- **Runtime Log Verified:** Both Cycle 1 and Cycle 2 confirmed `Global shortcut 'Alt+Space' registered successfully.` and `Second instance detected by single_instance plugin. Summoning floating orb.` (`SECOND_INSTANCE_EXITED=True`, `CODE=0`).
- **Pending Interactive GUI Acceptance:** Physical user keypress (`Alt+Space`), clicking the visible Dashboard window close button (`CloseRequested`), and selecting `Exit HEVIKA` from the tray context menu remain awaiting interactive desktop UI sign-off.
