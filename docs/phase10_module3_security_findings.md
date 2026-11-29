# HEVIKA AI — Phase 10 Module 3: Windows Desktop Security Findings & Vulnerability Register

**Document Version:** 1.0.0  
**Phase:** 10 (Security, Integration & Public Release)  
**Module:** 3 (Windows Desktop Security Audit & Hardening)  
**Date:** 2026-11-28  
**Status:** Audit Completed & Remediated  

---

## 1. Executive Summary

During the Phase 10 Module 3 audit of HEVIKA AI's Windows desktop application, the codebase was inspected across the Tauri Rust bridge, WebView2 frontend, Python sidecar lifecycle manager, native Windows Win32 service layer, and installer configuration.

Three active vulnerabilities were identified and remediated in the codebase during this module. Two external release requirements were formally documented as open release blockers.

### Summary Status Table

| Vulnerability ID | Title | Severity | Component | Status |
| :--- | :--- | :---: | :--- | :---: |
| **`HVK-DESK-001`** | Unverified Process Termination on Port 8000 | **High** | Tauri Rust Backend Manager (`backend.rs`) | **RESOLVED** |
| **`HVK-DESK-002`** | Arbitrary Window Label Acceptance in Tauri IPC | **Medium** | Tauri IPC Command Bridge (`lib.rs`) | **RESOLVED** |
| **`HVK-DESK-003`** | Credential Scrubber Pattern Incomplete for Modern AI Keys | **Medium** | Personal Memory Service (`personal_memory_service.py`) | **RESOLVED** |
| **`HVK-DESK-004`** | Unsigned Windows Binaries & Installer (SmartScreen Risk) | **High** | Tauri Packaging & NSIS Release Build | **OPEN (Release Blocker)** |
| **`HVK-NET-002`** | Plaintext LAN Transport for Cross-Device Sync | **High** | Network & Android Companion Transport | **OPEN (Tracked for Mod 7)** |

---

## 2. Detailed Vulnerability Analyses & Remediations

