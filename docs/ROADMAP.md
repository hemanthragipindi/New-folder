# HEVIKA AI — Product & Architectural Roadmap

> **Target**: Comprehensive Windows 10/11 Personal AI Desktop Assistant  
> **Guiding Principle**: Step-by-step modular progression with explicit user authorization at each phase.

---

## Phase Overview

```mermaid
flowchart TD
    P1["Phase 1: Project Foundation (COMPLETED)"] --> P2["Phase 2: Local AI Intelligence (Ollama)"]
    P2 --> P3["Phase 3: Floating Voice Interface & Verification"]
    P3 --> P4["Phase 4: Windows Telemetry & Workflow Automation"]
    P4 --> P5["Phase 5: Desktop App & Semantic File Intelligence"]
    P5 --> P6["Phase 6: Email, Calendar & Browser Integration"]
    P6 --> P7["Phase 7: Long-Term Memory & Knowledge Graphs"]
    P7 --> P8["Phase 8: Desktop Packaging & Mobile Companion"]
```

---

## Phase 1: Project Foundation (Current Milestone)
**Status: COMPLETED**
- [x] High-performance modular FastAPI backend architecture.
- [x] Environment configuration via Pydantic Settings.
- [x] Strict CORS security policy restricted to local development origins.
- [x] Endpoints: `GET /`, `GET /health`, `GET /api/v1/info`.
- [x] Structured logging with file and console outputs.
- [x] React 18 + TypeScript + Vite + Tailwind CSS dashboard.
- [x] 13 section UI placeholders with non-functional design fidelity.
- [x] Approved HP typographic monogram branding and cybernetic design language.
- [x] Automated test suite (Pytest & TypeScript build verification).
- [x] Comprehensive documentation and startup tooling.

---

## Phase 2: Local AI Intelligence (Ollama Integration)
**Status: Planned (Awaiting User Authorization)**
- [ ] Connect backend to local Ollama daemon (`http://127.0.0.1:11434`).
- [ ] Support models: Llama 3.2, Mistral, Qwen, DeepSeek-R1.
- [ ] Server-Sent Events (SSE) streaming for real-time token rendering.
- [ ] Local conversation history persistence via SQLite.
- [ ] Parameter controls (Temperature, System Prompt, Context Length).

---

## Phase 3: Siri-Style Floating Voice Interface
**Status: Planned**
- [ ] Translucent, draggable, borderless floating desktop voice orb.
- [ ] Wake-word detection engine ("Hey HEVIKA").
- [ ] On-device Whisper speech-to-text (STT).
- [ ] Offline neural text-to-speech (TTS) engine (Piper / OpenVoice).
- [ ] Strict acoustic speaker verification to reject unauthorized voices.

---

## Phase 4: System Monitoring & Task Automation
**Status: Planned**
- [ ] Windows Management Instrumentation (WMI) performance monitor.
- [ ] Declarative multi-step task execution engine.
- [ ] Scheduled automation triggers (cron, window focus, battery state).
- [ ] Human-in-the-loop authorization dialogs for sensitive actions.

---

## Phase 5: Applications & File Management
**Status: Planned**
- [ ] Windows UI Automation tree traversal and application control.
- [ ] Semantic file and folder indexing using local vector embeddings.
- [ ] Fast content-addressed search across documents and source code.
- [ ] Non-destructive file operations with safety quarantine.

---

## Phase 6: Browser, Email & Calendar Automation
**Status: Planned**
- [ ] Isolated Chromium browser automation (Playwright).
- [ ] Local email client integration (Outlook / IMAP).
- [ ] Calendar schedule clash detection and daily briefing generation.
- [ ] Sensitive action confirmation gates.

---

## Phase 7: Long-Term Memory & Knowledge Graph
**Status: Planned**
- [ ] On-device SQLite vector database (`sqlite-vss`).
- [ ] Episodic and semantic user memory graphs.
- [ ] User memory inspection, modification, and wipe controls.
- [ ] Context decay algorithms for outdated transient information.

---

## Phase 8: Desktop Packaging & Companion App
**Status: Planned**
- [ ] Tauri desktop wrapper integration for native Windows executable (.exe / .msi).
- [ ] Windows System Tray background operation and automatic startup.
- [ ] Android companion app with secure local Wi-Fi pairing.
