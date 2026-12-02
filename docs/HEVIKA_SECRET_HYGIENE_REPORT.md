# HEVIKA AI — Stage 4 Secret & Logging Hygiene Report (`H-029`)

**Date:** 2026-12-02  
**Primary Issue:** `H-029`  
**Audit Scope:** Git tracking (`git ls-files`), `.gitignore`, `.env*`, logging handlers, error handlers, build specs (`hevika-backend.spec`, `tauri.conf.json`), frontend/mobile logs, and local cert/vault files.

---

## 1. Confirmed Findings (`H-029`)

1. **Runtime Log & TS Incremental Cache Tracked in Git (`backend/logs/hevika.log`, `frontend/tsconfig.tsbuildinfo`):**
   - `git ls-files` confirmed 348 tracked files including `backend/logs/hevika.log` (4,152 lines in `HEAD`, modified locally) and `frontend/tsconfig.tsbuildinfo`, despite `.gitignore:83-85` and `:94` ignoring `*.log`, `backend/logs/`, and `*.tsbuildinfo`.
   - `backend/logs/hevika.log` contains stack traces, local paths, test device IDs, synthetic internal emails, and HTTP client logs (no live `gsk_` keys or `postgres://` passwords were found in `HEAD`).
   - `.gitignore` and `Analysis-00.toc` confirmed **zero** `.env`, `.pfx`, `.jks`, `.keystore`, `.pem`, `.key`, or `.db` files are tracked in Git or packaged inside `hevika-backend.exe`.
2. **Unbounded File Logging Without Rotation, Redaction, or CRLF Protection (`backend/app/core/logging.py`):**
   - Used unbounded `logging.FileHandler`, lacked secret/token redaction or `\r`/`\n` injection escaping, and attached duplicate file handlers if `setup_logging()` ran more than once.
3. **Plaintext Pairing PIN Logging (`backend/app/services/device_pairing_service.py:102`):**
   - Logged live 6-digit pairing PIN (`session_code`) directly into `hevika.log`.
4. **Raw Validation Input Reflection in 422 Errors (`backend/app/core/errors.py:93,101`):**
   - Logged and returned raw Pydantic `exc.errors()`, which includes `"input"` containing rejected plaintext passwords or tokens.
5. **Plaintext Non-Windows Vault Fallback (`backend/app/services/productivity_integrations_service.py:42,75`):**
   - `_encrypt_with_dpapi` / `_decrypt_with_dpapi` silently read/wrote raw UTF-8 credential bytes whenever `not IS_WINDOWS`.
6. **Unhandled Raw Error Logging in Mobile (`mobile/index.ts`, `WorkflowsScreen.tsx`):**
   - Logged/alerted raw exception objects instead of `mobileApi.sanitizeErrorMessage(...)`.

---

## 2. Exact Fixes Implemented

- **[`backend/app/core/logging.py`](file:///A:/New%20folder/backend/app/core/logging.py):** Implemented `redact_sensitive_text()` and `RedactingFilter` (redacts `Bearer`, `hevika_usr_`, `hvk_dev_`, `gsk_`, `ghp_`, `AKIA`, JWTs, PostgreSQL DSN passwords, header/body secrets, and pairing PINs; escapes `\r`/`\n`), switched to `RotatingFileHandler` (`maxBytes=5 MB`, `backupCount=3`), prevented duplicate handlers, and silenced `httpx` INFO chatter.
- **[`backend/app/core/errors.py`](file:///A:/New%20folder/backend/app/core/errors.py):** Added `_sanitize_validation_errors()` stripping `"input"` keys from 422 error responses and logs, and passed domain/HTTP/unhandled exception strings through `redact_sensitive_text()`.
- **[`backend/app/services/device_pairing_service.py`](file:///A:/New%20folder/backend/app/services/device_pairing_service.py):** Removed `session_code` PIN from the startup log entry.
- **[`backend/app/services/productivity_integrations_service.py`](file:///A:/New%20folder/backend/app/services/productivity_integrations_service.py):** Refused plaintext fallback (`_encrypt_with_dpapi`/`_decrypt_with_dpapi` return `None` when `not IS_WINDOWS`), enabled `CRYPTPROTECT_UI_FORBIDDEN` (`0x1`), typed `LocalFree`, and constrained `service_id` via `^[a-z0-9_-]{2,32}$`.
- **[`mobile/android/.gitignore`](file:///A:/New%20folder/mobile/android/.gitignore):** Added `*.keystore`, `*.jks`, `*.pem`, `*.p12`, `.env`, and `.env.*` exclusions alongside root `.gitignore`.
- **[`backend/tests/conftest.py`](file:///A:/New%20folder/backend/tests/conftest.py):** Redirected pytest `LOG_FILE_PATH` into temp storage so test runs never dirty `backend/logs/hevika.log`.

---

## 3. Verification & Pending Operational Cleanup

- Verified via [`test_secret_and_crlf_log_redaction_and_422_input_scrubbing`](file:///A:/New%20folder/backend/tests/test_stage4_security.py#L46), [`test_validation_error_does_not_reflect_secret_input`](file:///A:/New%20folder/backend/tests/test_stage4_security.py#L64), and [`test_non_windows_dpapi_fails_closed_without_plaintext_fallback`](file:///A:/New%20folder/backend/tests/test_stage4_security.py#L337) (**all passed**).
- **Pending Stage 11 Git Cleanup (outside sandbox):** Running `git rm --cached` was denied inside the sandbox (`.git/index.lock` permission denied); in Stage 11, run:
  `git rm --cached backend/logs/hevika.log frontend/tsconfig.tsbuildinfo` before committing so `.gitignore` takes effect without deleting local files or altering Git history.
