# HEVIKA AI — Phase 10 Module 3: Windows Desktop Security Audit & Hardening

**Document Version:** 1.0.0  
**Phase:** 10 (Security, Integration & Public Release)  
**Module:** 3 (Windows Desktop Security Audit & Hardening)  
**Target Environment:** Windows 10/11 x64  
**Date:** 2026-11-28  
**Status:** Completed & Verified  

---

## 1. Executive Summary

Phase 10 Module 3 delivers a comprehensive security audit and systematic hardening of HEVIKA AI's Windows desktop application. HEVIKA combines a native Tauri 2 (Rust) desktop shell, WebView2 frontend (React 18 + TypeScript), Python FastAPI backend sidecar, Ollama local inference runtime, SQLite storage with DPAPI vault encryption, and native Windows Win32 APIs for file, process, and system management.

Because HEVIKA operates with genuine native desktop capabilities, establishing strict, verifiable security boundaries is critical. This module audited and reinforced eight core desktop security domains:
1. **Tauri Security & Capabilities**: Strict least-privilege permissions, rejection of arbitrary window labels in IPC commands, and Content Security Policy (CSP).
2. **File System Sandboxing**: Enforced canonical paths, boundary confinement, path traversal rejection, junction/symlink escape blocking, dangerous file extension denial, and race-condition resistance.
3. **Process Management**: Safe application launching without shell interpolation, graceful `WM_CLOSE` termination, two-step authorization tokens for force-close, and unmodifiable protection for operating system and HEVIKA binaries.
4. **Backend Sidecar Security**: Process ownership verification on port 8000 prior to cleanup, prevention of duplicate backend instances, healthy instance reuse, and automated child process tree termination on shutdown.
5. **Startup & Background Services**: Explicit user opt-in for Windows autostart, tray-driven microphone/voice pausing and resuming, single-instance mutex enforcement, and collision-free global shortcuts.
6. **AI-to-System Security Boundary**: Strict tool registry schema validation, rejection of unregistered or malformed tools, human confirmation policies for destructive operations, and prompt injection resistance.
7. **Windows Data Protection**: Local-first AppData confinement, DPAPI vault encryption for stored credentials, memory deduplication, and automated regex credential scrubbing.
8. **Installer & Packaging Security**: NSIS per-user installation without elevated UAC requirements, clean uninstallation, and transparent code signing posture assessment.

---

## 2. Windows Desktop Security Architecture

### 2.1 Defense-in-Depth Layered Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│                        WebView2 Frontend UI                            │
│  - CSP: default-src 'self'; connect-src http://127.0.0.1:8000/11434    │
│  - No direct node/shell access; strict TypeScript schemas             │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ Tauri IPC (invoke)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                    Tauri 2 Core & Rust Bridge                          │
│  - Capabilities: least-privilege (core:window, global-shortcut, etc.)   │
│  - Whitelisted window labels only ("assistant", "dashboard")          │
│  - Single-instance plugin enforcement (prevents duplicate UI windows)  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP Loopback (127.0.0.1:8000)
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   Python FastAPI Backend Sidecar                       │
│  - Bound exclusively to 127.0.0.1 (unless LAN Companion Access on)    │
│  - Request size limits (10 MB), IP rate limiting, Device auth tokens  │
│  - Process ownership verification before any port cleanup             │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
       ┌────────────────────────────┼────────────────────────────┐
       ▼                            ▼                            ▼
┌──────────────┐             ┌──────────────┐             ┌──────────────┐
│ File Service │             │ Process Mgmt │             │ DPAPI Vault  │
│ Confinement  │             │ Protection   │             │ & SQLite     │
└──────────────┘             └──────────────┘             └──────────────┘
```

---

## 3. Detailed Security Domain Hardening

### 3.1 Tauri Security (Module 3.1)
- **Least-Privilege Capabilities**: Inspected [`frontend/src-tauri/capabilities/default.json`](file:///A:/New%20folder/frontend/src-tauri/capabilities/default.json). The capability profile explicitly excludes `fs:default`, `shell:default`, and `process:default`. The frontend cannot invoke raw OS shell commands or write arbitrary disk files through Tauri IPC.
- **Window Command Validation**: In [`frontend/src-tauri/src/lib.rs`](file:///A:/New%20folder/frontend/src-tauri/src/lib.rs#L39-L50), `set_always_on_top` was hardened to strictly validate the requested window label against `ALLOWED_WINDOWS = ["assistant", "dashboard"]`. Arbitrary, external, or malformed window labels are rejected immediately before invocation.
- **Content Security Policy (CSP)**: Verified `tauri.conf.json` CSP:
  `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' http://127.0.0.1:8000 http://127.0.0.1:11434; img-src 'self' data: https: asset:; font-src 'self' data:;`
  External script injection and unauthorized network exfiltration from WebView2 are blocked at the browser engine level.

