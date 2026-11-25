# HEVIKA AI — Architecture Specification

> **Product**: HEVIKA AI  
> **Application**: HEVIKA Desktop  
> **Tagline**: *Your Intelligence. Your Control.*  
> **Platform**: Windows 10/11  
> **Phase**: Phase 1 — Project Foundation  

---

## 1. Architectural Philosophy

HEVIKA AI is engineered as a **local-first, privacy-respecting, modular personal AI desktop assistant**. The architectural design adheres to four core pillars:

1. **Modular Decoupling**: The backend and frontend are strictly separated through documented HTTP/JSON REST APIs, allowing independent testing, versioning, and zero coupling.
2. **Localhost Isolation**: Development and operational services bind strictly to `127.0.0.1`. No external network exposure or telemetry leakage occurs.
3. **Least Privilege**: The system operates entirely under standard Windows user accounts, requiring zero Administrator / UAC elevation.
4. **Tauri-Ready Architecture**: The React/TypeScript frontend and FastAPI backend are organized to enable direct integration with Tauri in future desktop packaging phases without rewriting core business logic.

---

## 2. High-Level System Architecture

```mermaid
graph TD
    subgraph Frontend["Frontend Layer (Port 5173 / Tauri Webview)"]
        UI["React 18 + TypeScript Dashboard"]
        State["Status & Navigation State"]
        API_Client["API Service (HTTP/Fetch)"]
        UI --> State
        State --> API_Client
    end

    subgraph Backend["Backend Layer (FastAPI — Port 8000)"]
        Main["app/main.py (Lifespan & CORS)"]
        Router["app/api/v1/router.py"]
        Services["app/services/system_service.py"]
        Config["app/config.py (Pydantic Settings)"]
        Core["app/core/ (Logging & Error Handlers)"]

        Main --> Router
        Router --> Services
        Services --> Config
        Main --> Core
    end

    subgraph Storage["Future Data Layer (Phase 2+)"]
        SQLite[("Local SQLite Database")]
        VectorStore[("Vector Embeddings Store")]
    end

    API_Client -- "HTTP/JSON (Localhost Only)" --> Main
    Services -. "Planned Phase 2+" .-> Storage
```

---

## 3. Backend Architecture

### 3.1 Technology Stack
- **Language**: Python 3.12+ (Tested on Python 3.13)
- **Framework**: FastAPI (high-performance asynchronous ASGI framework)
- **Server**: Uvicorn (ASGI server bound to `127.0.0.1:8000`)
- **Settings**: Pydantic Settings (`BaseSettings` loading `.env` with validation)
- **Testing**: Pytest with `pytest-asyncio` and `httpx`

### 3.2 Directory Layout
```
backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── endpoints/
│   │       │   ├── __init__.py
│   │       │   └── info.py          # GET /api/v1/info
│   │       ├── __init__.py
│   │       └── router.py            # API v1 Router aggregation
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                # Environment-driven settings
│   │   ├── errors.py                # Centralized exception handlers
│   │   └── logging.py               # Structured logging configuration
│   ├── models/
│   │   ├── __init__.py
│   │   └── responses.py             # Pydantic v2 response schemas
│   ├── services/
│   │   ├── __init__.py
│   │   └── system_service.py        # System metadata, health, uptime
│   ├── utils/
│   │   └── __init__.py
│   ├── config.py                    # Root settings export
│   └── main.py                      # FastAPI application & lifespan
├── tests/
│   ├── __init__.py
│   ├── conftest.py                  # Pytest async client fixtures
│   ├── test_config.py               # Configuration unit tests
│   ├── test_health.py               # GET /health tests
│   ├── test_info.py                 # GET /api/v1/info tests
│   └── test_root.py                 # GET / tests
├── requirements.txt
├── pytest.ini
└── .env.example
```

### 3.3 Core Endpoints (Phase 1)
| Method | Path | Description | Access |
|---|---|---|---|
| `GET` | `/` | Root greeting, product identity, and resource discovery links | Public (Localhost) |
| `GET` | `/health` | Server health check, uptime in seconds, system timestamp | Public (Localhost) |
| `GET` | `/api/v1/info` | Comprehensive product metadata, platform details, feature flags | Public (Localhost) |

---

## 4. Frontend Architecture

### 4.1 Technology Stack
- **Framework**: React 18 + TypeScript (Strict typing enabled)
- **Build Tool**: Vite 5 (Ultra-fast HMR and optimized production bundling)
- **Styling**: Tailwind CSS 3 (Deep navy `#07090e`, cyan `#00f0ff`, electric blue `#0ea5e9`)
- **Icons**: Lucide React
- **Design Language**: Minimal futuristic cybernetic dashboard with glassmorphism

### 4.2 Module Organization
The frontend encapsulates 13 functional sections corresponding to the long-term vision:
1. **Home**: Live telemetry, product identity, enabled modules vs. roadmap.
2. **AI Chat**: Conversation workspace mockup (ready for Ollama in Phase 2).
3. **Voice**: Siri-style floating voice interface mockup with speaker verification controls.
4. **System**: Windows hardware performance watchdog (CPU, RAM, Disk I/O).
5. **Automation**: Multi-step declarative workflow designer.
6. **Applications**: Windows registered applications manager.
7. **Files**: Semantic document indexing and file explorer placeholder.
8. **Email**: Local email and calendar synchronization mockup.
9. **Browser**: Headless browser automation and web agent controller.
10. **Memory**: Long-term episodic and semantic memory graph viewer.
11. **Permissions**: Granular user-controlled security matrix.
12. **Activity**: Structured event audit trail.
13. **Settings**: Desktop configuration, API endpoints, and startup behavior.

---

## 5. Security Architecture

1. **Zero Administrator Elevation**: All operations run in user-space without UAC prompts.
2. **Strict Loopback Binding**: Development servers listen exclusively on `127.0.0.1`.
3. **Origin Restriction (CORS)**: FastAPI only allows requests originating from local Vite development servers (`http://localhost:5173`, `http://127.0.0.1:5173`).
4. **Hardware Access Inactive**: Microphones, cameras, and external peripherals remain unaccessed in Phase 1.
5. **Data Protection**: Secrets and API keys are never embedded in frontend bundles or committed to source control.
