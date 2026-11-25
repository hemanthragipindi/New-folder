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

*A Siri-first personal AI desktop assistant engineered for Windows 10 and 11.*

[![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078d4.svg)](#)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](#)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](#)
[![Frontend: React + Vite](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61dafb.svg)](#)
[![Architecture: Siri--First%20Orb](https://img.shields.io/badge/Interface-Floating%20Voice%20Orb-00f0ff.svg)](#)

</div>

---

## 🌟 The HEVIKA Experience

HEVIKA behaves **like Siri first**, and a dashboard only when you need it:

1. **Everyday Interaction (Primary Mode)**:
   - HEVIKA runs quietly in the background.
   - Say **"Hey HEVIKA"** (or press `Alt + Space`) to summon the floating voice orb.
   - The glowing cybernetic Sphere orb transitions through **Idle → Listening → Thinking → Speaking → Idle**.
   - Dynamic audio wave visualizer and speech bubbles provide immediate feedback.
2. **Management Dashboard (Secondary Mode)**:
   - Accessible via the **"Open Dashboard"** button on the floating assistant or from the Windows System Tray menu.
   - Deep-dive into 13 management sections: Analytics, System Health, Automation, Files, Memory, and Security.
3. **Windows System Tray**:
   - Background tray icon for quick summon, pause/resume, dashboard navigation, and exit.

---

## 📂 Project Architecture

```
HEVIKA-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   │   ├── endpoints/
│   │   │   │   ├── assistant.py         # Floating Assistant state machine APIs
│   │   │   │   └── info.py              # System metadata endpoint
│   │   │   └── router.py                # Aggregated API v1 router
│   │   ├── core/                        # Logging, exceptions & config
│   │   ├── models/                      # Pydantic schemas (assistant, responses)
│   │   ├── services/                    # AssistantService & SystemService
│   │   ├── config.py                    # Environment settings loader
│   │   └── main.py                      # FastAPI application
│   ├── tests/                           # 6 Automated Pytest unit tests
│   ├── requirements.txt
│   └── pytest.ini
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── FloatingAssistantOverlay.tsx # Primary Siri-Style Assistant View
│   │   │   ├── VoiceOrb.tsx                 # Glowing Sphere voice orb
│   │   │   ├── AudioWaveVisualizer.tsx      # Rhythmic audio frequency waves
│   │   │   ├── SystemTrayWidget.tsx         # Windows System Tray simulation
│   │   │   ├── HPLogo.tsx                   # Monogram brand emblem
│   │   │   ├── Header.tsx                   # Dashboard top bar with "Return to Orb"
│   │   │   └── Sidebar.tsx                  # 13-section navigation
│   │   ├── layouts/DashboardLayout.tsx
│   │   ├── pages/                           # 13 Management sections
│   │   ├── services/api.ts                  # Fetch API client
│   │   └── App.tsx                          # Dual-mode container
│   ├── package.json
│   └── vite.config.ts
│
├── docs/
│   ├── ARCHITECTURE.md                  # Siri-first architecture spec
│   ├── DEVELOPMENT.md                   # Developer onboarding
│   ├── ROADMAP.md                       # 8-phase roadmap
│   └── SECURITY.md                      # Security boundaries & least privilege
│
├── scripts/                             # Startup scripts & test runner
├── data/
├── logs/
└── README.md
```

---

## ⚡ Quick Start

```powershell
# 1. Start both services simultaneously:
.\scripts\start_all.ps1

# 2. Or start individually:
# Backend:
.\scripts\start_backend.ps1   # Runs on http://127.0.0.1:8000
# Frontend:
.\scripts\start_frontend.ps1  # Runs on http://127.0.0.1:5173
```

---

## 🧪 Automated Testing

```powershell
# Run backend pytest suite (all 6 tests passing):
cd backend; .\.venv\Scripts\pytest -v

# Run direct endpoint probe (all 6 endpoints passing):
.\backend\.venv\Scripts\python.exe scripts\verify_endpoints.py

# Verify frontend TypeScript build:
cd frontend; npm run build
```
