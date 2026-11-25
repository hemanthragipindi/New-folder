# HEVIKA AI — Architecture Specification (Updated: Siri-First Experience)

> **Product**: HEVIKA AI  
> **Application**: HEVIKA Desktop  
> **Tagline**: *Your Intelligence. Your Control.*  
> **Platform**: Windows 10/11  
> **Primary Paradigm**: Background Windows Application with Floating Voice Assistant  
> **Secondary Paradigm**: On-Demand Management Dashboard  

---

## 1. Updated Product Experience & Architecture

HEVIKA AI is engineered with a **Siri-First, Background-Engine-Driven Architecture**. The user does not interact through a heavyweight dashboard for everyday tasks. Instead:

```
+-------------------------------------------------------------------------+
|                        WINDOWS 10/11 RUNTIME                            |
+-------------------------------------------------------------------------+
       |                                                 |
       v                                                 v
+-------------------------------+             +---------------------------+
|      FLOATING ASSISTANT       |             |   MANAGEMENT DASHBOARD    |
|       (Primary Mode)          |             |     (Secondary Mode)      |
|  - Siri-Style Voice Orb (Sphere)            |  - System Health & Telemetry
|  - States: Idle/Listen/Think/Speak          |  - Memory & Permissions  |
|  - Audio Wave Visualizer      | <=========> |  - Automation & Workflows |
|  - Instant Shortcut: Alt+Space|             |  - 13 Modular UI Views    |
+-------------------------------+             +---------------------------+
       ^                                                 ^
       |                                                 |
       +------------------------+------------------------+
                                | Localhost HTTP / JSON
                                v
+-------------------------------------------------------------------------+
|                    FASTAPI BACKGROUND ENGINE (Port 8000)                |
|  - Assistant State Machine (/api/v1/assistant/state, /wake, /dismiss)   |
|  - System & Telemetry Endpoints (/health, /api/v1/info, /)              |
|  - Pydantic Settings, Structured Logging & Restricted CORS Policy       |
+-------------------------------------------------------------------------+
                                |
                                v
+-------------------------------------------------------------------------+
|                  WINDOWS SYSTEM TRAY CONTROLLER                         |
|  - Background daemon lifecycle (auto-start on Windows boot)             |
|  - Quick tray menu: Summon Orb, Open Dashboard, Pause Engine, Exit      |
+-------------------------------------------------------------------------+
```

---

## 2. Updated Component Responsibilities

| Component | Responsibility | User Interaction |
|---|---|---|
| **Floating Assistant** | **Everyday interaction (Primary)** | Floating Sphere voice orb, wake word ("Hey HEVIKA"), dynamic wave visualizer, voice & text responses. |
| **Background Engine** | **AI, voice and automation** | High-performance FastAPI service running on `127.0.0.1:8000`, managing state machine and system integration. |
| **Dashboard** | **Analytics and management (Secondary)** | Deep-dive telemetry, process watchdog, 13 modular capability placeholders, security & permissions matrix. |
| **System Tray** | **Quick controls & background state** | Windows taskbar tray icon with context menu: Summon Orb, Open Dashboard, Pause/Resume, Exit. |

---

## 3. Floating Assistant State Machine

The floating voice orb transitions through four deterministic lifecycle states:

```mermaid
stateDiagram-v2
    [*] --> Idle: Application Start / Boot
    Idle --> Listening: "Hey HEVIKA" / Alt+Space / Orb Click
    Listening --> Thinking: Speech Finished / Query Captured
    Thinking --> Speaking: Local AI Inference Complete
    Speaking --> Idle: Voice Response Finished / Timeout
    Listening --> Idle: Dismiss / Silence Timeout
```

1. **`idle`**: The orb remains in a compact, minimally breathing standby state with soft orbital rings and particle glow. Low visual overhead.
2. **`listening`**: The orb pulses with electric cyan acoustic ripples, audio reactive frequency bars expand, indicating microphone input is being captured.
3. **`thinking`**: The orb transitions into a swirling chromatic neural vortex, processing the query with the local inference engine.
4. **`speaking`**: The orb dynamically oscillates with cyan/sky-blue frequency waves, synthesizing voice response and displaying interactive speech bubbles.

---

## 4. Backend Endpoints (Phase 1)

### Assistant State Endpoints
- `GET /api/v1/assistant/state`: Retrieves current lifecycle state (`idle`, `listening`, `thinking`, `speaking`), visibility, and current transcript.
- `POST /api/v1/assistant/state`: Updates assistant state machine.
- `POST /api/v1/assistant/wake`: Simulates wake-word activation (`"Hey HEVIKA"`), moving assistant into `listening` mode.
- `POST /api/v1/assistant/dismiss`: Resets assistant to minimal `idle` mode.

### Core System Endpoints
- `GET /`: Root welcome and endpoint discovery.
- `GET /health`: Health probe with server uptime in seconds.
- `GET /api/v1/info`: Metadata, platform verification, and capability roadmap.

---

## 5. Security & Isolation

- **Non-Admin Execution**: Zero elevated Windows permissions.
- **Strict Loopback Binding**: Binds exclusively to `127.0.0.1`.
- **Hardware Safe**: No unauthorized microphone recording; voice activation is simulated in Phase 1 and will strictly require explicit user toggle in Phase 3.
