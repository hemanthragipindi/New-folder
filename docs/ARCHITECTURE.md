# HEVIKA AI — Architecture Specification (Phase 4: Native Windows Desktop Integration)

> **Product**: HEVIKA AI  
> **Application**: HEVIKA Desktop  
> **Tagline**: *Your Intelligence. Your Control.*  
> **Platform**: Windows 10/11  
> **Milestone**: Phase 4 — Native Windows Desktop Integration (Tauri 2 + Multi-Window + Tray + Sidecar)  

---

## 1. System Overview & Interaction Paradigms

HEVIKA AI combines a **Siri-First Floating Voice Assistant** with a **Local AI Reasoning Engine** and an **On-Demand Management Dashboard**:

```
+---------------------------------------------------------------------------------------+
|                                WINDOWS 10/11 ENVIRONMENT                              |
+---------------------------------------------------------------------------------------+
        |                                                        |
        v                                                        v
+-------------------------------------+             +-----------------------------------+
|      FLOATING VOICE ASSISTANT       |             |        MANAGEMENT DASHBOARD       |
|       (Primary User Interface)      |             |     (Secondary On-Demand UI)      |
|  - Siri-Style Voice Orb (Sphere)    |             |  - Full AI Chat Workspace         |
|  - States: Idle/Listen/Think/Speak  | <=========> |  - Multi-Thread Conversation List |
|  - Dynamic Audio Waveform Spectrum  |  Seamless   |  - Model Selector & Diagnostics   |
|  - Real-Time Token Streaming Bubble |  Transition |  - 13 Modular Configuration Views |
|  - Hotkey: Alt + Space              |             |  - System Health & Watchdog       |
+-------------------------------------+             +-----------------------------------+
        ^                                                        ^
        |                                                        |
        +---------------------------+----------------------------+
                                    | Localhost HTTP / SSE Stream
                                    v
+---------------------------------------------------------------------------------------+
|                         FASTAPI ASYNCHRONOUS BACKEND (Port 8000)                      |
|                                                                                       |
|  [Assistant State API]       [AI Intelligence API]          [Conversation Memory API] |
|   /api/v1/assistant/state     /api/v1/ai/status              /api/v1/ai/conversations |
|   /api/v1/assistant/wake      /api/v1/ai/models              /api/v1/ai/conversations/{id}|
|   /api/v1/assistant/dismiss   /api/v1/ai/chat                (CRUD & Context Limit)   |
|                               /api/v1/ai/chat/stream (SSE)                            |
+---------------------------------------------------------------------------------------+
           |                                                      |
           v                                                      v
+-------------------------------------+        +----------------------------------------+
|      LOCAL OLLAMA DAEMON            |        |     SQLITE CONVERSATION DATABASE       |
|    (http://127.0.0.1:11434)         |        |             (data/hevika.db)           |
|  - On-Device Neural Model (Llama 3) |        |  - conversations: id, title, model     |
|  - Zero Cloud API Keys Required     |        |  - messages: id, role, content, tokens |
|  - Air-Gapped Private Inference     |        |  - Strict Thread Isolation & WAL Mode  |
+-------------------------------------+        +----------------------------------------+
```

---

## 2. Local AI Intelligence Tier (Ollama)

### 2.1 Connection & Discovery
- **Default Endpoint**: `http://127.0.0.1:11434`
- **Configuration**: Overridable via `OLLAMA_HOST` in `.env`.
- **Health Verification**: Polled non-blockingly via `/api/version` and `/api/tags`.
- **Model Agnostic**: Automatically discovers all downloaded models (e.g. `llama3.2`, `mistral`, `deepseek-r1`). Users can switch models in real time without restarting the backend.
- **Graceful Degradation**: If Ollama is offline or the target model is unpulled, HEVIKA displays actionable diagnostic instructions with copyable pull commands (`ollama run llama3.2`) rather than throwing fatal crashes.

