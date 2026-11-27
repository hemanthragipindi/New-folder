# HEVIKA AI — Security & Privacy Architecture

> **Security Level**: Strict Localhost Isolation & Least Privilege  
> **Privacy Guarantee**: 100% On-Device Neural Processing, Zero Cloud Telemetry

---

## 1. Core Security & Privacy Principles

HEVIKA AI is built with an uncompromising commitment to user privacy, local autonomy, and defensive architecture:

1. **Air-Gapped AI Inference**: All model inference is executed locally through the on-device Ollama daemon (`127.0.0.1:11434`). Conversations and user prompts are never sent to external AI APIs or cloud servers.
2. **Localhost Isolation**: All backend network listeners bind exclusively to `127.0.0.1`. Binding to `0.0.0.0` or public network adapters is strictly prohibited.
3. **Least Privilege**: The application never prompts for Windows Administrator / User Account Control (UAC) elevation. All operations run strictly in standard user space.
4. **Isolated Conversation Memory**: Persistent conversations are stored in a local SQLite database (`data/hevika.db`). Each conversation maintains an isolated context pool, preventing prompt leakage between unrelated threads.
5. **No Arbitrary Shell Execution**: The backend does not expose generic shell or command execution endpoints. The AI model is strictly prohibited from executing unauthorized system commands.
6. **CORS Boundary Enforcement**: Cross-Origin Resource Sharing (CORS) is explicitly locked to trusted local development origins (`http://localhost:5173`, `http://127.0.0.1:5173`).
7. **Zero Silent Microphone Activation**: The microphone is never accessed silently or covertly. Background wake-word listening is OFF by default and requires explicit user activation. Whenever audio is recording, a prominent pulsating `[● MIC LIVE]` badge is displayed in the HUD.
8. **No Permanent Audio Retention**: Raw voice audio buffers are processed in memory and discarded immediately following STT transcription. No voice recordings are written to disk by default.
9. **Biometric Security Limitations**: Biometric speaker verification is strictly opt-in and serves as an advisory convenience feature. Voice matching is subject to acoustic False Acceptance and False Rejection, and is NEVER treated as sufficient authorization for destructive or sensitive system actions.

---

## 2. Threat Modeling & Safeguards

| Threat Vector | Mitigation Strategy | Phase 3 Status |
|---|---|---|
| **Data Exfiltration** | Zero external telemetry or cloud reporting. LLM, STT, and TTS run 100% on local hardware. | **Active & Enforced** |
| **Covert Audio Capture** | Microphone access is gated by browser/OS permissions and visible UI indicators (`[● MIC LIVE]`). | **Active & Enforced** |
| **Biometric Impersonation** | Voice verification is strictly advisory. Administrative and destructive tasks require UI confirmation. | **Active & Enforced** |
| **Context Bleed** | Conversation memory partitioned by unique conversation IDs in SQLite. | **Active & Enforced** |
| **Denial of Service (DoS)** | Connection timeouts (`3.0s`), request timeouts (`60.0s`), and prompt length limits (`4000` chars). | **Active & Enforced** |
| **Cross-Origin Hijacking** | FastAPI `CORSMiddleware` restricted to local frontend URL; arbitrary origin requests are denied. | **Active & Enforced** |
| **Privilege Escalation** | Architecture designed to operate without Administrator privileges. No UAC hooks or elevated helper services exist. | **Active & Enforced** |
| **Credential Exposure** | Sensitive configuration is loaded from `.env` via Pydantic Settings; `.env` is gitignored; zero hardcoded secrets. | **Active & Enforced** |

---

## 3. Local Network Flow Audit

All network communication in HEVIKA AI is confined to internal loopback adapters:

```
[React Frontend] (Port 5173)
       |
       | HTTP/JSON & SSE (127.0.0.1)
       v
[FastAPI Backend] (Port 8000)
       |
       | HTTP/JSON (127.0.0.1)
       v
[Ollama Daemon] (Port 11434)
```

No packets leave the local workstation.

---

## 4. Desktop Security & Tauri Capabilities (Phase 4)

HEVIKA adheres to the principle of least privilege in its native desktop shell configuration:

1. **Scoped Capabilities (`capabilities/default.json`)**:
   - Only explicitly declared permissions are granted: `core:default`, `core:window:allow-set-always-on-top`, `core:window:allow-show`, `core:window:allow-hide`, `core:window:allow-set-focus`, `core:window:allow-minimize`, `core:window:allow-maximize`, `core:window:allow-close`, `core:window:allow-start-dragging`, `autostart:allow-enable`, `autostart:allow-disable`, `autostart:allow-is-enabled`, `global-shortcut:allow-register`, `global-shortcut:allow-unregister`, `global-shortcut:allow-is-registered`.
   - **No Shell Execution Permitted**: Tauri's `shell:execute` and `shell:open` permissions are intentionally omitted. Frontend components cannot spawn arbitrary processes or run shell scripts.
   - **No Arbitrary Filesystem Access**: Tauri's `fs:read` and `fs:write` permissions are not exposed to the webview.
2. **Single Instance Enforcement**:
   - `tauri-plugin-single-instance` ensures only one instance of HEVIKA runs at any given time.
   - Secondary launch attempts emit an event to restore and focus the existing assistant window rather than creating competing background listeners.
3. **Windows User AppData Isolation**:
   - In desktop mode, SQLite databases and logs are stored strictly inside `%APPDATA%\HEVIKA\`.
   - Never requests administrative privileges, ensuring complete compatibility with standard enterprise and personal user profiles.
4. **Backend Sidecar Containment**:
   - The backend process is bound strictly to `127.0.0.1:8000`.
   - Child process PID is tracked by Tauri and terminated upon application shutdown.
