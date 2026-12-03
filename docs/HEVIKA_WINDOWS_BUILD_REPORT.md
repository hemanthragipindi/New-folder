# HEVIKA AI — Windows Desktop Build & Verification Report

**Build Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e` (`chore: harden /admin SPA routing and untrack runtime log and tsbuildinfo caches`)  
**Product / App Version:** `HEVIKA AI` Desktop `0.4.0` (Web Frontend package `0.1.0`, Backend Sidecar `0.4.0`)  
**Publication Status:** **Local Build Prepared Only — NOT Published**

---

## 1. Architecture & Lifecycle Protections Preserved

- **Stack:** Tauri 2 + Rust (`hevika-desktop`) + React 18 / Vite 5 / TypeScript + PyInstaller `--onefile` FastAPI sidecar (`hevika-backend.exe`) + SQLite / Neon PostgreSQL.
- **Process Ownership & Shutdown Protections (`frontend/src-tauri/src/backend.rs`, `lib.rs`, `tray.rs`, `runtime_manager.rs`):**
  - `WindowsJob` with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (without `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`).
  - `IS_STARTING` single-flight guard and `IS_EXITING` exit coordination (`run_sidecar.py` + `backend.rs`).
  - Token-authenticated loopback `/_internal/shutdown` cleanup and `loopback_client()` with `.no_proxy()`.
  - Mandatory updater security gates (`updater.rs`: HTTPS-only, SHA-256 verification, downgrade prevention, Authenticode `Status == Valid` gate in release builds).

---

## 2. Build Steps & Rebuilt Artifacts

1. **Frontend Production Bundle (`npm --prefix frontend run build`):**
   - Command: `tsc -b && vite build`
   - Result: **PASSED (`exit 0`)**, `1700` modules compiled (`dist/assets/AdminPortalPage-C1Ia4XOW.js`, `DevicesPage-BDxovQwU.js`, `index-BtvIBwNr.js`, etc.).
2. **Python Backend Sidecar (`pyinstaller --noconfirm --clean hevika-backend.spec`):**
   - Compiled to [`backend/dist/hevika-backend.exe`](file:///a:/New%20folder/backend/dist/hevika-backend.exe) and deployed to [`frontend/src-tauri/binaries/hevika-backend-x86_64-pc-windows-msvc.exe`](file:///a:/New%20folder/frontend/src-tauri/binaries/hevika-backend-x86_64-pc-windows-msvc.exe) (copied by Tauri into `frontend/src-tauri/target/release/hevika-backend.exe`).
3. **Tauri 2 Native Binary & NSIS Installer (`scripts/build_windows_release.ps1 -AllowUnsigned -SkipSidecarRebuild` with VS 2026 `vcvars64.bat`):**
   - Compiled [`hevika-desktop.exe`](file:///a:/New%20folder/frontend/src-tauri/target/release/hevika-desktop.exe) and packaged NSIS setup executable [`HEVIKA AI_0.4.0_x64-setup.exe`](file:///a:/New%20folder/frontend/src-tauri/target/release/bundle/nsis/HEVIKA%20AI_0.4.0_x64-setup.exe).

### Exact Artifact Inventory (`scripts/verify_windows_signatures.ps1`)

| Artifact | Local Output Path | Size (Bytes) | Modified (IST) | SHA-256 Hash | Authenticode / SignTool |
| :--- | :--- | ---: | :--- | :--- | :--- |
| **PyInstaller Sidecar** | `A:\New folder\frontend\src-tauri\binaries\hevika-backend-x86_64-pc-windows-msvc.exe` (and `target\release\hevika-backend.exe`) | `178,618,503` | `2026-12-03T14:18:08.9722229+05:30` | `CB2D398BE79FAAAA9C1B6EFCBC19F5069C4E0B93D1AA6E450C8BCBD0754FE993` | `NotSigned` (`SignTool: FAIL (exit 1)`) |
| **Desktop Release Binary** | `A:\New folder\frontend\src-tauri\target\release\hevika-desktop.exe` | `13,268,992` | `2026-12-03T14:36:08.4269987+05:30` | `76DF0D50F8E317AC3FDFF6E4172C9DF1598FF4CA58A558A89F78F32C726BE6D2` | `NotSigned` (`SignTool: FAIL (exit 1)`) |
| **Windows NSIS Installer** | `A:\New folder\frontend\src-tauri\target\release\bundle\nsis\HEVIKA AI_0.4.0_x64-setup.exe` | `181,324,026` (`172.92 MiB`) | `2026-12-03T14:36:08.3101690+05:30` | `D55B1E9E8510F40E7007EDB63E82BF8C22419906CDB4A7C4492CB9D0579CA9AF` | `NotSigned` (`SignTool: FAIL (exit 1)`) |

---

## 3. Automated & Runtime Verification Results

| Check | Result | Observed Evidence |
| :--- | :--- | :--- |
| Frontend Unit & Security Suite (`npm --prefix frontend test`) | **21 / 21 Passed** | Covers `H-035` registration code vs. login isolation, Admin Portal `/admin` RBAC, `H-018`/`H-019`/`H-020`/`H-022`, Stage 4 CSP/XSS, Stage 5 contracts, update policy. |
| Frontend TypeScript + Vite Build (`npm --prefix frontend run build`) | **Passed (`exit 0`)** | `tsc -b && vite build` transformed `1,700` modules in `12.66s`. |
| Rust Tauri Unit Tests (`cargo test --lib` with `vcvars64.bat`) | **9 / 9 Passed** | `backend::tests` (PID checks, `WindowsJob` without `SILENT_BREAKAWAY`, 32-hex shutdown token), `runtime_manager::tests`, `updater::tests` (`SHA-256`/signature/downgrade checks). |
| Real Windows Process Ownership (`test_real_process_ownership.py`) | **8 / 8 Passed** | Verified real Windows PID inspection rules accepting genuine HEVIKA backend and rejecting unrelated Python/Uvicorn/cmd processes. |
| Standalone Rebuilt Sidecar Smoke Test (`hevika-backend.exe` on `:18923`) | **Passed** | `/health` `200`, `/api/v1/info` `200` (`0.4.0`), `POST /api/v1/auth/register` missing code `400` / invalid code `403`, `/pairing/start` + `/pairing/cancel` `200`, token `/_internal/shutdown` `200` (`exit 0`), `LOG_REDACTION_CHECK: PASS`. |
| Compiled Desktop Startup & Job Object Test (`hevika-desktop.exe` on `:8000`) | **Passed** | Spawned `hevika-backend.exe` (`PIDs [14000, 21300]`), `Assigned Bootloader PID 14000 to Windows Job Object: true`, `/health` `200` after `13.0s`, single-process `TerminateProcess` on `hevika-desktop.exe` (`27428`) left `{'desktop': [], 'backend': []}` (`0` leftover processes). |

---

## 4. Known Limitations & Remaining Blockers

1. **Authenticode Signing Blocker (`H-026`):** No `HEVIKA_SIGN_CERT_THUMBPRINT` or `HEVIKA_SIGN_PFX_PATH` (or local `Cert:\CurrentUser\My` code-signing cert with private key) is provisioned. Every Windows binary is `NotSigned`, so the installer will trigger Microsoft Defender SmartScreen until signed with a trusted OV/EV/Trusted Signing certificate, and updater auto-apply remains gated off (`updater_eligible: false`).
2. **Interactive GUI / NSIS Setup Wizard Verification:** `Alt+Space` global hotkey registration logged `WARNING: Failed to register global shortcut 'Alt+Space': Access is denied. (os error 5)` in headless sandbox session; interactive NSIS install/uninstall, tray menu clicking, live mic STT, and desktop GUI sign-off require an interactive Windows desktop user session.
3. **Cloud Backend Sync Dependency:** `CloudAccountPanel`, `AdminPortalPage`, and H-035 registration enforcement connect to `https://hevika-ai.onrender.com`; live cloud still requires manual backend deployment + env configuration (`ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ACCESS_CODE_PEPPER`) if not yet deployed to commit `e76fc3e`.