### 2.2 Streaming Protocol (Server-Sent Events)
- Endpoint: `POST /api/v1/ai/chat/stream`
- MIME Type: `text/event-stream`
- Event Flow:
  1. `data: {"type": "start", "conversation_id": "...", "model": "..."}`
  2. `data: {"type": "chunk", "content": "token"}` (repeated per generated token)
  3. `data: {"type": "done", "full_content": "...", "conversation_id": "..."}`
  4. Client abort signal is honored immediately, canceling the upstream generator and saving the partial transcript.

---

## 3. Conversation Memory Tier (SQLite)

### 3.1 Schema (`data/hevika.db`)
```sql
CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,          -- 'system' | 'user' | 'assistant'
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    tokens INTEGER,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX idx_messages_conversation_id ON messages(conversation_id, created_at);
CREATE INDEX idx_conversations_updated_at ON conversations(updated_at DESC);
```

### 3.2 Context Assembly & Isolation
- Each conversation thread is strictly isolated. Queries against conversation $A$ never load messages from conversation $B$.
- When a prompt is submitted, the conversation service fetches the last $N$ messages (default $N = 10$, configurable via `MAX_CONTEXT_MESSAGES`) ordered chronologically.
- The system prepends the configurable `HEVIKA_SYSTEM_PROMPT` to establish identity, tone, and safety boundaries before passing the context array to Ollama.

---

## 4. Assistant Persona & Boundary Enforcement

The assistant behavior is governed by the system prompt:
1. **Clear Identity**: Identifies as HEVIKA, personal desktop assistant.
2. **Honesty & Transparency**: Acknowledges ignorance when information is absent.
3. **No Phantom Execution**: Never claims to have manipulated local files, spawned processes, or executed commands unless real validated tool pipelines exist.
4. **Local Autonomy**: Never solicits cloud credentials or transmits user inputs to third-party endpoints.

---

## 5. Voice Intelligence Architecture (Phase 3)

```
[Microphone In]
       │
       ▼
[Audio Stream / Web Audio API] ──(PCM Chunks)──► [openWakeWord] ("Hey HEVIKA" Trigger)
       │                                                │
       ▼                                                ▼
[Audio Buffer] ──► [faster-whisper STT] ────────► AssistantState: LISTENING
                          │
                          ▼ (User Transcript)
                 [Ollama LLM Reasoning] ────────► AssistantState: THINKING
                          │
                          ▼ (AI Text Reply)
                 [Modular TTS Synthesizer] ─────► AssistantState: SPEAKING
                 (Piper / Windows SAPI5)
                          │
                          ▼
                   [Audio Output]
```

### 5.1 Speech-to-Text (STT) — faster-whisper
- **Quantization**: `int8` CPU inference with lazy model instantiation.
- **Audio Decoding**: Accepts WAV/PCM/MP3/WebM, normalized to 16kHz mono float32.
- **Privacy**: In-memory buffer processing; audio files are not persisted to disk.

### 5.2 Text-to-Speech (TTS) — Modular Piper & Windows SAPI5
- **Dual Engine**: Checks for local Piper models (`data/tts_models/`); provides zero-dependency native Windows SAPI5 (`pyttsx3`) fallback.
- **Interruption**: Client-side audio element stops instantly upon user cancel or interruption.

### 5.3 Wake-Word Engine — openWakeWord
- **Phrase**: "Hey HEVIKA" (acoustic scoring & openWakeWord model).
- **Privacy Gating**: Background listening is strictly opt-in (`is_active = false` default).
- **Debounce**: 3.0s suppression window prevents double-triggering.

### 5.4 Biometric Speaker Verification
- **Methodology**: Local Acoustic Spectrogram Cosine Embedding.
- **Security Scope**: Biometrics are advisory only. Destructive actions require explicit UI approval.

---

## 6. Native Windows Desktop Integration (Phase 4 — Tauri 2)

