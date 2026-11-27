# HEVIKA AI — Product & Architectural Roadmap

> **Target**: Comprehensive Windows 10/11 Personal AI Desktop Assistant  
> **Guiding Principle**: Step-by-step modular progression with explicit user authorization at each phase.

---

## Phase Overview

```mermaid
flowchart TD
    P1["Phase 1: Project Foundation (COMPLETED)"] --> P2["Phase 2: Local AI Intelligence - Ollama (COMPLETED)"]
    P2 --> P3["Phase 3: Hardware Voice Engine & Speaker Verification (COMPLETED)"]
    P3 --> P4["Phase 4: Native Windows Desktop Integration - Tauri 2 (COMPLETED)"]
    P4 --> P5["Phase 5: Windows Telemetry & Workflow Automation"]
    P5 --> P6["Phase 6: Desktop App & Semantic File Intelligence"]
    P6 --> P7["Phase 7: Email, Calendar & Browser Integration"]
    P7 --> P8["Phase 8: Long-Term Memory & Knowledge Graphs"]
    P8 --> P9["Phase 9: Mobile Companion & Cloud Synchronization"]
```

---

## Phase 1: Project Foundation & Siri Interface
**Status: COMPLETED**
- [x] High-performance modular FastAPI backend architecture.
- [x] Siri-first floating voice assistant interface with Sphere design.
- [x] 4 lifecycle states: `idle`, `listening`, `thinking`, `speaking`.
- [x] Dynamic audio wave frequency visualizer.
- [x] Secondary 13-section management dashboard.
- [x] Windows system tray simulation with quick context controls.
- [x] Global summoning keyboard shortcut (`Alt + Space`).
- [x] Zero-administrator security baseline.

---

## Phase 2: Local AI Intelligence (Ollama)
**Status: COMPLETED**
- [x] Modular Ollama service with connection diagnostics (`/api/v1/ai/status`).
- [x] Local model auto-discovery (`/api/v1/ai/models`).
- [x] Real-time token streaming via Server-Sent Events (`/api/v1/ai/chat/stream`).
- [x] Synchronous chat fallback (`/api/v1/ai/chat`).
- [x] Persistent conversation threads stored locally in SQLite (`data/hevika.db`).
- [x] Chronological context preservation with configurable message limits.
- [x] Multi-conversation thread isolation.
- [x] Floating assistant integrated with live streaming & response generation.
- [x] Complete AI Chat dashboard with model selector, conversation history, and stop-generation control.
- [x] Friendly diagnostic guidance when Ollama or models are not yet downloaded.
- [x] Automated test suite (15 unit tests covering all AI & conversation scenarios).

---

## Phase 3: Real Voice Intelligence & Speaker Verification
**Status: COMPLETED**
- [x] Speech-to-Text (STT) powered by faster-whisper (local CPU int8 quantization).
- [x] Web Audio microphone recording with live amplitude visualization.
- [x] Modular Text-to-Speech (TTS) architecture supporting Piper evaluation and native Windows SAPI5 (`pyttsx3`) fallback.
- [x] Audio playback synchronized with assistant `speaking` state and instant interruption controls.
- [x] Wake-word detection engine evaluating openWakeWord ("Hey HEVIKA") with strict user opt-in controls.
- [x] Biometric speaker verification console with opt-in enrollment, local profile storage, and documented FAR/FRR security limitations.
- [x] Full voice interaction turn pipeline (`POST /api/v1/voice/interact`): Audio $\to$ STT $\to$ Ollama $\to$ TTS $\to$ Audio Out.
- [x] Privacy safeguards: visible `[● MIC LIVE]` HUD badge, no secret audio recording, zero cloud audio transmission.
- [x] Automated test suite expanded to 33 passing unit tests and 20 verified API endpoints.

---

## Phase 4: Native Windows Desktop Integration (Tauri 2)
**Status: COMPLETED**
- [x] Tauri 2 native Windows shell integration (`hevika-desktop` v0.4.0).
- [x] Frameless, transparent, always-on-top floating voice assistant window (`assistant`).
- [x] Separate on-demand management dashboard window (`dashboard`).
- [x] Window close prevention: closing the dashboard hides it instead of quitting HEVIKA.
- [x] Native Windows system tray with HP monogram icon and contextual controls.
- [x] Global Windows shortcut (`Alt + Space`) to summon/focus the floating assistant.
- [x] Backend lifecycle manager: monitors health, spawns PyInstaller sidecar (`hevika-backend.exe`), prevents orphaned processes.
- [x] Windows user AppData persistence path resolution (`%APPDATA%/HEVIKA/hevika.db`).
- [x] Single-instance enforcement preventing duplicate background instances.
- [x] PyInstaller standalone sidecar specification and automated PowerShell build scripts.
- [x] 35 unit tests passing across all core, AI, voice, and desktop configurations.

---

## Phase 5: Windows Telemetry & Workflow Automation
**Status: Planned**
- [ ] Windows Management Instrumentation (WMI) performance monitor.
- [ ] Declarative multi-step task execution engine.
- [ ] Scheduled automation triggers (cron, window focus, battery state).
- [ ] Human-in-the-loop authorization dialogs for sensitive actions.

---

## Phase 5: Desktop App & Semantic File Intelligence
**Status: Planned**
- [ ] Windows UI Automation tree traversal and application control.
- [ ] Semantic file and folder indexing using local vector embeddings.
- [ ] Fast content-addressed search across documents and source code.
- [ ] Non-destructive file operations with safety quarantine.

---

## Phase 6: Email, Calendar & Browser Integration
**Status: Planned**
- [ ] Isolated Chromium browser automation (Playwright).
- [ ] Local email client integration (Outlook / IMAP).
- [ ] Calendar schedule clash detection and daily briefing generation.

---

## Phase 7: Long-Term Memory & Knowledge Graph
**Status: Planned**
- [ ] On-device SQLite vector database (`sqlite-vss`).
- [ ] Episodic and semantic user memory graphs.
- [ ] User memory inspection, modification, and wipe controls.

---

## Phase 8: Desktop Packaging & Mobile Companion
**Status: Planned**
- [ ] Tauri desktop wrapper integration for native Windows executable (.exe / .msi).
- [ ] Windows System Tray background operation and automatic startup.
- [ ] Android companion app with secure local Wi-Fi pairing.
