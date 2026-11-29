# HEVIKA AI — Prioritized Findings Register
**Document ID:** `DOC-P10-M1-002`  
**Phase:** 10 (Security Hardening, Final Integration & Public Release)  
**Module:** 1 (Comprehensive Ecosystem Audit)  
**Assessment Date:** 2026-11-28  
**Audit Mode:** STRICTLY READ-ONLY  

---

## Findings Overview & Severity Summary

The read-only audit across Phases 1 through 9 identified 10 prioritized findings across security, networking, mobile build architecture, file system handling, and test infrastructure.

```
┌──────────────────────────────────────────────────────────┐
│                   SEVERITY DISTRIBUTION                  │
│                                                          │
│  [CRITICAL]      1 Finding    (Security / Data Flow)     │
│  [HIGH]          3 Findings   (Network / Mobile / OS)    │
│  [MEDIUM]        2 Findings   (Testing / Concurrency)    │
│  [LOW]           2 Findings   (Deprecation / DB Schema)  │
│  [INFORMATIONAL] 2 Findings   (Acoustic / Documentation) │
│                                                          │
│  Total Findings: 10 Recorded Issues                      │
└──────────────────────────────────────────────────────────┘
```

---

## Prioritized Findings Detail

### Finding 1: `HVK-SEC-001`
- **Severity:** **CRITICAL**
- **Affected Phase & Component:** Phase 9 (Cross-Device Synchronization & Pairing)
- **Exact File / Module Location:** [backend/app/api/v1/endpoints/cross_device.py](file:///A:/New%20folder/backend/app/api/v1/endpoints/cross_device.py#L125-L184)
- **Evidence:**
  ```python
  @router.get("/sync/pull", response_model=BaseResponse[SyncPullResponse])
  async def pull_sync_changes(
      since: Optional[str] = Query(None),
      limit: int = Query(100, ge=1, le=500),
      device_id: Optional[str] = Query(None),
  ) -> BaseResponse[SyncPullResponse]:
      res = CrossDeviceSyncService.pull_changes(since_timestamp=since, limit=limit, device_id=device_id)
      return BaseResponse(data=res)
  ```
  While [DevicePairingService.authenticate_device(auth_token)](file:///A:/New%20folder/backend/app/services/device_pairing_service.py) is implemented, the endpoint decorator does not declare an `auth_token: str = Header(...)` dependency or enforce cryptographic verification.
- **Reproduction / Verification Method:** Issue a `GET /api/v1/sync/pull` request using `curl` or Postman without providing an `Authorization` header. The endpoint returns HTTP 200 with all recent database mutations.
- **Potential Impact:** If the backend is exposed on a local Wi-Fi network, any client on the LAN can read and mutate personal conversations, tasks, and memories without possessing a valid paired device token.
- **Recommended Remediation:** Implement a reusable FastAPI security dependency (`verify_companion_device`) that parses the `Authorization: Bearer <token>` header, hashes it with SHA-256, validates active status in `paired_devices`, and injects the authenticated `device_id`.
- **Recommended Phase 10 Fix Module:** **Module 2 (Security Hardening & Authorization)**

---

### Finding 2: `HVK-NET-001`
- **Severity:** **HIGH**
- **Affected Phase & Component:** Phase 9 (Cross-Device Networking & Configuration)
- **Exact File / Module Location:** [backend/app/config.py](file:///A:/New%20folder/backend/app/config.py#L18) and [backend/app/services/device_pairing_service.py](file:///A:/New%20folder/backend/app/services/device_pairing_service.py#L42)
- **Evidence:**
  In `config.py`:
  ```python
  HOST: str = "127.0.0.1"
  PORT: int = 8000
  ```
  In `device_pairing_service.py`:
  ```python
  local_ips = cls._get_local_ips()
  server_urls = [f"http://{ip}:8000" for ip in local_ips]
  primary_server = server_urls[0] if server_urls else "http://127.0.0.1:8000"
  qr_payload = f"hevika://pair?session={session_id}&code={session_code}&token={qr_token}&server={primary_server}"
  ```
- **Reproduction / Verification Method:** Attempt to scan the pairing QR code from a mobile device on the same local subnet. The mobile app attempts to connect to `http://192.168.x.x:8000/api/v1/pairing/request` and receives `ERR_CONNECTION_REFUSED` because the uvicorn socket is bound exclusively to loopback (`127.0.0.1`).
- **Potential Impact:** Complete functional failure of mobile pairing over standard local Wi-Fi networks unless an external reverse proxy is manually configured.
- **Recommended Remediation:** Configure uvicorn to bind to `0.0.0.0` ONLY AFTER endpoint authorization (`HVK-SEC-001`) is enforced, or implement a dual-listener architecture where administrative desktop APIs remain restricted to `127.0.0.1` while `/api/v1/pairing/*` and `/api/v1/sync/*` are exposed on the LAN interface with mandatory cryptographic tokens.
- **Recommended Phase 10 Fix Module:** **Module 2 (Security Hardening & Authorization)**

---

### Finding 3: `HVK-MOB-001`
- **Severity:** **HIGH**
- **Affected Phase & Component:** Phase 9 (Android Companion Build Subsystem)
- **Exact File / Module Location:** [mobile/android/src/ai/hevika/companion/MainActivity.java](file:///A:/New%20folder/mobile/android/src/ai/hevika/companion/MainActivity.java#L10-L37) and [mobile/build/outputs/apk/release/](file:///A:/New%20folder/mobile/build/outputs/apk/release/)
- **Evidence:**
  ```java
  public class MainActivity extends Activity {
      @Override
      protected void onCreate(Bundle savedInstanceState) {
          super.onCreate(savedInstanceState);
          LinearLayout layout = new LinearLayout(this);
          TextView title = new TextView(this);
          title.setText("HEVIKA AI");
          ...
          setContentView(layout);
      }
  }
  ```
  Disassembly of `hevika-ai-companion-v0.5.0-release.apk` (29,152 bytes) confirms that `classes.dex` is only 3,180 bytes, and native C++ runtime directories (`lib/arm64-v8a`, `lib/x86_64`) containing `libreactnativejni.so` and `libhermes.so` are completely absent.
- **Reproduction / Verification Method:** Inspect the APK zip structure using `inspect_apk_contents.py`. While `assets/index.android.bundle` is present, `MainActivity` extends basic `android.app.Activity` instead of `com.facebook.react.ReactActivity`, preventing the React Native runtime from executing.
- **Potential Impact:** Installing the APK on an Android device opens a static splash screen showing "HEVIKA AI Mobile Ecosystem Node v0.5.0", but the React Native UI, navigation, screens, and offline storage never initialize or render.
- **Recommended Remediation:** Run an official Expo prebuild (`npx expo prebuild --platform android`) or link the Gradle React Native runtime libraries into `mobile/android` to compile genuine React Native C++ native engines into the APK.
- **Recommended Phase 10 Fix Module:** **Module 3 (Cross-Device Ecosystem & Mobile Runtime)**

---

### Finding 4: `HVK-SYS-001`
- **Severity:** **HIGH**
- **Affected Phase & Component:** Phase 5 (Windows System Intelligence & File Security)
- **Exact File / Module Location:** [backend/app/services/windows_file_service.py](file:///A:/New%20folder/backend/app/services/windows_file_service.py#L163)
- **Evidence:**
  ```python
  def canonicalize_and_validate_path(cls, user_path_str: str, must_exist: bool = True):
      ...
      canonical_path = raw_path.resolve()
      if canonical_path.exists():  # <--- Unhandled PermissionError on restricted folders
          ...
  ```
  When probing a path where the user process lacks OS-level read/list permissions, `canonical_path.exists()` raises:
  `PermissionError: [WinError 5] Access is denied: 'C:\Users\ADMIN\Documents\...'`
- **Reproduction / Verification Method:** Call `WindowsFileService.create_folder("test", parent_directory_id="documents")` inside an environment where the Documents folder has restricted ACLs. The service crashes with an uncaught 500 error instead of returning `(False, "Access denied")`.
- **Potential Impact:** Process crashes or uncaught 500 server errors on file browsing requests when encountering access-restricted directories.
- **Recommended Remediation:** Wrap `canonical_path.exists()` and `canonical_path.is_dir()` inside a `try ... except (PermissionError, OSError)` block and return `(False, None, "Permission denied by host operating system")`.
- **Recommended Phase 10 Fix Module:** **Module 2 (Security Hardening & Authorization)**

---

### Finding 5: `HVK-TST-001`
- **Severity:** **MEDIUM**
- **Affected Phase & Component:** Phase 8 (Performance Optimization & Automated Tests)
- **Exact File / Module Location:** [backend/tests/test_phase8_performance_and_hardware.py](file:///A:/New%20folder/backend/tests/test_phase8_performance_and_hardware.py#L81) and [backend/app/services/performance_mode_service.py](file:///A:/New%20folder/backend/app/services/performance_mode_service.py#L135)
- **Evidence:**
  ```python
  # In test_phase8_performance_and_hardware.py:
  updated_perf = PerformanceModeService.update_settings(
      ModeUpdateRequest(mode=PerformanceModeEnum.PERFORMANCE)
  )
  assert updated_perf.mode == PerformanceModeEnum.PERFORMANCE
  assert updated_perf.effective_mode == PerformanceModeEnum.PERFORMANCE  # FAILS if host CPU > 85%
  ```
  `PerformanceModeService._evaluate_effective_mode` checks live host telemetry via `HardwareIntelligenceService.get_live_telemetry()`. If ambient CPU or RAM on the host crosses the `CRITICAL` pressure threshold, it automatically downscales `effective_mode` to `EFFICIENCY`.
- **Reproduction / Verification Method:** Execute pytest on `test_phase8_performance_and_hardware.py` while compiling a large project or running heavy background tasks. Tests `test_performance_mode_crud` and `test_runtime_throttle_parameters` fail with `AssertionError: assert 'efficiency' == 'performance'`.
- **Potential Impact:** False-positive CI/CD build failures and non-deterministic regression test results on heavily loaded developer laptops.
- **Recommended Remediation:** Use `unittest.mock.patch` in `test_phase8_performance_and_hardware.py` to mock `HardwareIntelligenceService.get_live_telemetry()` with a deterministic, low-pressure telemetry fixture during unit tests.
- **Recommended Phase 10 Fix Module:** **Module 4 (Test Infrastructure & Verification)**

---

### Finding 6: `HVK-TST-002`
- **Severity:** **MEDIUM**
- **Affected Phase & Component:** Phase 1–5 & 9 Test Infrastructure
- **Exact File / Module Location:** [backend/tests/conftest.py](file:///A:/New%20folder/backend/tests/conftest.py#L18-L26)
- **Evidence:**
  ```python
  @pytest_asyncio.fixture
  async def async_client() -> AsyncGenerator[httpx.AsyncClient, None]:
      transport = httpx.ASGITransport(app=app)
      async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
          yield client
  ```
  Under Python 3.13 on Windows, `httpx.ASGITransport(app=app)` can hang indefinitely during the `app.router.lifespan_context` teardown phase if background services or daemon threads are initialized.
- **Reproduction / Verification Method:** Run pytest on `test_batch1_file_and_system.py` or `test_module2_application_intelligence.py` with default timeout settings. The test suite hangs after executing unit assertions when exiting the async test context.
- **Potential Impact:** Blocks automated execution of 9 integration test files containing 45 endpoint tests.
- **Recommended Remediation:** Replace direct `ASGITransport` instantiation with an explicit live Uvicorn server thread fixture or configure `lifespan="off"` during testing when full startup/shutdown lifecycle hooks are not under test.
- **Recommended Phase 10 Fix Module:** **Module 4 (Test Infrastructure & Verification)**

---

### Finding 7: `HVK-DB-001`
- **Severity:** **LOW**
- **Affected Phase & Component:** Phase 1–9 Database Architecture
- **Exact File / Module Location:** [backend/app/db/database.py](file:///A:/New%20folder/backend/app/db/database.py#L45)
- **Evidence:**
  Inspection of `hevika.db` reveals `PRAGMA user_version = 0`. While schema tables are created using idempotent `CREATE TABLE IF NOT EXISTS` statements and backups are created before major phases, the SQLite user version counter is not actively incremented after migrations.
- **Reproduction / Verification Method:** Execute `PRAGMA user_version;` against `backend/data/hevika.db`. The result is `0`.
- **Potential Impact:** Third-party inspection tools or automated migration frameworks cannot determine the current schema generation from the database header alone.
- **Recommended Remediation:** Set `PRAGMA user_version = 10;` upon completing Phase 10 schema hardening.
- **Recommended Phase 10 Fix Module:** **Module 2 (Security Hardening & Database Integrity)**

---

### Finding 8: `HVK-AI-001`
- **Severity:** **LOW**
- **Affected Phase & Component:** Phase 7 (Autonomous Workflows & Tool Registry)
- **Exact File / Module Location:** [backend/app/services/tool_registry_service.py](file:///A:/New%20folder/backend/app/services/tool_registry_service.py#L135) and [backend/app/services/workflow_planner_service.py](file:///A:/New%20folder/backend/app/services/workflow_planner_service.py#L62)
- **Evidence:**
  Pytest outputs 22 deprecation warnings:
  `PydanticDeprecatedSince20: The dict method is deprecated; use model_dump instead. Deprecated in Pydantic V2.0.`
- **Reproduction / Verification Method:** Execute `pytest tests/test_phase7_autonomous_workflows.py`. Warnings are displayed in the captured log stream.
- **Potential Impact:** Log clutter and eventual incompatibility when upgrading to Pydantic v3.0.
- **Recommended Remediation:** Replace all `.dict()` calls with `.model_dump()` across `tool_registry_service.py` and `workflow_planner_service.py`.
- **Recommended Phase 10 Fix Module:** **Module 4 (Test Infrastructure & Code Cleanup)**

---

### Finding 9: `HVK-VOX-001`
- **Severity:** **INFORMATIONAL**
- **Affected Phase & Component:** Phase 3 (Voice Intelligence & Wake Word)
- **Exact File / Module Location:** [backend/app/services/wakeword_service.py](file:///A:/New%20folder/backend/app/services/wakeword_service.py#L22)
- **Evidence:**
  `pvporcupine` is not bundled in the default environment (`openwakeword` is available). When `pvporcupine` is absent, the wakeword service falls back cleanly to the OpenWakeWord model without raising an error.
- **Reproduction / Verification Method:** Inspect import logs in `test_voice_wakeword.py`.
- **Potential Impact:** None. Designed graceful fallback behavior operates as intended.
- **Recommended Remediation:** Document that OpenWakeWord is the sovereign on-device default wake engine.
- **Recommended Phase 10 Fix Module:** **Module 5 (Documentation & Release)**

---

### Finding 10: `HVK-DOC-001`
- **Severity:** **INFORMATIONAL**
- **Affected Phase & Component:** Phase 8 & Documentation Architecture
- **Exact File / Module Location:** [docs/ROADMAP.md](file:///A:/New%20folder/docs/ROADMAP.md) and [docs/ARCHITECTURE.md](file:///A:/New%20folder/docs/ARCHITECTURE.md)
- **Evidence:**
  Phase 8 benchmark reports quote a "101.5 MB RAM idle footprint". This metric represents the standalone Python backend process, whereas the complete running user application includes the Tauri WebView2 process (~100 MB) and Ollama VRAM allocation.
- **Reproduction / Verification Method:** Inspect Windows Task Manager while HEVIKA AI desktop and Ollama are active.
- **Potential Impact:** User confusion regarding total system RAM consumption versus background backend footprint.
- **Recommended Remediation:** Explicitly partition memory reporting in user-facing documentation into: (1) Core Sovereign Backend (101 MB), (2) Desktop UI Shell (110 MB), and (3) Active AI Inference Weights (VRAM/RAM).
- **Recommended Phase 10 Fix Module:** **Module 5 (Documentation & Release)**
