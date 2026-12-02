# HEVIKA AI — Stage 5 Workstream F: Runtime Performance & Reliability Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 5 of 12`)  
**Benchmark Script:** `scratch/measure_stage5_runtime.py` (`task-15437` + unsandboxed SAPI5 verification)  
**Isolation Guarantee:** Ran an isolated Uvicorn FastAPI backend on `127.0.0.1` against temporary SQLite (`hevika_s5_bench_*`), exercising real HTTP persistence, process restart recovery, PyAV WebM decoding, TTS synthesis, pairing + sync deltas, Windows app discovery, and 40-request sustained API load.

---

## 1. Stage 5 Measured Runtime Telemetry vs Stage 3 Baselines

### 1.1 Stage 3 Desktop Release Baseline Reference ([`HEVIKA_PERFORMANCE_INVESTIGATION.md`](file:///A:/New%20folder/docs/HEVIKA_PERFORMANCE_INVESTIGATION.md))
- Compiled `hevika-desktop.exe` + frozen `hevika-backend.exe` + WebView2 (`10`-process tree) measured **BEFORE** optimization vs **AFTER** optimization:
  - 60s Tray Idle CPU (1-core equiv): `3.64%` -> **`0.52%`** (`-85.7%`).
  - 60s Tray Idle Working Set RAM: `596.13 MB` -> **`581.54 MB`**.
  - `/api/v1/system/apps` Latency: `3.777s` -> **`2.683s`** (`384` apps outside sandbox).
  - Frontend Initial `index*.js` Bundle: `587.02 kB` -> **`305.28 kB`**.

### 1.2 Stage 5 Live Backend Process Runtime Measurements (`task-15437`)

| Metric | Measured Value (Stage 5) | Scope / Notes |
| :--- | ---: | :--- |
| **Cold Boot Latency (`/health == 200`)** | `3,583.60 ms` (`3.58s`) | Fresh isolated SQLite schema creation + full FastAPI app lifespan init |
| **Warm Reboot Latency (`/health == 200`)** | `3,501.69 ms` (`3.50s`) | Re-attaching Uvicorn to existing persisted SQLite DB after process kill |
| **Boot Working Set RAM (Process Tree)** | `103.77 MB` | Summed across `.venv` Python launcher + Uvicorn worker process |
| **Steady Working Set RAM (Post-Audio/Apps/Soak)** | `139.87 MB` | Measured after PyAV WebM decode, TTS synthesis, 170-app Registry scan, and 40 HTTP requests |
| **5s Idle CPU Utilization (1-core equiv)** | **`0.62%`** | Measured over quiet 5s window via Win32 `GetProcessTimes` |
| **Host Machine Telemetry During Benchmark** | CPU `5.0%`, RAM `79.0%` | Reported `"moderate"` system pressure via `/api/v1/performance/telemetry` |
| **40-Request Mixed API Soak (`p50`)** | **`15.36 ms`** | Mixed `/personal/overview`, `/sync/pull`, `/system/telemetry`, `/performance/mode` |
| **40-Request Mixed API Soak (`p95`)** | **`56.79 ms`** | |
| **40-Request Mixed API Soak (`max`)** | **`58.13 ms`** | Zero failed requests (`0` errors across 40 calls) |
| **Authenticated Paired Sync Pull (`/api/v1/sync/pull`)** | `20.56 ms` | Returned `3` initial owner-scoped deltas using live paired Bearer token |
| **PyAV Real 1.5s WebM Upload + Decode (Missing Whisper Weights)** | `390.61 ms` -> `HTTP 503` | Decoded real Opus/WebM bytes, rejected fake simulation (`HTTP 503`) cleanly |
| **TTS Synthesis Latency (`/api/v1/voice/tts`)** | `755.49 ms` (`HTTP 200`) | Sandboxed AppContainer degraded cleanly to `virtual-synth` (`16000 Hz`, `1.5s`); unsandboxed host verification confirmed `voices: 2` Windows SAPI5 voices present |
| **Windows Installed App Discovery (`/api/v1/system/apps`)** | `4,101.21 ms` (`170` apps) | Sandboxed Registry/Start Menu scan |
| **Full Process Kill & Restart Data Recovery** | **`true` / `true` / `true`** | `persisted_conversation_after_restart`, `persisted_memory_after_restart`, and `persisted_task_after_restart` all verified intact across Uvicorn termination |

---

## 2. Resource-Pressure Protection Note Observed During Testing

- During an earlier concurrent run (`task-15341`) where Rust `cargo test` compilation and `pytest` saturated host CPU/memory simultaneously, `PerformanceModeService` automatically overrode manual `PERFORMANCE` mode to `EFFICIENCY` under `SystemPressureLevelEnum.CRITICAL`, causing `test_performance_mode_crud` and `test_runtime_throttle_parameters` to assert `efficiency != performance`.
- When executed cleanly without parallel compilation saturation (`task-15394`, host RAM `79.0%`, pressure `"moderate"`), all **11/11** `test_phase8_performance_and_hardware.py` tests and **237/237** total backend tests passed without issue.

---

## 3. Honest Testing Boundaries

- This Stage 5 benchmark measured a live loopback Uvicorn backend process across a bounded 40-request HTTP soak, 5-second idle window, process restart recovery, and unsandboxed SAPI5 voice enumeration (`voices: 2`).
- It did **not** run a continuous 5–10 minute interactive desktop WebView2 + live microphone voice-turn + Groq cloud SSE network-drop soak test, nor did it run against production Neon PostgreSQL or physical Android ADB hardware.
