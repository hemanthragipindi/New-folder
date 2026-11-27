# HEVIKA AI — Desktop Assistant

<div align="center">

```
  ██   ██ ███████ ██    ██ ██ ██   ██  █████      █████  ██ 
  ██   ██ ██      ██    ██ ██ ██  ██  ██   ██    ██   ██ ██ 
  ███████ █████   ██    ██ ██ █████   ███████    ███████ ██ 
  ██   ██ ██       ██  ██  ██ ██  ██  ██   ██    ██   ██ ██ 
  ██   ██ ███████   ████   ██ ██   ██ ██   ██    ██   ██ ██ 
```

**Your Intelligence. Your Control.**

*A Siri-first, private, local-first personal AI desktop assistant engineered for Windows 10 and 11.*

[![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078d4.svg)](#)
[![Desktop: Tauri 2](https://img.shields.io/badge/Desktop-Tauri%202-e5653b.svg)](#)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](#)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](#)
[![Frontend: React + Vite](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61dafb.svg)](#)
[![Local AI: Ollama](https://img.shields.io/badge/Local%20AI-Ollama-00f0ff.svg)](#)
[![Voice STT: faster--whisper](https://img.shields.io/badge/STT-faster--whisper-blue.svg)](#)
[![Voice TTS: Piper%2FSAPI5](https://img.shields.io/badge/TTS-Piper%20%2F%20SAPI5-purple.svg)](#)
[![Wake Word: openWakeWord](https://img.shields.io/badge/Wake%20Word-openWakeWord-orange.svg)](#)
[![Memory: SQLite](https://img.shields.io/badge/Memory-SQLite%20(Local)-emerald.svg)](#)

</div>

---

## 🌟 The HEVIKA Experience

HEVIKA behaves **like Siri first**, and a dashboard only when you need it:

1. **Everyday Interaction (Primary Mode)**:
   - HEVIKA runs quietly in the background.
   - Summon the floating Sphere voice orb via `Alt + Space`, click, or text input.
   - Real-time token streaming from local **Ollama** models directly into the assistant speech bubble.
   - Animated Sphere orb transitions through **Idle → Listening → Thinking → Speaking → Idle**.
2. **Management Dashboard (Secondary Mode)**:
   - Accessible on-demand with one click from the floating assistant.
   - Comprehensive **AI Chat & Memory workspace**: conversation history, model selector, message search, and thread deletion.
   - 13 configuration views: Analytics, System Health, Automation, Files, Memory, and Security.
3. **Windows System Tray**:
   - Background tray icon for quick summon, pause/resume, dashboard navigation, and exit.

---

## 📡 API Endpoints

### Voice Intelligence Endpoints (Phase 3)
| Endpoint | Method | Response Model | Description |
|---|---|---|---|
| `/api/v1/voice/status` | `GET` | `VoiceSystemStatus` | Comprehensive aggregate status across STT, TTS, Wake-Word, and Biometrics |
| `/api/v1/voice/devices` | `GET` | `AudioDevicesResponse` | Enumerates system microphones and playback devices |
| `/api/v1/voice/stt` | `POST` | `STTTranscriptionResponse` | Transcribes base64 audio payload using faster-whisper |
| `/api/v1/voice/stt/upload` | `POST` | `STTTranscriptionResponse` | Accepts multipart audio file uploads for transcription |
| `/api/v1/voice/tts/voices` | `GET` | `TTSVoicesResponse` | Lists local neural Piper and Windows SAPI5 voices |
| `/api/v1/voice/tts` | `POST` | `TTSResponse` | Synthesizes text to spoken audio formatted as base64 WAV |
| `/api/v1/voice/tts/stream` | `POST` | `audio/wav` | Streams raw binary audio/wav output for direct browser playback |
| `/api/v1/voice/wakeword/status`| `GET` | `WakeWordStatus` | Current openWakeWord configuration and listening status |
| `/api/v1/voice/wakeword/control`| `POST` | `WakeWordStatus` | Enables or disables background microphone listening with privacy controls |
| `/api/v1/voice/wakeword/detect` | `POST` | `WakeWordDetectResponse`| Evaluates 16kHz PCM audio chunk for wake-word detection |
| `/api/v1/voice/speaker/status` | `GET` | `SpeakerStatusResponse` | Speaker verification status and documented acoustic limitations |
| `/api/v1/voice/speaker/enroll` | `POST` | `SpeakerProfile` | Opt-in voice biometric fingerprint enrollment |
| `/api/v1/voice/speaker/verify` | `POST` | `SpeakerVerifyResponse` | Compares speech sample against enrolled voice profile |
| `/api/v1/voice/interact` | `POST` | `dict` | End-to-end voice turn: Audio In -> STT -> Ollama -> TTS -> Audio Out |

### Local AI Intelligence Endpoints (Phase 2)
| Endpoint | Method | Response Model | Description |
|---|---|---|---|
| `/api/v1/ai/status` | `GET` | `AIStatusResponse` | Checks Ollama daemon connectivity, version, and model readiness |
| `/api/v1/ai/models` | `GET` | `ModelsListResponse` | Discovers all locally installed Ollama models |
| `/api/v1/ai/chat` | `POST` | `ChatResponse` | Synchronous AI response generation with SQLite context persistence |
| `/api/v1/ai/chat/stream` | `POST` | `text/event-stream` | Real-time token streaming via Server-Sent Events (SSE) |
| `/api/v1/ai/conversations` | `POST` | `Conversation` | Creates a new conversation thread |
| `/api/v1/ai/conversations` | `GET` | `list[Conversation]` | Lists conversation threads ordered by recent activity |
| `/api/v1/ai/conversations/{id}` | `GET` | `ConversationWithMessages` | Retrieves conversation thread with full message history |
| `/api/v1/ai/conversations/{id}` | `DELETE` | `dict` | Deletes conversation thread and cascades message deletion |

### Assistant & Core Endpoints (Phase 1)
| Endpoint | Method | Response Model | Description |
|---|---|---|---|
| `/api/v1/assistant/state` | `GET` / `POST` | `AssistantStatus` | Gets or updates floating orb lifecycle state |
| `/api/v1/assistant/wake` | `POST` | `AssistantStatus` | Simulates wake-word activation (`"Hey HEVIKA"`) |
| `/api/v1/assistant/dismiss` | `POST` | `AssistantStatus` | Resets assistant to minimal `idle` mode |
| `/health` | `GET` | `HealthResponse` | Health check probe with uptime in seconds |
| `/api/v1/info` | `GET` | `SystemInfoResponse` | Metadata, platform verification, and roadmap preview |
| `/` | `GET` | `RootResponse` | Root welcome and resource discovery links |

---

## ⚡ Quick Start

### 1. Requirements
- Windows 10 or 11
- Python 3.12+ (Python 3.13 tested)
- Node.js 18+ (Node.js 25 tested)
- [Ollama for Windows](https://ollama.com/download/windows) (for live local LLM inference)

### 2. Download a Model (Optional but recommended)
```powershell
ollama pull llama3.2
```

### 3. Launch Both Services
```powershell
.\scripts\start_all.ps1
```
*(Or double-click `scripts\start_all.bat`)*

- **Floating Assistant**: `http://127.0.0.1:5173`
- **Backend API**: `http://127.0.0.1:8000`
- **Swagger Documentation**: `http://127.0.0.1:8000/docs`

### 4. Native Desktop Shell (Tauri 2)
```powershell
# Run the native desktop app with live reload:
cd frontend
npx tauri dev

# Package standalone backend sidecar:
.\scripts\build_backend_sidecar.ps1

# Build complete Windows desktop installer (.msi / .exe):
.\scripts\build_desktop.ps1
```

---

## 🧪 Testing

```powershell
# Run backend pytest suite (all 35 unit tests passing):
cd backend; .\.venv\Scripts\pytest -v

# Run direct 20-endpoint API probe:
.\backend\.venv\Scripts\python.exe scripts\verify_endpoints.py

# Verify frontend TypeScript build:
cd frontend; npm run build
```
