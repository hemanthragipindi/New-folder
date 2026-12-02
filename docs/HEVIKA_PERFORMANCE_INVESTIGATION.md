# HEVIKA AI — Stage 3 Performance Investigation & Optimization Report (`H-024`)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 3 — Windows Lifecycle, Process Management & Performance Optimization (`H-024`)  
**Date:** 2026-12-02  
**Status Summary:** Profiled real Windows release binaries (`hevika-desktop.exe` + WebView2 + frozen `hevika-backend.exe`) BEFORE and AFTER optimization without removing any features, cutting 60s tray idle CPU by **85.7%** (`3.64%` -> `0.52%`), reducing initial Vite JS entry chunk size by **48.0%** (`587.02 kB` -> `305.28 kB`), eliminating continuous background polling loops across hidden WebView2 windows, and fixing frozen Whisper cache resolution.

---

## 1. Root Causes Identified

1. **Both Hidden WebView2 Windows Polled Independently Forever:** `tauri.conf.json` boots both `"assistant"` and `"dashboard"` with `visible: false`. Despite being invisible, both mounted polling hooks (`useBackendStatus` every `8s`, `useRuntimeStatus` every `10s`) plus Dashboard page pollers (`DevicesPage` `4s`, `SystemPage` `2s`, `PerformancePage` `3s`, `ApplicationsPage` `12s`), continuously waking Chromium renderer threads and Python handlers.
2. **Double Tauri + Frontend Cloud TLS Polling:** Both `runtime_manager.rs` (every `15s` + loopback proxy failures causing recovery spawns) and `useRuntimeStatus.ts` (every `10s`) polled Cloud `/health` and `/ai/status` independently inside Tauri mode.
3. **High-Frequency Idle Wakeword IPC:** `runtime_manager.rs` polled `/api/v1/assistant/state` every `750ms` unconditionally, even when wake-word listening and overlay activation were idle.
4. **Synchronous 16-Page Main JS Bundle:** `frontend/src/App.tsx` statically imported all 16 Dashboard pages into one `587.02 kB` bundle evaluated at startup by hidden WebView2 renderers.
5. **Read-Only Relative Whisper Cache Path + Extra Dev Excludes:** `SpeechToTextService` resolved `"data/models/whisper"` relative to `cwd` (not writable inside installed Windows directories), and `hevika-backend.spec` bundled test/notebook packages (`pytest`, `_pytest`, `pluggy`, `IPython`, `jupyter`, `notebook`).

---

## 2. Optimizations Implemented (Zero Features Removed)

- **Visibility-Aware & De-Duplicated Frontend Polling:**
  - [`frontend/src/hooks/useBackendStatus.ts`](file:///A:/New%20folder/frontend/src/hooks/useBackendStatus.ts): pauses interval when `document.hidden` (`20s` steady poll vs `8s`), refreshes immediately on `visibilitychange`.
  - [`frontend/src/hooks/useRuntimeStatus.ts`](file:///A:/New%20folder/frontend/src/hooks/useRuntimeStatus.ts): skips redundant browser-side Cloud HTTPS polling in Tauri mode (uses Rust `get_runtime_status` event/poll), slows hidden polling (`60s` when hidden vs `30s` active).
  - [`SystemPage.tsx`](file:///A:/New%20folder/frontend/src/pages/SystemPage.tsx) (`5s`), [`PerformancePage.tsx`](file:///A:/New%20folder/frontend/src/pages/PerformancePage.tsx) (`6s`), [`DevicesPage.tsx`](file:///A:/New%20folder/frontend/src/pages/DevicesPage.tsx) (`10s`), [`ApplicationsPage.tsx`](file:///A:/New%20folder/frontend/src/pages/ApplicationsPage.tsx) (`20s`): gated polling timers cleanly behind `!document.hidden` + `visibilitychange` refresh.
- **Route Code-Splitting ([`frontend/src/App.tsx`](file:///A:/New%20folder/frontend/src/App.tsx)):** Converted all 16 Dashboard page imports to `React.lazy(...)` + `<Suspense>`.
- **Adaptive Native Rust Loops ([`frontend/src-tauri/src/runtime_manager.rs`](file:///A:/New%20folder/frontend/src-tauri/src/runtime_manager.rs)):** Added shared `cloud_client()`, adaptive `/assistant/state` cadence (`4000ms` when wake-word and overlay are inactive, `750ms` when active), and `20s` monitor interval requiring 2 consecutive health misses before triggering backend recovery.
- **Frozen Model Path & Binary Trim:** Added `_resolve_whisper_download_root()` in [`stt_service.py`](file:///A:/New%20folder/backend/app/services/stt_service.py) (`%APPDATA%\HEVIKA\models\whisper` when frozen) and trimmed test packages in [`hevika-backend.spec`](file:///A:/New%20folder/backend/hevika-backend.spec).

---

## 3. Measured BEFORE vs AFTER Results (Release Binaries on Windows 11)

Measured via `measure_desktop_baseline.py` (BEFORE) and `measure_desktop_after.py` (AFTER) on the real compiled `hevika-desktop.exe` + frozen `hevika-backend.exe` + WebView2 process tree (`desktop_count=1`, `backend_count=2`, `webview2_count=6`, `total_procs=10`):

| Metric | BEFORE Optimization (`task-14309`) | AFTER Optimization (`task-14502`) | Measured Change |
| :--- | ---: | ---: | :--- |
| **Fresh Startup CPU (1-core equiv)** | `6.24%` | `5.21%` (Cycle 1) / `3.64%` (Cycle 2) | `-16.5%` (Cycle 1) |
| **Fresh Startup Working Set RAM** | `601.46 MB` | `577.94 MB` | `-23.52 MB` (`-3.9%`) |
| **Fresh Startup Private Bytes** | `537.97 MB` | `528.17 MB` | `-9.80 MB` |
| **60s Tray Idle CPU (1-core equiv)** | `3.64%` | `0.52%` | **`-85.7%`** |
| **60s Tray Idle Working Set RAM** | `596.13 MB` | `581.54 MB` | `-14.59 MB` (`-2.4%`) |
| **60s Tray Idle Private Bytes** | `529.58 MB` | `525.32 MB` | `-4.26 MB` |
| **60s Tray Idle OS Handles** | `4,221` | `4,198` | `-23` handles |
| **`/api/v1/system/apps` Response Time** | `3.777s` (`384` apps) | `2.683s` (`384` apps) | **`-29.0%`** |
| **Spurious `runtime-manager.log` Health Errors** | Continuous every `15s` | **`0`** | **Eliminated** |
| **Frontend Initial `index*.js` Chunk** | `587.02 kB` | `305.28 kB` (`82.09 kB` gzip) | **`-48.0%`** |
| **PyInstaller `hevika-backend.exe` Size** | `179,350,985` bytes | `178,527,629` bytes | `-823,356` bytes |

---

## 4. Remaining Honest Constraints
- Multi-minute (`5–10 min`) active chat + voice overlay soak benchmarking was not run automatically in headless CI; numbers above reflect controlled `60s` tray idle, single-instance guard, and API latency runs on this host.
- Baseline 10-process tree (`1` desktop + `2` PyInstaller + `6` WebView2) remains structural because `tauri.conf.json` keeps both `"assistant"` and `"dashboard"` windows pre-created for instant `Alt+Space` and tray summoning.
