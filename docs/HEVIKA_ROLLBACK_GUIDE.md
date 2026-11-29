# HEVIKA AI — Production Rollback & Disaster Recovery Guide

## 1. Scope & Objective

This guide outlines clear, repeatable, and non-destructive rollback procedures for every tier of the HEVIKA AI production ecosystem in the event of an outage, deployment defect, or configuration error.

---

## 2. Emergency Escalation Matrix

| Component | Failure Trigger | Primary Action | Rollback Time |
|---|---|---|---|
| **Render Backend** | High 5xx error rate, crash loop, bad code deploy | Rollback to Previous Deploy in Render Dashboard | < 60 seconds |
| **Neon PostgreSQL** | Schema defect, bad data mutation | Point-in-Time Recovery (PITR) or branch restore | < 3 minutes |
| **Cloud AI (Groq)** | Groq outage, HTTP 429 rate limit | Automatic failover to `openai/gpt-oss-20b` or local Ollama | Instant / 0s |
| **Cloudflare DNS** | Bad DNS target, SSL handshake failure | Revert CNAME to previous host or pause Cloudflare proxy | < 2 minutes |
| **Frontend Web** | Broken JS bundle, blank screen | Render Rollback or local dist cache re-deploy | < 60 seconds |
| **Windows Desktop** | Disconnected cloud backend | Fallback automatically to local offline mode (`127.0.0.1`) | Automatic / 0s |

---

## 3. Tier 1: Render Deployment Rollback

### Procedure:
1. Log into **Render Dashboard** → Select **`hevika-backend`** (or `hevika-frontend`).
2. Navigate to the **Events** or **Deploys** tab.
3. Locate the last known good deployment (marked with green checkmark).
4. Click the three dots `...` next to that deployment and select **Rollback to this deploy**.
5. Render immediately stops the failed container and routes ingress traffic to the previous revision.

---

## 4. Tier 2: Neon PostgreSQL Database Rollback

### Method A: Point-in-Time Recovery (PITR)
Neon automatically records changes via Write-Ahead Logging (WAL) and allows restoring the database to any millisecond within the retention window.

1. Go to **Neon Console** → Select your Project (`hevika`).
2. Go to **Branches** → Click **New Branch**.
3. Under **Branch from**, select **Point in time**.
4. Choose the exact timestamp (e.g., 5 minutes before the failed migration or deploy).
5. Name the branch `hevika-rollback-recovery`.
6. Update `DATABASE_URL` in Render to point to the recovered branch connection string.

### Method B: Local Backup Restoration (Desktop Mode)
If running in desktop SQLite mode:
```powershell
& "A:\New folder\backend\.venv\Scripts\python.exe" -c "
from pathlib import Path
from app.db.database import restore_database_backup
backup_dir = Path('A:/New folder/backend/data/backups')
latest_backup = sorted(backup_dir.glob('hevika_backup_*.db'))[-1]
restore_database_backup(latest_backup)
print('Restored to:', latest_backup)
"
```

---

## 5. Tier 3: Cloud AI & Groq Rate Limit Recovery

The backend includes automated zero-downtime failover:
1. If `openai/gpt-oss-120b` experiences rate-limiting (HTTP 429) or transient outage (HTTP 500/503), `GroqService` immediately falls back to `openai/gpt-oss-20b`.
2. If the entire Groq Cloud API is unavailable:
   - In desktop/hybrid mode, requests automatically route to local Ollama (`llama3.2:latest`) on `http://127.0.0.1:11434`.
   - The user is notified gracefully without a generic crash.

To manually switch models in Render without redeploying code:
- Set `GROQ_MODEL=openai/gpt-oss-20b` in Render Environment settings and click **Save Changes**.

---

## 6. Tier 4: Cloudflare DNS Rollback

If DNS routing needs to be paused or redirected:

1. Log into **Cloudflare Dashboard** → Select `hevikafunds.in` → **DNS**.
2. **Temporary Emergency Bypass**:
   - Change Proxy Status from **Proxied (Orange Cloud)** to **DNS Only (Grey Cloud)** to bypass Cloudflare edge caching and test direct origin connectivity.
3. **Reverting to Maintenance Page**:
   - If backend is undergoing maintenance, update the `@` root and `www` CNAME to point to a maintenance page, or enable a Cloudflare Worker maintenance banner.
4. **Preserving Email**:
   - Never alter or touch MX, SPF (`v=spf1`), or DKIM records during rollback operations.

---

## 7. Tier 5: Desktop & Mobile Client Resilience

Both clients are designed with offline-first and graceful disconnection architecture:

- **Windows Client**:
  - If `https://api.hevikafunds.in` is unreachable due to network disconnect, the client automatically switches to `http://127.0.0.1:8000`.
  - Local desktop controls, file triage, system telemetry, and offline workflows remain 100% operational.
- **Android Companion**:
  - Actions performed while offline are queued in `offlineQueue` (encrypted in hardware-backed Keystore).
  - When connection to `https://api.hevikafunds.in` is restored, the mobile app automatically drains the delta queue and synchronizes changes without data loss.
