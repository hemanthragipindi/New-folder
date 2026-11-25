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

*A premium, private, local-first personal AI desktop assistant engineered for Windows 10 and 11.*

[![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078d4.svg)](#)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](#)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](#)
[![Frontend: React + Vite](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61dafb.svg)](#)
[![Architecture: Modular & Secure](https://img.shields.io/badge/Architecture-Modular%20%26%20Secure-00f0ff.svg)](#)

</div>

---

## 🚀 Overview

HEVIKA AI is designed to be your autonomous Windows desktop assistant, combining local neural intelligence (via Ollama) with desktop automation, voice interaction, and privacy-preserving long-term memory.

**Current Milestone**: **Phase 1 — Project Foundation**  
Phase 1 establishes a rock-solid, production-grade architectural baseline with:
- Modular asynchronous **FastAPI** backend with Pydantic v2 settings.
- Cybernetic dark/cyan **React 18 + TypeScript + Vite + Tailwind CSS** dashboard.
- Full UI architecture spanning **13 modular capability sections**.
- Strict **zero-administrator, localhost-only, least-privilege security posture**.
- Complete unit test suite with automated verification.

---

## 📂 Project Architecture

```
HEVIKA-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── endpoints/
│   │   │       │   └── info.py          # GET /api/v1/info
│   │   │       └── router.py            # API v1 aggregator
│   │   ├── core/
│   │   │   ├── errors.py                # Uniform JSON error handlers
│   │   │   └── logging.py               # Structured logger
│   │   ├── models/
│   │   │   └── responses.py             # Pydantic response models
│   │   ├── services/
│   │   │   └── system_service.py        # System info & health logic
│   │   ├── utils/
│   │   ├── config.py                    # Environment settings loader
│   │   └── main.py                      # FastAPI app & lifespan
│   ├── tests/
│   │   ├── conftest.py                  # Async client fixtures
│   │   ├── test_config.py               # Settings unit test
│   │   ├── test_health.py               # /health unit test
│   │   ├── test_info.py                 # /api/v1/info unit test
│   │   └── test_root.py                 # / root unit test
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/
│   │   │   ├── Header.tsx               # Status bar & telemetry pill
│   │   │   ├── HPLogo.tsx               # Monogram branding
│   │   │   ├── PlaceholderCard.tsx      # Roadmap capability card
│   │   │   ├── SectionHeader.tsx        # Standard page header
│   │   │   ├── Sidebar.tsx              # 13-section navigation
│   │   │   └── StatusBar.tsx            # Windows desktop footer
│   │   ├── hooks/
│   │   │   └── useBackendStatus.ts      # Live polling hook
│   │   ├── layouts/
│   │   │   └── DashboardLayout.tsx      # Core desktop layout
│   │   ├── pages/                       # 13 Section Pages
│   │   ├── services/
│   │   │   └── api.ts                   # Fetch API client
│   │   ├── types/
│   │   │   └── index.ts                 # TypeScript definitions
│   │   ├── App.tsx                      # Root application
│   │   ├── index.css                    # Cybernetic theme & glassmorphism
│   │   └── main.tsx
│   ├── package.json
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   └── vite.config.ts
│
├── docs/
│   ├── ARCHITECTURE.md                  # Comprehensive architecture
│   ├── DEVELOPMENT.md                   # Developer onboarding
│   ├── ROADMAP.md                       # 8-phase long-term roadmap
│   └── SECURITY.md                      # Security boundaries & threat model
│
├── scripts/
│   ├── start_all.ps1                    # Launch backend + frontend
│   ├── start_backend.ps1                # Launch FastAPI backend
│   ├── start_frontend.ps1               # Launch Vite frontend
│   └── verify_endpoints.py              # Endpoint verification probe
│
├── data/                                # Persistent storage (Phase 2+)
├── logs/                                # System execution logs
├── .gitignore
└── README.md
```

---

## ⚡ Quick Start

### 1. Requirements
- Windows 10 or 11
- Python 3.12+ (Python 3.13 tested)
- Node.js 18+ (Node.js 25 tested)

### 2. Setup Backend
```powershell
cd backend
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
cd ..
```

### 3. Setup Frontend
```powershell
cd frontend
npm install
cd ..
```

### 4. Launch Application
To launch both services simultaneously:
```powershell
.\scripts\start_all.ps1
```

Or run manually:
- **FastAPI Backend**: `.\scripts\start_backend.ps1` (runs on `http://127.0.0.1:8000`)
- **React Frontend**: `.\scripts\start_frontend.ps1` (runs on `http://127.0.0.1:5173`)

---

## 📡 API Endpoints

| Endpoint | Method | Response Model | Description |
|---|---|---|---|
| `/` | `GET` | `RootResponse` | Welcomes client and provides endpoint discovery links |
| `/health` | `GET` | `HealthResponse` | Returns service status, uptime seconds, platform info |
| `/api/v1/info` | `GET` | `SystemInfoResponse` | Product identity, enabled features, roadmap preview |
| `/docs` | `GET` | Swagger UI | Interactive OpenAPI documentation (dev mode) |

---

## 🧪 Testing

### Backend Unit Tests (Pytest)
```powershell
cd backend
.\.venv\Scripts\pytest -v
```

### Direct Endpoint Probe
```powershell
.\backend\.venv\Scripts\python.exe scripts\verify_endpoints.py
```

### Frontend TypeScript & Production Build
```powershell
cd frontend
npm run build
```

---

## 🔒 Security Baseline

- **Zero Administrator Elevation**: Operates without UAC elevation.
- **Localhost Isolation**: Binds strictly to `127.0.0.1`.
- **Restricted CORS**: Accepts requests exclusively from `http://localhost:5173`.
- **Hardware Safe**: No microphone or webcam access in Phase 1.
- **No Arbitrary Execution**: Strict typing and domain logic throughout.

---

## 🗺️ Long-Term Roadmap

- **Phase 1: Project Foundation (Completed)**
- **Phase 2: Local AI Intelligence (Ollama)**
- **Phase 3: Floating Voice Interface & Speaker Verification**
- **Phase 4: Windows Telemetry & Workflow Automation**
- **Phase 5: Desktop App & Semantic File Intelligence**
- **Phase 6: Email, Calendar & Browser Integration**
- **Phase 7: Long-Term Memory & Knowledge Graphs**
- **Phase 8: Desktop Packaging (Tauri) & Android Companion**

See [docs/ROADMAP.md](docs/ROADMAP.md) for details.
