# HEVIKA AI — Production Deployment Guide

## 1. Architectural Overview

HEVIKA AI is deployed as a resilient, secure, hybrid cloud-and-edge ecosystem:

- **Frontend / Landing Page**: React 18 + Vite 5 + Tailwind CSS (Hosted on Render as a Static Site or Cloudflare Pages, mapped to `hevikafunds.in` and `www.hevikafunds.in`).
- **Backend API**: FastAPI (Python 3.11+ ASGI Web Service on Render, mapped to `api.hevikafunds.in`).
- **Database**: Neon Serverless PostgreSQL with connection pooling (`ThreadedConnectionPool`, `minconn=1`, `maxconn=10`, `sslmode=require`).
- **AI Intelligence Provider**: Groq Cloud API (`openai/gpt-oss-120b` as primary model; `openai/gpt-oss-20b` as zero-cost, high-throughput automated fallback).
- **DNS & Edge Security**: Cloudflare with Full (Strict) TLS 1.3 encryption, DDoS mitigation, and HTTP-to-HTTPS automatic redirects.
- **Windows Client**: HEVIKA AI Tauri Desktop App with local loopback and cloud HTTPS connectivity.
- **Android Client**: React Native companion application with hardware-backed Keystore token storage and TLS validation.

```
                           [ Cloudflare Edge ]
                            (hevikafunds.in)
                           /                \
                          /                  \
             (Web Traffic)                    (API Traffic)
                  ↓                                 ↓
      [ Render Frontend (Static) ]       [ Render Backend (FastAPI) ]
           React 18 + Vite                     Python 3.11 + Uvicorn
                                                    |            |
                                                    ↓            ↓
                                            [ Neon PostgreSQL ] [ Groq AI Cloud ]
                                            (sslmode=require)   (Primary: 120B / Backup: 20B)
```

---

## 2. Prerequisites & Credentials

Before deploying, ensure you have the following credentials ready:
1. **GitHub**: Repository access with `render.yaml` checked into the default branch (`main`).
2. **Render**: Account on [render.com](https://render.com).
3. **Neon**: Free-tier or standard project on [neon.tech](https://neon.tech).
4. **Groq**: Free-tier API key from [console.groq.com](https://console.groq.com) (`gsk_...`).
5. **Cloudflare**: DNS management for `hevikafunds.in`.

---

## 3. Step-by-Step Render Deployment

### Step 3.1: Connect Repository via Render Blueprint
1. Log into your **Render Dashboard**.
2. Click **New +** → **Blueprint**.
3. Select your GitHub repository (`HEVIKA AI`).
4. Render will parse [`render.yaml`](file:///A:/New%20folder/render.yaml) from the repository root.
5. It will automatically detect two services:
   - **`hevika-backend`** (Web Service, Python runtime)
   - **`hevika-frontend`** (Static Site, Node/Vite build)

### Step 3.2: Configure Secure Environment Variables in Render Dashboard
In the Render dashboard, configure the following secrets (marked `sync: false` in `render.yaml` to prevent secret leakage):
- **`GROQ_API_KEY`**: Paste your Groq API key (`gsk_...`).
- **`DATABASE_URL`**: Paste your Neon PostgreSQL connection string:
  ```
  postgresql://<username>:<password>@<ep-pooler-id>.us-east-2.aws.neon.tech/<dbname>?sslmode=require
  ```
  *(Important: Use Neon's Pooled connection string to ensure multi-threaded concurrency).*

### Step 3.3: Manual Deployment Verification
Render will trigger the initial build:
- **Backend Build**: Installs dependencies via `pip install -r requirements.txt`. Starts with `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2`.
- **Health Check Probe**: Probes `GET /health` until HTTP 200 is confirmed.
- **Frontend Build**: Runs `npm install && npm run build`, publishing `dist/` with SPA rewrites.

---

## 4. Neon PostgreSQL Integration & Migration

1. **Dual-Engine Architecture**:
   - When running on Windows Desktop without cloud credentials, HEVIKA uses local SQLite (`data/hevika.db`).
   - When deployed to Render (`DATABASE_URL` is set), HEVIKA activates `PostgresConnectionAdapter` with `ThreadedConnectionPool`.
2. **SSL Mode**:
   - Connection strings automatically enforce `sslmode=require`. Plaintext connections are rejected.
3. **Automated Schema Initialization**:
   - On initial container startup, `_init_postgres_db()` executes idempotent DDL statements (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`) for all 23 relational tables.
   - Seed data uses `ON CONFLICT DO NOTHING`, guaranteeing zero data corruption or overwrite.

---

## 5. Security Architecture & Boundary Isolation

1. **Credential Isolation**:
   - `GROQ_API_KEY` and `DATABASE_URL` reside solely in backend memory on Render.
   - Frontend and mobile bundles only communicate with `https://api.hevikafunds.in` via authenticated sessions.
2. **Administrative Isolation (HVK-SEC-004)**:
   - Desktop-only operations (local file modifications, Windows process termination, native command execution) are restricted to local loopback callers (`127.0.0.1`).
   - Remote callers on the cloud API can access health checks, AI chat, mobile pairing, and synchronized tasks/memories, but are blocked with `HTTP 403 Forbidden` if attempting desktop execution.

---

## 6. Post-Deployment Verification Checklist

- [ ] `GET https://api.hevikafunds.in/health` returns `{"status":"healthy","version":"0.4.0",...}`
- [ ] `GET https://api.hevikafunds.in/api/v1/ai/models` lists `openai/gpt-oss-120b` and `openai/gpt-oss-20b`
- [ ] `POST https://api.hevikafunds.in/api/v1/ai/chat` responds via Groq Cloud in < 1.5s
- [ ] `GET https://hevikafunds.in/` renders the React landing page over HTTPS
- [ ] Windows client connects to cloud backend with local fallback intact
- [ ] Android client connects over HTTPS with Bearer token authentication
