# HEVIKA AI — Developer & Ollama Setup Guide

> Comprehensive instructions for running, testing, and developing HEVIKA AI with local Ollama intelligence.

---

## 1. Prerequisites

- **OS**: Windows 10 or 11
- **Python**: 3.12+ (Python 3.13 tested)
- **Node.js**: v18+ (Node.js v25 tested)
- **Package Managers**: `uv` or `pip`, `npm`
- **Local AI Daemon**: [Ollama for Windows](https://ollama.com/download/windows) (Optional for test suite, required for live local inference)

---

## 2. Ollama Setup (For Live AI Inference)

### Step 1: Install Ollama
Download and run the Windows installer from:  
[https://ollama.com/download/windows](https://ollama.com/download/windows)

### Step 2: Start the Ollama Service
Once installed, Ollama will automatically run in the Windows system tray or can be started via terminal:
```powershell
ollama serve
```

Verify it is running:
```powershell
curl http://127.0.0.1:11434/api/version
```
Expected output: `{"version":"..."}`

### Step 3: Download a Recommended Model
We recommend **Llama 3.2** (3B parameters) for balanced speed and reasoning on modern laptops:
```powershell
ollama pull llama3.2
```

Other compatible models:
- `ollama pull qwen2.5`
- `ollama pull mistral`
- `ollama pull deepseek-r1:1.5b`

---

## 3. Environment Configuration

Copy the example configuration file:
```powershell
cp backend\.env.example backend\.env
```

Key variables in `backend/.env`:
```ini
# Ollama configuration
OLLAMA_HOST="http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL="llama3.2:latest"
OLLAMA_TIMEOUT_SECONDS=60.0

# Memory & SQLite
SQLITE_DB_PATH="data/hevika.db"
MAX_CONTEXT_MESSAGES=10

# Voice Intelligence (Phase 3)
WHISPER_MODEL_SIZE="base"
WHISPER_DEVICE="cpu"
WHISPER_COMPUTE_TYPE="int8"
TTS_ENGINE="pyttsx3"
WAKE_WORD_ENABLED=false
WAKE_WORD_PHRASE="Hey HEVIKA"
SPEAKER_VERIFICATION_ENABLED=false
```

---

## 4. Running the Development Servers

### Convenience Launcher (Recommended)
```powershell
.\scripts\start_all.ps1
```

Or individual commands:

**Terminal 1 — Backend (FastAPI)**:
```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Terminal 2 — Frontend (Vite)**:
```powershell
cd frontend
npm run dev
```

Visit:
- **Frontend**: `http://127.0.0.1:5173`
- **Swagger Docs**: `http://127.0.0.1:8000/docs`

---

## 5. Tauri 2 Desktop Shell Development & Packaging

### Prerequisites for Native Desktop Builds
1. **Rust Toolchain**: Install `rustup` from [https://rustup.rs](https://rustup.rs) or via `winget`:
   ```powershell
   winget install Rustlang.Rustup
   ```
2. **Microsoft C++ Build Tools**: Required by `cargo` on Windows (Visual Studio 2022 Build Tools with C++ workload).

### Running in Native Desktop Mode (Dev)
```powershell
cd frontend
npx tauri dev
```
This launches the native desktop window (`assistant` orb) and proxy to the Vite dev server with native shortcuts and tray icon active.

### Packaging the Backend Sidecar (`hevika-backend.exe`)
```powershell
.\scripts\build_backend_sidecar.ps1
```
This invokes PyInstaller with `backend/hevika-backend.spec` and outputs a standalone executable to `frontend/src-tauri/binaries/hevika-backend.exe`.

### Packaging the Complete Windows Desktop Installer
```powershell
.\scripts\build_desktop.ps1
```
This builds the production frontend (`npm run build`), bundles the backend sidecar, and invokes `tauri build` to produce `.msi` and `.exe` installers in `frontend/src-tauri/target/release/bundle/`.

---

## 6. Automated Testing

All tests use mocks for external services so they pass even when Ollama is not running:

```powershell
# Run backend pytest suite (35 tests covering Desktop, STT, TTS, Wake-Word, Biometrics, AI, and conversations):
cd backend
.\.venv\Scripts\pytest -v

# Run direct 20-endpoint API probe:
.\backend\.venv\Scripts\python.exe scripts\verify_endpoints.py

# Verify frontend TypeScript build:
cd frontend
npm run build
```
