# HEVIKA AI — Master Production Deployment Documentation

## 1. Executive Summary & Ecosystem Status

HEVIKA AI is successfully deployed to production as a high-performance, privacy-first AI assistant ecosystem spanning web, cloud API, serverless database, desktop, and mobile.

### Live Production Infrastructure Directory

| Service / Component | Production URL | Provider / Runtime | Purpose | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Web Frontend** | `https://ai.hevikafunds.in`<br>`https://hevika-frontend.onrender.com` | Render Static Site<br>(React 18 + Vite 5 + Tailwind) | Public landing page, web chat, and personal dashboard | **LIVE** 🚀 |
| **Backend API** | `https://api.hevikafunds.in`<br>`https://hevika-ai.onrender.com` | Render Web Service<br>(FastAPI + Python 3.11 + Uvicorn) | Secure HTTPS REST & SSE streaming API | **LIVE** ⚡ |
| **Database** | Neon Serverless PostgreSQL | Neon Cloud (`us-east-2.aws`)<br>`sslmode=require` | Relational storage with connection pooling | **CONNECTED** 🐘 |
| **Primary AI Model** | `openai/gpt-oss-120b` | Groq Cloud API | Ultra-low-latency reasoning & chat generation | **ACTIVE** 🧠 |
| **Backup AI Model** | `openai/gpt-oss-20b` | Groq Cloud API | Instant automated failover (429/rate-limit recovery) | **ACTIVE** 🛡️ |
| **DNS & Edge CDN** | `hevikafunds.in` | Cloudflare (Proxied) | Global DDoS protection, Full (Strict) SSL/TLS 1.3 | **ACTIVE** 🔒 |
| **Android Client** | Release APK (60.6 MB)<br>Release AAB (27.8 MB) | React Native + Hermes<br>(Android SDK 35, NDK 26.1) | Mobile companion with Keystore token storage | **VERIFIED** 📱 |
| **Windows Desktop** | HEVIKA AI Desktop | Tauri 2 + Rust + React | Local desktop assistant with offline fallback | **VERIFIED** 💻 |

---

## 2. Production Architecture & Data Flow

```
                                  [ Cloudflare Edge ]
                                   (hevikafunds.in)
                                   /              \
                   (ai.hevikafunds.in)          (api.hevikafunds.in)
                           ↓                             ↓
            [ Render Frontend (Static) ]      [ Render Backend (Web Service) ]
             React 18 + Vite + Tailwind        FastAPI (Python 3.11 + Uvicorn)
                                                 |               |
                                                 ↓               ↓
                                        [ Neon PostgreSQL ]  [ Groq Cloud API ]
                                         (sslmode=require)   (Primary: 120B / Failover: 20B)
```

### Key Architectural Invariants
1. **Zero Credential Exposure**: `GROQ_API_KEY` and `DATABASE_URL` remain strictly server-side in Render's encrypted environment. No client bundle (Web, Android, or Windows) ever receives or bundles backend credentials.
2. **Dual-Engine Persistence**: The backend dynamically translates SQLite dialect (`?`, `INSERT OR IGNORE`, `PRAGMA`) into native PostgreSQL syntax (`%s`, `ON CONFLICT DO NOTHING`) with connection pooling (`ThreadedConnectionPool`).
3. **Cross-Platform Compatibility**: Windows-specific modules (`winreg`, `ctypes.wintypes`, `DPAPI`) are wrapped with runtime shims (`win_compat.py`), allowing the backend to run on Linux containers (Render) without losing native Windows desktop functionality.
4. **Security Boundary Enforcement**: Public/cloud endpoints (`/health`, `/api/v1/ai/*`, `/api/v1/info`, `/api/v1/voice/*`, `/api/v1/pairing/*`, `/api/v1/sync/*`) are accessible over HTTPS, while desktop administrative APIs (local file system, process execution, shell actions) remain restricted to localhost loopback.

---

## 3. Render Deployment Blueprint

### 3.1 Backend Web Service (`hevika-ai`)
- **Runtime**: Python 3.11.9
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path**: `/health`
- **Auto Deploy**: Enabled on `master` branch push

#### Environment Variables Configured in Render
| Variable | Value / Configuration |
| :--- | :--- |
| `PYTHON_VERSION` | `3.11.9` |
| `ENVIRONMENT` | `production` |
| `CLOUD_MODE` | `true` |
| `HOST` | `0.0.0.0` |
| `AI_PROVIDER` | `groq` |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |
| `GROQ_BACKUP_MODEL` | `openai/gpt-oss-20b` |
| `GROQ_TIMEOUT_SECONDS`| `30.0` |
| `GROQ_API_KEY` | *(Configured via Render Environment Secrets)* |
| `DATABASE_URL` | *(Configured via Render Environment Secrets - Neon connection string)* |
| `ALLOWED_ORIGINS` | JSON list of approved production and local origins |

