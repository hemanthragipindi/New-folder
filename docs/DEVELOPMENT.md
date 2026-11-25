# HEVIKA AI — Developer Guide

> Quick guide to setting up, developing, testing, and verifying HEVIKA AI.

---

## 1. Prerequisites

Ensure your Windows 10 or 11 system has:
- **Python**: 3.12+ (Python 3.13 tested and verified)
- **Node.js**: v18+ (Node.js v25+ tested and verified)
- **Package Managers**: `uv` or `pip`, `npm`
- **Git**: Installed and available in PATH

---

## 2. Quick Setup

### Step 1: Clone or Navigate to the Workspace
```powershell
cd "A:\New folder"
```

### Step 2: Configure Environment Variables
Copy `.env.example` to `.env`:
```powershell
cp backend\.env.example backend\.env
```

### Step 3: Install Backend Dependencies
Using `uv` (recommended for speed) or standard Python `venv`:
```powershell
cd backend
uv venv --python 3.13 .venv
uv pip install -r requirements.txt
cd ..
```

### Step 4: Install Frontend Dependencies
```powershell
cd frontend
npm install
cd ..
```

---

## 3. Running Development Servers

### Option A: Convenience Scripts (PowerShell)
To start both servers in separate windows:
```powershell
.\scripts\start_all.ps1
```

Or run individual components:
- **Start Backend**: `.\scripts\start_backend.ps1` (or `.\scripts\start_backend.bat`)
- **Start Frontend**: `.\scripts\start_frontend.ps1` (or `.\scripts\start_frontend.bat`)

### Option B: Manual Command Line

**Terminal 1 — Backend (FastAPI)**:
```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Backend will be live at: `http://127.0.0.1:8000`  
Interactive API Docs (Swagger): `http://127.0.0.1:8000/docs`

**Terminal 2 — Frontend (Vite)**:
```powershell
cd frontend
npm run dev
```
Frontend will be live at: `http://127.0.0.1:5173`

---

## 4. Running Automated Tests

### Backend Test Suite (Pytest)
Run the full test suite with verbose output:
```powershell
cd backend
.\.venv\Scripts\pytest -v
```

All 4 unit tests covering:
- Configuration loader (`test_config.py`)
- Root endpoint `GET /` (`test_root.py`)
- Health check probe `GET /health` (`test_health.py`)
- System info endpoint `GET /api/v1/info` (`test_info.py`)

### Endpoint Verification Script
Verify live API responses without starting pytest:
```powershell
.\backend\.venv\Scripts\python.exe scripts\verify_endpoints.py
```

### Frontend TypeScript & Production Build Check
```powershell
cd frontend
npm run build
```
Verifies strict TypeScript compilation and outputs production bundles in `frontend/dist/`.

---

## 5. Coding Standards

- **Python**: Follow PEP 8, write strict type annotations, use Pydantic v2 schemas for all payloads, and log using `app.core.logging`.
- **TypeScript**: Strict mode enabled (`noUnusedLocals`, `strictNullChecks`). No `any` types in production models.
- **Styling**: Use utility classes from Tailwind CSS aligned with HEVIKA's cybernetic design language (`#07090e`, `#00f0ff`, `#0ea5e9`).