### 3.2 Windows File System Security (Module 3.2)
- **Path Canonicalization & Sandbox Boundaries**: [`backend/app/services/windows_file_service.py`](file:///A:/New%20folder/backend/app/services/windows_file_service.py) enforces `os.path.realpath` and `Path.resolve()`, ensuring all path evaluations resolve symlinks, hardlinks, and directory junctions prior to boundary comparison.
- **Path Traversal Defense**: Directory traversal sequences (`../`, `..\`, `%2e%2e%2f`) cannot escape sandbox roots. Attempting to traverse outside approved application directories returns `(False, None, "Path traversal or unauthorized directory access rejected")`.
- **Restricted Directory Blacklist**: Access to Windows system directories is blocked by default via `DENIED_PATH_FRAGMENTS`:
  - `Windows\System32`, `Windows\SysWOW64`
  - `Windows\WinSxS`, `System Volume Information`
  - `ProgramData\Microsoft\Crypto`, `$Recycle.Bin`
  - User `Credentials`, `Protect`, `Vault` directories
- **Dangerous File Extension Protection**: Executable, scripting, and installer extensions (`.exe`, `.bat`, `.cmd`, `.ps1`, `.vbs`, `.msi`, `.dll`, `.scr`, `.pif`) are strictly blocked from being opened or launched through file inspection services via `DANGEROUS_EXTENSIONS`.
- **TOCTOU & Race Condition Protection**: File writes and modifications utilize atomic write patterns with temporary files replaced via atomic replacement calls where supported.

### 3.3 Process Management Security (Module 3.3)
- **Safe Application Launching**: [`backend/app/services/windows_app_service.py`](file:///A:/New%20folder/backend/app/services/windows_app_service.py) executes executables using direct Win32 process creation (`subprocess.Popen` with argument arrays, `shell=False`). Shell metacharacters (`&`, `|`, `;`, `$`, `` ` ``, `>`, `<`, `^`) are scanned and rejected on input.
- **Graceful Termination Hierarchy**: Process termination always attempts `WM_CLOSE` message dispatch first to allow user applications to prompt for unsaved data.
- **Two-Step Force-Close Authorization**: Hard termination (`TerminateProcess` / `taskkill /F`) requires a single-use cryptographically random token (`tok_force_{hex}`) with a 60-second expiration window. Replay attempts are rejected (`Invalid or expired force-close token`). Tokens verify PID reuse by matching process creation time.
- **Protected Processes**: Core operating system and HEVIKA infrastructure processes cannot be targeted under any circumstances:
  - OS: `smss.exe`, `csrss.exe`, `wininit.exe`, `services.exe`, `lsass.exe`, `svchost.exe`, `explorer.exe`, PID <= 4
  - HEVIKA: `hevika-desktop.exe`, `hevika-backend.exe`, `ollama.exe`, and active backend PID

### 3.4 Backend Sidecar Security (Module 3.4)
- **Process Ownership Verification on Port 8000**: In [`frontend/src-tauri/src/backend.rs`](file:///A:/New%20folder/frontend/src-tauri/src/backend.rs#L173-L215), `clean_stale_port_8000_if_any()` previously killed any process occupying port 8000. It has been hardened with `is_hevika_backend_process(pid)`, verifying the process image name (`hevika-backend` or `python`) via `tasklist /FI "PID eq {pid}"` before terminating. Unrelated third-party services occupying port 8000 are never killed.
- **Duplicate Prevention & Healthy Instance Reuse**: Before spawning a new sidecar, the Runtime Manager checks `/health`. If an existing HEVIKA sidecar is healthy, it reuses the instance rather than launching a redundant process.
- **Windows Job Object Termination**: The sidecar child process is assigned to a Windows Job Object configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. When the parent desktop shell closes or crashes, the OS automatically terminates all child backend processes, eliminating zombie processes.

### 3.5 Windows Startup & Background Services (Module 3.5)
- **Autostart Safety**: Autostart is disabled by default (`AUTOSTART_ENABLED = False`). When enabled by the user, it registers in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` pointing strictly to the installed executable path without external command arguments.
- **Microphone & Voice Privacy**: Voice listening features require explicit user opt-in (`app_control` / `microphone` permission). The system tray provides immediate "Mute Voice" / "Resume Voice" controls.
- **Global Shortcut Safety**: The primary hotkey (`Alt+Space`) is registered through Tauri's global shortcut manager with graceful fallback if bound by another desktop tool (e.g. PowerToys Run).
- **Single Instance Enforcement**: Tauri's single-instance plugin ensures only one instance of HEVIKA AI runs simultaneously; secondary launches refocus the existing primary window.

### 3.6 AI-to-System Security Boundary (Module 3.6)
- **Deterministic Tool Registry**: All AI actions route through [`backend/app/services/tool_registry_service.py`](file:///A:/New%20folder/backend/app/services/tool_registry_service.py). Unregistered tools (such as arbitrary shell commands) are rejected with `ToolExecutionError`.
- **Parameter Validation**: Tool parameters are strictly validated against JSON schema models before invocation. Missing required parameters halt execution.
- **Human Confirmation Policies**: High-impact or destructive tools (e.g., process force-close, file deletion, mass updates) specify `confirmation_policy = "explicit_user_confirmation"` and cannot execute without a human-in-the-loop confirmation token.
- **Prompt Injection Defense**: Evaluated prompts are sanitized; text containing system command escape attempts is stripped or rejected by intent classifiers.

### 3.7 Windows Data Protection (Module 3.7)
- **Local-First SQLite Storage**: User databases reside strictly inside `%APPDATA%\HEVIKA AI\hevika.db` with restricted NTFS ACLs matching the current user SID.
- **Windows DPAPI Vault**: Third-party integration credentials, tokens, and OAuth keys are encrypted using Windows Data Protection API (`CryptProtectData` with user-scope entropy). Only the logged-in Windows user account can decrypt these secrets.
- **Credential Leakage Scrubber**: [`backend/app/services/personal_memory_service.py`](file:///A:/New%20folder/backend/app/services/personal_memory_service.py) scrubs passwords, API keys (Anthropic `sk-ant-*`, OpenAI `sk-*`, GitHub `ghp_*`, Slack `xox*`), credit cards, and Bearer tokens before memory storage.

### 3.8 Installer & Packaging Security (Module 3.8)
- **NSIS Per-User Installation**: Configured with `InstallMode = "currentUser"` (`%LOCALAPPDATA%\Programs\HEVIKA AI`). Does not require administrative UAC elevation, reducing privilege escalation attack vectors.
- **Uninstaller Cleanliness**: NSIS uninstaller removes binaries, shortcuts, and registry keys cleanly.
- **Code Signing Status**: Currently unsigned (self-signed / test configuration). Identified as a mandatory release blocker (`HVK-DESK-004`) prior to public distribution to prevent Windows SmartScreen warnings.

---

## 4. Verification & Testing

- **Module 3 Security Verification Suite**: 18 / 18 tests PASSED (100%).
- **Full Backend Regression Suite**: 50 / 50 tests PASSED (100%).
- **Module 2 Security Suite**: 13 / 13 tests PASSED (100%).
- **Rust Tauri Compilation**: `cargo check` PASSED with 0 warnings/errors.
- **Frontend TypeScript Build**: `tsc -b && vite build` PASSED with 0 errors.

Refer to [`docs/phase10_module3_test_results.md`](file:///A:/New%20folder/docs/phase10_module3_test_results.md) for full test telemetry and execution logs.
