# HEVIKA AI — Product & Architectural Roadmap (Updated)

> **Core Paradigm**: Siri-first floating voice assistant for everyday interaction; on-demand dashboard for analytics, management, and deep configuration.

---

## Updated Product Structure

1. **Floating Assistant**: Primary everyday interaction (Siri-style floating Sphere voice orb).
2. **Background Engine**: FastAPI service powering state transitions, AI inference, and system integrations.
3. **Dashboard**: Secondary interface for analytics, process watchdog, workflows, and permissions.
4. **System Tray**: Windows taskbar daemon controls for pause/resume, summon, and settings.

---

## Phase Overview

```mermaid
flowchart TD
    P1["Phase 1: Foundation & Floating Assistant (COMPLETED)"] --> P2["Phase 2: Local AI Intelligence (Ollama)"]
    P2 --> P3["Phase 3: Hardware Voice Engine & Speaker Verification"]
    P3 --> P4["Phase 4: Windows Telemetry & Workflow Automation"]
    P4 --> P5["Phase 5: Desktop App & Semantic File Intelligence"]
    P5 --> P6["Phase 6: Email, Calendar & Browser Integration"]
    P6 --> P7["Phase 7: Long-Term Memory & Knowledge Graphs"]
    P7 --> P8["Phase 8: Desktop Packaging (Tauri) & Mobile Companion"]
```

---

## Phase 1: Foundation & Floating Assistant (Current Milestone)
**Status: COMPLETED**
- [x] Background FastAPI engine with Assistant State Machine (`/api/v1/assistant/state`, `/wake`, `/dismiss`).
- [x] Primary Floating Voice Assistant (Sphere-inspired glowing voice orb with 4 states: `idle`, `listening`, `thinking`, `speaking`).
- [x] Dynamic audio wave visualizer with real-time frequency oscillations.
- [x] Dual-mode UI architecture: Instant switch between Floating Assistant and Management Dashboard.
- [x] Simulated Windows System Tray widget with quick summon and pause context menu.
- [x] 13 modular management sections in the secondary dashboard.
- [x] Keyboard shortcuts (`Alt + Space` to summon voice assistant).
- [x] Pytest suite (6 tests covering all endpoints) and clean TypeScript build.
- [x] Zero-admin, localhost-only, least-privilege security foundation.

---

## Phase 2: Local AI Intelligence (Ollama)
**Status: Planned (Next Step upon User Approval)**
- [ ] Connect background engine to local Ollama daemon (`http://127.0.0.1:11434`).
- [ ] Stream model tokens directly to floating assistant voice bubble and TTS queue.
- [ ] Support models: Llama 3.2, Mistral, Qwen, DeepSeek.
- [ ] Local conversation history in SQLite.

---

## Phase 3: Hardware Voice & Speaker Verification
**Status: Planned**
- [ ] Hardware microphone audio capture with explicit user authorization toggle.
- [ ] Offline Whisper speech-to-text (STT).
- [ ] Offline neural text-to-speech (TTS) engine (Piper / OpenVoice).
- [ ] Acoustic speaker biometric verification to prevent unauthorized wake activation.
