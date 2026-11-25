# HEVIKA AI — Security & Privacy Architecture

> **Security Level**: Strict Localhost Isolation & Least Privilege  
> **Compliance Target**: Zero Elevated Privileges, Zero Cloud Telemetry

---

## 1. Core Security Principles

HEVIKA AI is built with an uncompromising commitment to user privacy, local autonomy, and defensive architecture:

1. **Least Privilege**: The application never prompts for Windows Administrator / User Account Control (UAC) elevation. All operations run strictly in standard user space.
2. **Localhost Isolation**: All backend network listeners bind exclusively to `127.0.0.1`. Binding to `0.0.0.0` or public network adapters is strictly prohibited.
3. **No Arbitrary Shell Execution**: The backend does not expose generic shell or command execution endpoints. Any future system actions will be mediated by strictly typed, validated, and sandboxed domain handlers.
4. **CORS Boundary Enforcement**: Cross-Origin Resource Sharing (CORS) is explicitly locked to trusted local development origins (`http://localhost:5173`, `http://127.0.0.1:5173`).
5. **Hardware Access Inactive**: Microphones, cameras, and external recording hardware are not activated in Phase 1. When voice capabilities are introduced in Phase 3, hardware access will be gated by explicit user toggles and persistent visual indicators.

---

## 2. Threat Modeling & Safeguards

| Threat Vector | Mitigation Strategy | Phase 1 Status |
|---|---|---|
| **Remote Network Exploits** | Server binds solely to loopback interface `127.0.0.1`; external inbound connections are rejected by default. | **Active & Verified** |
| **Cross-Origin Hijacking** | FastAPI `CORSMiddleware` restricted to local frontend URL; arbitrary origin requests are denied. | **Active & Verified** |
| **Privilege Escalation** | Architecture designed to operate without Administrator privileges. No UAC hooks or elevated helper services exist. | **Enforced** |
| **Data Exfiltration** | Zero external telemetry or cloud reporting. Application operates completely air-gapped from cloud analytics. | **Enforced** |
| **Credential Exposure** | Sensitive configuration is loaded from `.env` via Pydantic Settings; `.env` is gitignored; zero hardcoded secrets. | **Enforced** |
| **Hardware Snooping** | Zero microphone or webcam streams are initialized or recorded. | **Enforced** |

---

## 3. Future Security Standards (Phase 2+)

As HEVIKA progresses through future capability milestones, the following additional safeguards will be instituted:

- **Local DPAPI Credential Vault**: Any external tokens (email, calendar) will be encrypted at rest using the Windows Data Protection API (DPAPI).
- **Human-in-the-Loop Confirmation**: Workflows that modify the filesystem, send emails, or execute automated browser workflows will require explicit modal confirmation.
- **Biometric Speaker Verification**: Voice execution will verify acoustic voiceprints before authorizing commands.
- **Audit Ledger**: All automated desktop operations will be logged to an append-only local audit log viewable in the Activity section.
