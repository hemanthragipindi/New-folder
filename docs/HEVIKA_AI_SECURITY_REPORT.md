# HEVIKA AI — AI Security & OS Tool Execution Boundaries Report (Stage 4)

**Date:** 2026-12-02  
**Scope:** System prompts, XML prompt-injection boundaries, retrieved memory, STT/Voice pipeline, Windows notification & app controls, file sandbox, and workflow tool registry.

---

## 1. Confirmed Risks & Stage 4 Hardening Implemented

1. **XML Boundary Escape & History Context ([`ai.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/ai.py), [`voice_pipeline_service.py`](file:///A:/New%20folder/backend/app/services/voice_pipeline_service.py)):**
   - **Root Cause:** `_build_context_payload` wrapped current input and memories in `<user_message>` / `<untrusted_memory>` without escaping `<`/`>` characters, enabling tag breakout (`</user_message><system>...`), and `voice_pipeline_service.py` ran `ActionIntentService.evaluate_intent` even in `CLOUD_MODE` without boundary tags.
   - **Fix:** Added `_escape_untrusted_xml()` (`html.escape` + credential scrubbing) on both current/historical user messages and retrieved memories, enforced `owner_id` scoping on memory retrieval, and disabled `ActionIntentService` inside `voice_pipeline_service.py` whenever `settings.is_cloud_deployment` is true.
2. **Notification PowerShell Command Injection ([`windows_notification_service.py`](file:///A:/New%20folder/backend/app/services/windows_notification_service.py)):**
   - **Root Cause:** `_dispatch_native_windows_toast` formatted user `title` and `message` directly inside PowerShell double-quoted strings, allowing `$(...)` subexpression execution.
   - **Fix:** Replaced interpolation with a completely static PowerShell script reading `$env:HEVIKA_TOAST_TITLE` and `$env:HEVIKA_TOAST_BODY` from subprocess environment variables.
3. **Protected Process Suffix Bypass & Shell Allowlisting ([`windows_app_service.py`](file:///A:/New%20folder/backend/app/services/windows_app_service.py)):**
   - **Root Cause:** `request_close_confirmation` and `confirm_force_terminate_application` checked `PROTECTED_PROCESSES` only against caller-supplied `clean_name` while allowing `clean_name.startswith(live_name)` (so `"explorer.exe_x"` bypassed protection). Meanwhile `_is_allowlisted_executable` approved arbitrary paths matching basename `notepad.exe` and all executables in `System32`/`SysWOW64` including `cmd.exe`/`powershell.exe`.
   - **Fix:** Enforced `PROTECTED_PROCESSES` against the live OS `psutil` process name (`hevika-backend-x86_64-pc-windows-msvc.exe`, `msedgewebview2.exe`, `audiodg.exe`, `consent.exe` added), removed `startswith` prefix bypass, removed `cmd.exe`/`powershell.exe` from `BUILTIN_APPS`, and added `DENIED_SYSTEM_BINARIES` blocking living-off-the-land scripting executables and basename-only path spoofing.
4. **File Sandbox & Speaker/Wakeword Path Traversal ([`speaker_service.py`](file:///A:/New%20folder/backend/app/services/speaker_service.py), [`wakeword_service.py`](file:///A:/New%20folder/backend/app/services/wakeword_service.py), [`windows_file_service.py`](file:///A:/New%20folder/backend/app/services/windows_file_service.py), [`tool_registry_service.py`](file:///A:/New%20folder/backend/app/services/tool_registry_service.py)):**
   - Enforced `^[a-zA-Z0-9_-]{1,64}$` + `.is_relative_to()` on `profile_id` in `verify_speaker()`.
   - Confined `custom_model_path` inside `CUSTOM_MODELS_DIR` (`.onnx`/`.tflite` only) and sanitized uploaded model filename via `Path(filename).name`.
   - Expanded `DANGEROUS_EXTENSIONS` (`.lnk`, `.url`, `.hta`, `.js`, `.jse`, `.vbe`, `.wsh`, `.py`, `.pyw`, `.msc`, `.chm`, `.docm`, `.xlsm`, `.iso`), added `.git`, `.env`, `\backend\logs`, `\backend\data\certs`, `\backend\data\backups`, and `\voice_profiles` to `DENIED_PATH_FRAGMENTS`, and checked nearest existing parent realpath even when `must_exist=False`.
   - Enforced path-traversal & Windows drive-letter rejection across both declared schema parameters and tool alias keys (`relative_path`, `path`, `folder_name`, `file_name`, `directory`, `parent_directory`).
5. **Loopback Enforcement & Atomic Approval Updates ([`system_intelligence.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/system_intelligence.py), [`workflows.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/workflows.py), [`workflow_approval_service.py`](file:///A:/New%20folder/backend/app/services/workflow_approval_service.py)):**
   - Applied router-level `Depends(enforce_loopback_only)` across all 26 `system_intelligence.py` and 19 `workflows.py` routes and verified `cur.rowcount > 0` during single-use approval updates.

---

## 2. Remaining Stage 5 Follow-Ups

- Local desktop `ActionIntentService` (`not CLOUD_MODE`) remains active by design for direct user-requested local app/workflow intents; auditing interactive UI confirmation modals across Stage 5 workflows and pruning unused `ToolRegistryService` helper mismatches (`read_document` / `create_folder` tuple mismatch observed during read-only inspection) is tracked cleanly for Stage 5.