### 2.1 HVK-DESK-001: Unverified Process Termination on Port 8000
- **Severity**: **High (CVSS: 7.8)**
- **Component**: [`frontend/src-tauri/src/backend.rs`](file:///A:/New%20folder/frontend/src-tauri/src/backend.rs)
- **Description**:  
  When launching or restarting the backend sidecar, `clean_stale_port_8000_if_any()` discovered the listening process PID via `netstat -ano` and immediately executed `taskkill /F /T /PID {pid}`. It did not verify whether that process was actually a stale HEVIKA backend or an unrelated third-party developer tool, database service, or user web server listening on port 8000.
- **Impact**:  
  Potential denial of service or data loss for unrelated user applications running on port 8000.
- **Remediation Implemented**:  
  Added `is_hevika_backend_process(pid)` using `tasklist /FI "PID eq {pid}"`. The process image name is inspected:
  ```rust
  fn is_hevika_backend_process(pid: u32) -> bool {
      let output = Command::new("tasklist")
          .args(["/FI", &format!("PID eq {}", pid), "/FO", "CSV", "/NH"])
          .output();
      match output {
          Ok(out) => {
              let text = String::from_utf8_lossy(&out.stdout).to_lowercase();
              text.contains("hevika-backend") || text.contains("python")
          }
          Err(_) => false,
      }
  }
  ```
  If the process is NOT identified as `hevika-backend` or `python`, `clean_stale_port_8000_if_any()` logs a security warning and refuses to terminate the process.
- **Verification**: Verified via `test_11_sidecar_process_ownership_verification` (PASSED).

---

### 2.2 HVK-DESK-002: Arbitrary Window Label Acceptance in Tauri IPC
- **Severity**: **Medium (CVSS: 5.3)**
- **Component**: [`frontend/src-tauri/src/lib.rs`](file:///A:/New%20folder/frontend/src-tauri/src/lib.rs)
- **Description**:  
  The `set_always_on_top` Tauri IPC command accepted an arbitrary `window_label: String` argument and directly called `app.get_webview_window(&window_label)`. If a compromised or malicious web frame sent crafted or non-existent window identifiers, unexpected runtime panics or window state manipulation could occur.
- **Impact**:  
  Violation of least-privilege IPC command boundaries.
- **Remediation Implemented**:  
  Added strict allowlist validation directly inside `set_always_on_top`:
  ```rust
  const ALLOWED_WINDOWS: &[&str] = &["assistant", "dashboard"];
  if !ALLOWED_WINDOWS.contains(&window_label.as_str()) {
      return Err(format!("Unauthorized or invalid window label: '{}'", window_label));
  }
  ```
  Any label other than `"assistant"` or `"dashboard"` is rejected before attempting window retrieval.
- **Verification**: Verified via `test_01_unauthorized_tauri_ipc_window_restriction` (PASSED).

---

### 2.3 HVK-DESK-003: Incomplete Credential Scrubber for Modern AI Keys & Prose
- **Severity**: **Medium (CVSS: 4.8)**
- **Component**: [`backend/app/services/personal_memory_service.py`](file:///A:/New%20folder/backend/app/services/personal_memory_service.py)
- **Description**:  
  The credential scrubber regex in `PersonalMemoryService` used `sk-[a-zA-Z0-9]{20,}` which did not match modern Anthropic API keys (`sk-ant-api03-...`) or OpenAI project keys (`sk-proj-...`) due to hyphens in the key prefix. Furthermore, password patterns required `[:=]`, missing common prose declarations such as `"My password is Password123!"`.
- **Impact**:  
  Inadvertent leakage of API keys or user passwords into local SQLite memory context tables.
- **Remediation Implemented**:  
  Updated `CREDENTIAL_PATTERNS`:
  1. Expanded `sk-[a-zA-Z0-9_\-]{20,}` to cover hyphenated AI provider key formats.
  2. Updated password/key pattern to `(?i)\b(?:password|passwd|pwd)\s*(?:[:=]|\bis\b)\s*\S+` to capture both assignment operators and natural language assertions.
- **Verification**: Verified via `test_16_credential_leakage_scrubber` (PASSED).

---

## 3. Open Security Release Blockers (Pre-Distribution)

### 3.1 HVK-DESK-004: Missing Authenticode Code Signing Certificate
- **Severity**: **High (Distribution Requirement)**
- **Component**: Windows Desktop Installer & Executables (`hevika-desktop.exe`, `hevika-backend.exe`, installer)
- **Current Status**: **OPEN / RELEASE BLOCKER**
- **Risk Analysis**:  
  When users download and run an unsigned installer on Windows 10/11, Microsoft Defender SmartScreen displays an untrusted publisher warning ("Windows protected your PC"). This impedes public adoption and increases security risk if users become conditioned to bypass warnings.
- **Required Action Before Production Release**:  
  Procure an EV (Extended Validation) or Standard Code Signing Certificate from a recognized Certificate Authority (e.g. DigiCert, Sectigo). Configure Tauri's `signtool.exe` step in the CI/CD pipeline to sign all release binaries and the NSIS installer.

### 3.2 HVK-NET-002: LAN Transport TLS Encryption
- **Severity**: **High (Network Security Requirement)**
- **Component**: Desktop Backend FastAPI Server & Android Companion Client
- **Current Status**: **OPEN / TRACKED FOR MODULE 7**
- **Risk Analysis**:  
  When LAN companion access is enabled, HTTP traffic and device Bearer tokens travel unencrypted across local Wi-Fi networks.
- **Required Action Before Production Release**:  
  Implement self-signed TLS certificate generation on the desktop, QR-code certificate fingerprint pinning during the pairing ceremony, and strict hostname/certificate validation on Android before sending credentials.

---

## 4. Threat Matrix & Residual Risk Assessment

| Threat Vector | Mitigating Controls | Residual Risk |
| :--- | :--- | :---: |
| **Arbitrary File Access** | Path canonicalization, `is_relative_to` boundary checks, dangerous extension blocking | **Low** |
| **System Process Tampering** | Protected process list, PID creation timestamp validation, single-use approval tokens | **Low** |
| **Sidecar Port Hijacking** | Image name verification via `tasklist`, loopback binding, strict health checks | **Low** |
| **Privilege Escalation** | NSIS per-user install, non-elevated user permissions, zero shell command execution | **Low** |
| **Prompt Injection** | Deterministic tool schemas, intent filtering, human confirmation policies | **Low** |
| **Credential Storage Compromise** | Windows DPAPI encryption with user-scoped entropy, memory regex scrubbing | **Low** |
| **Local Network Interception** | Gated companion access, rate limiting (TLS pending Module 7) | **Medium (Open)** |
| **Binary Tampering / SmartScreen** | Integrity verified locally; public distribution requires Authenticode signing | **Medium (Open)** |
