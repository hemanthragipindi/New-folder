# HEVIKA AI — Production Environment Variables Reference

This document provides a strict, exhaustive inventory of all environment variables used across the HEVIKA AI production ecosystem.

---

## 1. Classification & Security Rules

| Classification | Definition | Exposure Policy |
|---|---|---|
| **SECRET** | Credentials granting read/write database access or third-party paid/metered API credits. | **Strictly Server-Side.** Never include in Git, Docker images, client bundles, or chat logs. |
| **RESTRICTED** | Operational configuration flags (hosts, timeouts, ports). | Server-side only; injected via Render environment dashboard. |
| **PUBLIC** | Client-facing URLs and build parameters. | Safe for frontend build artifacts (`dist/`) and public DNS. |

> [!CAUTION]
> Under no circumstances should `GROQ_API_KEY` or `DATABASE_URL` be placed in `frontend/.env`, embedded in React Vite build bundles, or committed to Git.

---

## 2. Backend Environment Variables (Render Web Service)

These variables must be set in the **Render Dashboard → Service: `hevika-backend` → Environment**.

| Variable | Class | Default / Example Value | Description |
|---|---|---|---|
| `GROQ_API_KEY` | **SECRET** | `gsk_...` | Groq Cloud API authorization token. Enables low-latency cloud LLM inference. |
| `DATABASE_URL` | **SECRET** | `postgresql://user:pass@ep-xyz.us-east-2.aws.neon.tech/hevika?sslmode=require` | Connection string for Neon Serverless PostgreSQL. Requires `sslmode=require`. |
| `AI_PROVIDER` | RESTRICTED | `groq` | Directs AI inference routing (`groq` for cloud, `ollama` for desktop local). |
| `GROQ_MODEL` | RESTRICTED | `openai/gpt-oss-120b` | Primary high-intelligence AI model hosted on Groq Cloud. |
| `GROQ_BACKUP_MODEL`| RESTRICTED | `openai/gpt-oss-20b` | Fallback model automatically engaged on HTTP 429 rate limits or timeouts. |
| `GROQ_TIMEOUT_SECONDS`| RESTRICTED | `30.0` | Client timeout before triggering automatic fallback to backup model. |
| `ENVIRONMENT` | RESTRICTED | `production` | Deployment mode flag. Enables strict security boundary isolation. |
| `DEBUG` | RESTRICTED | `false` | Disables interactive `/docs` and debug telemetry in production. |
| `CLOUD_MODE` | RESTRICTED | `true` | Permits remote HTTPS callers on AI, pairing, and sync endpoints while locking desktop OS execution. |
| `HOST` | RESTRICTED | `0.0.0.0` | Bind host address for Uvicorn server inside the container. |
| `PORT` | RESTRICTED | `10000` (Assigned by Render `$PORT`) | Port on which the FastAPI application listens. |
| `ALLOWED_ORIGINS` | RESTRICTED | `["https://hevikafunds.in","https://www.hevikafunds.in","https://api.hevikafunds.in","https://hevika-frontend.onrender.com","https://hevika-backend.onrender.com","http://localhost:5173","tauri://localhost"]` | CORS allowlist for authorized web origins. |
| `LOG_LEVEL` | RESTRICTED | `INFO` | Structured logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |
| `MAX_REQUEST_BODY_SIZE_BYTES` | RESTRICTED | `10485760` (10 MB) | Maximum permitted request body size to guard against DoS payload flooding. |

---

## 3. Frontend Environment Variables (Render Static Site / Web)

These variables are consumed at build time by Vite (`npm run build`).

| Variable | Class | Production Value | Description |
|---|---|---|---|
| `VITE_API_URL` | **PUBLIC** | `https://api.hevikafunds.in` | Base HTTPS URL of the production FastAPI backend. |

---

## 4. Mobile Companion Environment Variables (Android React Native)

Configured in `mobile/src/services/storage.ts`:

| Configuration | Class | Production Value | Description |
|---|---|---|---|
| `PRODUCTION_SERVER_URL` | **PUBLIC** | `https://api.hevikafunds.in` | Default HTTPS backend endpoint for mobile synchronization. |
| `LOCAL_EMULATOR_URL` | **PUBLIC** | `http://10.0.2.2:8000` | Loopback address for development testing inside Android Studio emulator. |

---

## 5. Security Validation Commands

Run the following local test to verify environment isolation before pushing:

```powershell
# Verify no secret leakage in tracked files
git grep -i "gsk_"
git grep -i "neon.tech"

# Verify environment file resolution
& "A:\New folder\backend\.venv\Scripts\python.exe" -c "from app.config import get_settings; s = get_settings(); print('AI Provider:', s.AI_PROVIDER, '| Model:', s.GROQ_MODEL)"
```