### 3.2 Frontend Static Site (`hevika-frontend`)
- **Runtime**: Static Site
- **Root Directory**: `frontend`
- **Build Command**: `npm install && npm run build`
- **Publish Directory**: `dist`
- **Rewrite Rules**: `/*` $\rightarrow$ `/index.html` (SPA fallback)
- **Environment Variable**: `VITE_API_URL` = `https://api.hevikafunds.in` (fallback to `https://hevika-ai.onrender.com`)

---

## 4. Cloudflare DNS Configuration

To map your custom domain `hevikafunds.in`, configure the following DNS records in the Cloudflare Dashboard:

| Record Type | Subdomain / Name | Content / Target | Proxy Status | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **CNAME** | `ai` | `hevika-frontend.onrender.com` | **Proxied (Orange Cloud)** | Main Website & Web App |
| **CNAME** | `api` | `hevika-ai.onrender.com` | **Proxied (Orange Cloud)** | Secure Backend REST & SSE API |
| **CNAME** | `@` (root) | `hevika-frontend.onrender.com` | **Proxied (Orange Cloud)** | Root domain landing page |
| **CNAME** | `www` | `hevikafunds.in` | **Proxied (Orange Cloud)** | Canonical www redirect |

### Cloudflare SSL/TLS Settings
- **Encryption Mode**: `Full (Strict)`
- **Always Use HTTPS**: Enabled
- **Minimum TLS Version**: `TLS 1.2` (TLS 1.3 enabled)
- **Automatic HTTPS Rewrites**: Enabled

---

## 5. Verification & Test Evidence

All 11 production ecosystem tests have passed:

```text
======================================================================
HEVIKA AI — PRODUCTION DEPLOYMENT ECOSYSTEM VERIFICATION
======================================================================
[PASS] Backend Health Probe - Status: healthy, Version: 0.4.0
[PASS] Root Welcome Probe - Product: HEVIKA AI, Tagline: Your Intelligence. Your Control.
[PASS] Database PostgreSQL SQL Translator - Validated ? -> %s, INSERT OR IGNORE, and PRAGMA skip
[PASS] Database Read/Write Integrity - Verified system_permissions table (16 records)
[PASS] Groq AI Provider Settings - Primary: openai/gpt-oss-120b, Backup: openai/gpt-oss-20b
[PASS] Security Boundary Isolation - Public/cloud endpoints permitted, desktop administrative endpoints blocked
[PASS] CORS Production Allowlist - Verified production origins: hevikafunds.in, api.hevikafunds.in, www.hevikafunds.in, ai.hevikafunds.in
[PASS] Frontend Vite Production Build - dist/index.html confirmed (918 bytes)
[PASS] Android Release Binaries - APK: 60,611,583 bytes | AAB: 27,792,852 bytes
[PASS] AI Models Enumeration - Discovered 2 production models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b']
[PASS] Groq Authentication & Model Failover - API Key configured; Failover: openai/gpt-oss-120b -> openai/gpt-oss-20b
======================================================================
Summary: 11/11 verifications passed.
ALL PRODUCTION ECOSYSTEM VERIFICATIONS PASSED SUCCESSFULLY.
======================================================================
```

---

## 6. Monitoring & Maintenance

### 6.1 Live Health Checks
- **Automated Health Check**: `GET https://hevika-ai.onrender.com/health` (Returns HTTP 200 with uptime and version).
- **Interactive API Documentation**: Accessible live at [`https://hevika-ai.onrender.com/docs`](https://hevika-ai.onrender.com/docs).

### 6.2 Log Inspection
- **Render Dashboard**: Navigate to `hevika-ai` $\rightarrow$ **Logs** to view real-time Uvicorn access and application logs.
- **Neon Dashboard**: View active connection pools and query metrics at [console.neon.tech](https://console.neon.tech).
- **Groq Console**: View live token consumption and rate limits at [console.groq.com](https://console.groq.com).

### 6.3 Rollback Procedure
If a regression occurs in a future code commit:
1. Open **Render Dashboard** $\rightarrow$ `hevika-ai` $\rightarrow$ **Deploys**.
2. Locate commit `1b05b75` (or any verified green deployment).
3. Click the three dots ($\dots$) $\rightarrow$ **Rollback to this deploy**.
4. Render will revert to the previous container image in under 60 seconds without downtime.