```
+---------------------------------------------------------------------------------------+
|                               TAURI 2 NATIVE DESKTOP SHELL                            |
|                                                                                       |
|  [Single Instance Guard]   [Global Shortcut: Alt+Space]   [Native Windows Tray]       |
|  - Prevents multi-process   - HWND-level OS key hook       - HP Monogram Icon         |
|  - Focuses existing window  - Toggles floating assistant   - Context menu & summon    |
|                                                                                       |
|  +--------------------------------+       +-----------------------------------------+ |
|  |       "assistant" WINDOW       |       |           "dashboard" WINDOW            | |
|  | - Label: assistant             |       | - Label: dashboard                      | |
|  | - Frameless, Transparent (ARGB)|       | - Standard Framed / Frameless Titlebar  | |
|  | - Always-on-Top (Z-Order Top)  |       | - Centered (1200x800)                   | |
|  | - Position: Bottom-Right       |       | - Hidden on Close (prevent_close hook)  | |
|  | - data-tauri-drag-region       |       | - Multi-view management & settings      | |
|  +--------------------------------+       +-----------------------------------------+ |
|                                   |       |                                           |
|                     React 18 + Vite Frontend (dist/index.html)                        |
|                     - Query Routing: ?window=assistant vs ?window=dashboard           |
|                     - Custom TitleBar with minimize/maximize/hide                     |
|                     - TauriService wrapper with graceful browser fallback             |
+---------------------------------------------------------------------------------------+
                                    │
                                    │ Backend Lifecycle Management
                                    ▼
+---------------------------------------------------------------------------------------+
|                       STANDALONE PYTHON BACKEND SIDECAR                               |
|                               (hevika-backend.exe)                                    |
|  - Checked on launch via http://127.0.0.1:8000/health                                 |
|  - Spawns compiled PyInstaller binary if port 8000 is inactive                        |
|  - Child process gracefully terminated when Tauri shell exits                         |
|  - Database path automatically directed to %APPDATA%/HEVIKA/hevika.db                 |
+---------------------------------------------------------------------------------------+
```

### 6.1 Multi-Window Architecture
HEVIKA implements a multi-window native architecture configured in `tauri.conf.json`:
1. **Assistant Window (`assistant`)**:
   - Frameless (`decorations: false`), transparent (`transparent: true`), and pinned (`always_on_top: true`).
   - Sized at 420x580 px and positioned at the bottom right corner of the primary display.
   - Hosts the floating Sphere orb, real-time audio waveforms, and streaming response bubbles.
2. **Dashboard Window (`dashboard`)**:
   - Secondary full-featured workspace (1200x800 px) with full configuration, conversation management, and telemetry.
   - **Close Interception**: When the user clicks the close button (`X`) on the dashboard, Tauri intercepts `WindowEvent::CloseRequested`, calls `api.prevent_close()`, and invokes `dashboard.hide()`. HEVIKA continues running quietly in the background without quitting.

### 6.2 System Tray & Global Shortcuts
- **Native System Tray**: Pinned to the Windows taskbar tray with a custom HP monogram icon. Right-click context menu provides *Show Assistant*, *Open Dashboard*, *Pause/Resume Voice*, *Settings*, and *Exit HEVIKA*. Left-clicking the icon toggles the assistant window.
- **Global Shortcut**: `Alt + Space` is registered natively with Windows via `tauri-plugin-global-shortcut`. Pressing it from any application brings the assistant window to the foreground.

### 6.3 Backend Lifecycle & Sidecar Management
- On startup, Tauri queries `http://127.0.0.1:8000/health`. If already alive (e.g. during development), it connects directly.
- If not running, Tauri spawns the `hevika-backend.exe` sidecar binary.
- On application exit (`RunEvent::ExitRequested`), Tauri cleanly terminates the spawned child process to ensure no orphaned processes remain.

### 6.4 Windows User AppData Persistence
In desktop mode, HEVIKA dynamically resolves storage paths to `%APPDATA%\HEVIKA\hevika.db` using `APPDATA` environment variables, ensuring write permissions across standard user accounts without requiring administrator elevation.
