# HEVIKA AI — API, CORS, Rate Limiting & Network Security Report (Stage 4)

**Date:** 2026-12-02  
**Scope:** CORS policies, local vs. cloud separation, HTTP security headers, payload DoS limits, rate limiting, Swagger exposure, SSRF, open redirects, Desktop Tauri CSP/IPC/Updater, and Android transport config.

---

## 1. CORS & Local vs. Cloud Policy Separation (Stage 2 Legacy Failure Resolved)

- **Root Cause Found:** `backend/app/config.py` mixed production origins (`https://ai.hevikafunds.in`, `https://hevika-ai.onrender.com`) directly into local default `ALLOWED_ORIGINS` (failing `test_13_csp_configuration_and_origin_safety` and `test_security_network_binding_and_cors`), while `backend/app/main.py` configured `allow_origin_regex` matching `|null)$` and wildcard `https://hevika([a-zA-Z0-9-]*)\.onrender\.com` with `allow_credentials=True` and `allow_methods=["*"]` / `allow_headers=["*"]`.
- **Fix Implemented:**
  - Restricted default `ALLOWED_ORIGINS` in [`config.py`](file:///A:/New%20folder/backend/app/config.py) strictly to loopback and Tauri origins (`http://localhost:*`, `http://127.0.0.1:*`, `tauri://localhost`, `https://tauri.localhost`, `http://tauri.localhost`) and moved cloud origins into `CLOUD_ALLOWED_ORIGINS` selected only by `effective_cors_origins()` when `is_cloud_deployment` is true.
  - Replaced `allow_origin_regex` in [`main.py`](file:///A:/New%20folder/backend/app/main.py) with exact `allow_origins=settings.effective_cors_origins()`, explicit HTTP methods, and explicit allowlisted headers (`Authorization`, `Content-Type`, `Accept`, `X-Requested-With`, `X-Admin-Secret`, `X-Hevika-Shutdown-Token`, `X-Device-Id`).
  - Removed `/api/v1/system/permissions`, `/api/v1/system/telemetry`, and `/api/v1/performance/` from `ALLOWED_CLOUD_PREFIXES` in [`security.py`](file:///A:/New%20folder/backend/app/core/security.py).

---

## 2. Middleware, Headers, Payload Limits & Rate Limiting

- **Production OpenAPI Docs Gating ([`main.py`](file:///A:/New%20folder/backend/app/main.py), [`security.py`](file:///A:/New%20folder/backend/app/core/security.py)):** Disabled `/docs`, `/redoc`, and remote `/openapi.json` whenever `settings.is_cloud_deployment` is true (keeping Swagger active only in local `DEBUG` mode).
- **Security Headers Middleware ([`main.py`](file:///A:/New%20folder/backend/app/main.py)):** Enforces `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=()`, `X-XSS-Protection: 0`, `Cache-Control: no-store` on non-SSE `/api/*`, and `Strict-Transport-Security` over HTTPS / Cloud Mode.
- **Chunked & Content-Length Body Size Enforcement ([`main.py`](file:///A:/New%20folder/backend/app/main.py)):** Rejects invalid non-integer `Content-Length` with HTTP `400` and streams chunked `POST`/`PUT`/`PATCH` request bodies incrementally, aborting with HTTP `413` above `10 MB` (`MAX_REQUEST_BODY_SIZE_BYTES`).
- **Rate Limiting ([`security.py`](file:///A:/New%20folder/backend/app/core/security.py), `ai.py`, `voice.py`, `updates.py`, `cross_device.py`):**
  - Added proxy-safe `get_client_ip(request)` (honoring `CF-Connecting-IP`/`X-Forwarded-For` only when `is_cloud_deployment` is true) and stale bucket pruning (`>1000` keys) in `RateLimiter`.
  - Added `chat_limiter` (`30/60s` on `/ai/chat*` and `/chat/stream`), `voice_limiter` (`30–45/60s` on STT/TTS/Interact), `admin_limiter` (`20/60s` on `/updates/admin/policies`), and `10/60s` device limit on `/pairing/rotate_token`.
  - Note: In-memory `RateLimiter` remains per-worker (`render.yaml` `--workers 2` splits quotas across 2 workers).

---

## 3. Windows Desktop & Android Network / Transport Hardening

- **Windows Desktop (`frontend/src-tauri/` & `frontend/src/`):**
  - `backend.rs`: Switched shutdown token to Windows `BCryptGenRandom` CSPRNG, removed loose `"new folder"`/`"backend"` substring heuristics on Python sidecar verification, and verified port 8000 responders via `is_hevika_backend_process` before reuse.
  - `lib.rs`: Enforced `verify_caller(&caller)?` on `check_backend_status`, `get_runtime_status`, and `get_app_version`.
  - `updater.rs`: Added `is_trusted_update_download_url()` HTTPS domain allowlist (`github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`, `ai.hevikafunds.in`, `hevika-ai.onrender.com`, `hevika-frontend.onrender.com`) and moved staging from `%TEMP%` to user-protected `%LOCALAPPDATA%\HEVIKA\updates`.
  - `tauri.conf.json`: Tightened CSP (`script-src 'self'`, removed `'unsafe-eval'`, added `object-src 'none'; base-uri 'self'; frame-ancestors 'none'`), set `allowDowngrades: false` and HTTPS `timestampUrl`.
  - `api.ts`, `UpdateGateOverlay.tsx`, `PortalPage.tsx`: Added `isSafeHttpsUrl()` check before external links and cleared `CLOUD_DEVICE_KEY` on logout.
- **Android Companion (`mobile/`):**
  - Removed `<certificates src="user" />` from [`network_security_config.xml`](file:///A:/New%20folder/mobile/android/app/src/main/res/xml/network_security_config.xml) so user-installed CAs cannot MitM release traffic.
  - Enforced `requireTls = true` on `authRegister` & `authLogin` in [`api_client.ts`](file:///A:/New%20folder/mobile/src/services/api_client.ts), validated `https://` before `Linking.openURL` in `UpdateGateView.tsx` & `SettingsScreen.tsx`, wiped cloud tokens on `'token_revoked'` in `storage.ts`, added [`data_extraction_rules.xml`](file:///A:/New%20folder/mobile/android/app/src/main/res/xml/data_extraction_rules.xml), pruned unused permissions from [`AndroidManifest.xml`](file:///A:/New%20folder/mobile/android/app/src/main/AndroidManifest.xml), and added `NODE_ENV="production"` in [`build_android_apk.ps1`](file:///A:/New%20folder/mobile/scripts/build_android_apk.ps1).
- **SSRF & Open Redirect Audit:** No outbound URL-fetching endpoints accept user-supplied URLs (`httpx` targets only `api.groq.com` and `OLLAMA_HOST`); zero `RedirectResponse` endpoints exist.
