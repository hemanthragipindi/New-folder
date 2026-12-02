# HEVIKA AI — Stage 2 Functional Bug Fix Report

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 2 — Critical Functional Bug Fixes (`H-018` through `H-022`)  
**Date:** 2026-12-02  
**Status Summary:** All 5 target issues implemented and regression-tested across Python (`pytest`), TypeScript/Node (`esbuild` + `node:test`), `tsc -b && vite build`, and Rust (`cargo test --lib`). Live Render deployment and interactive desktop GUI/microphone acceptance remain cleanly deferred to later approved stages.

---

## Issue 1: `H-018` — Voice Speech-to-Text (`Bad Request` on Recorded Audio)

1. **Root Cause**
   - `frontend/src/hooks/useVoiceRecorder.ts` recorded compressed `audio/webm;codecs=opus` (`audio/webm`), while `apiService.transcribeAudioBlob` in `frontend/src/services/api.ts` hardcoded `'audio.wav'`.
   - `SpeechToTextService.decode_audio_bytes` in `backend/app/services/stt_service.py` relied on `soundfile.read` (unsupported for WebM/Opus) and fell back to interpreting compressed bytes as raw 16-bit PCM (`np.frombuffer(..., dtype=np.int16)`), failing with HTTP `400 Bad Request`.
   - HEVIKA's exception handler (`backend/app/core/errors.py`) wraps errors inside `error.message`, whereas `api.ts` only checked `err?.detail`, surfacing generic `Transcription failed: Bad Request`.
   - `frontend/src/pages/VoicePage.tsx` used blocking `alert()` dialogs, and `useVoiceRecorder.ts` captured stale React `isRecording` state inside `requestAnimationFrame(updateAudioLevels)`.

2. **Files Modified**
   - `backend/app/services/stt_service.py`
   - `backend/app/services/speaker_service.py`
   - `backend/app/services/voice_pipeline_service.py`
   - `backend/app/api/v1/endpoints/voice.py`
   - `backend/hevika-backend.spec`
   - `frontend/src/hooks/useVoiceRecorder.ts`
   - `frontend/src/services/api.ts`
   - `frontend/src/pages/VoicePage.tsx`
   - `frontend/src/components/FloatingAssistantOverlay.tsx`
   - `backend/tests/test_voice_stt.py`
   - `frontend/tests/stage2_regression.test.ts`

3. **Exact Implementation**
   - Added `AudioValidationError(ValueError)` with HTTP status codes (`400`/`415`/`422`), container magic-byte/MIME/extension sniffing (`_detect_audio_container`), PyAV (`av.AudioResampler(format="flt", layout="mono", rate=16000)`) container decoding for WebM/Opus, OGG, MP3, MP4/M4A, FLAC, and WAV (handling codec-EOF flushes cleanly without truncating endings), plus `soundfile` WAV/FLAC decoding.
   - Blocked invalid raw-PCM fallback on compressed containers, rejected non-audio MIMEs (`415`), text/JSON uploads (`422`), and odd-byte raw PCM (`422`), while preserving clean 16kHz raw PCM and `data:<mime>;base64,...` decoding.
   - Reused `SpeechToTextService.decode_audio_bytes` in `SpeakerService._extract_acoustic_fingerprint`, added `av` PyInstaller bundling in `hevika-backend.spec`, implemented `resolveAudioUploadFilename` and `extractApiErrorMessage` in `api.ts`, fixed `isRecordingRef` and `requestData()` in `useVoiceRecorder.ts`, and added inline dismissible error banners in `VoicePage.tsx` and `FloatingAssistantOverlay.tsx`.

4. **Tests Performed**
   - `pytest backend/tests/test_voice_stt.py backend/tests/test_voice_pipeline.py backend/tests/test_voice_speaker.py -v` (real PyAV WebM/Opus, mislabeled `audio.wav` WebM, OGG/Opus, 12s stereo 44.1kHz WAV resampling, WebM base64 data URL, `400`/`415`/`422` validation).
   - `npm --prefix frontend test` (`resolveAudioUploadFilename`).

5. **Actual Results**
   - Backend STT/pipeline/speaker suite: **13/13 passed** (also passed inside full 48/48 Stage 2 run).
   - Frontend upload naming test passed (`5/5` suite).

6. **Remaining Risks**
   - Interactive Windows Tauri WebView2 physical microphone recording and PyInstaller frozen sidecar verification remain unexecuted until Stage 3/9 desktop runtime testing.

7. **Updated Issue Status**
   - `TESTED`

---

## Issue 2: `H-019` — Cloud AI Connectivity, Streaming & Cold-Start Resilience

1. **Root Cause**
   - `GroqService.chat_stream` yielded error prose (`"Error: AI provider is currently unreachable..."`) inside SSE chunks instead of raising structured errors, contaminating conversation history.
   - `api.ts` converted transient fetch/CORS/timeout/proxy failures into generic `"HEVIKA Cloud (...) is currently unreachable"` without bounded retry/backoff or premature stream disconnect detection.
   - Expired Bearer tokens on `/ai/chat` and `/ai/chat/stream` silently fell back to `"primary_user"` instead of returning `401`.
   - `ChatPage.tsx` swallowed `refreshAIInfo()` failures and cleared prompt input prior to conversation creation.

2. **Files Modified**
   - `backend/app/services/groq_service.py`
   - `backend/app/api/v1/endpoints/auth.py`
   - `backend/app/api/v1/endpoints/ai.py`
   - `frontend/src/services/api.ts`
   - `frontend/src/pages/ChatPage.tsx`
   - `backend/tests/test_ai_chat.py`
   - `frontend/tests/stage2_regression.test.ts`

3. **Exact Implementation**
   - Added `GroqProviderError` and `_classify_http_failure` (`401`, `429`, `503`, `504`); changed `chat_stream` to raise `GroqProviderError` so `/ai/chat/stream` emits structured SSE `error` frames (`code`, `status_code`, `message`).
   - Added `inspect_auth_header` + `get_optional_valid_or_401_user` to return HTTP `401` on invalid/expired Bearer headers.
   - Implemented `CloudRequestError`, `classifyCloudFetchError`, `classifyCloudHttpError`, and `fetchCloudWithRetry` (capped `maxRetries = 2`, exponential backoff, `AbortSignal` safe, `25s`–`30s` cold-start timeouts, zero retry on `400`/`401`/`403`/`404`), plus canonical URL enforcement (`https://hevika-ai.onrender.com`, blocking `api.hevikafunds.in` / `hevika-backend.onrender.com`).
   - Updated `ChatPage.tsx` with explicit `aiStatusError`, Retry action, `Checking AI...` badge state, and preserved input on conversation creation failure.

4. **Tests Performed**
   - `pytest backend/tests/test_ai_chat.py backend/tests/test_ai_status.py backend/tests/test_health.py -v`
   - `npm --prefix frontend test` (error classification, `503` recovery retry cap = 3, zero retries on `401`/abort).

5. **Actual Results**
   - Backend chat/status/health tests: **11/11 passed**.
   - Frontend retry/backoff/classification tests passed.

6. **Remaining Risks**
   - Render cloud runs `eca1c00` until Stage 12 deployment approval; cold starts longer than 3 attempts (~75s) still require user Retry.

7. **Updated Issue Status**
   - `TESTED`

---

## Issue 3: `H-020` — Consistent Cloud, Database, Provider, Model & Auth Status Indicators

1. **Root Cause**
   - `StatusBar.tsx` hardcoded `<span>GROQ: 120B</span>` ignoring active model/provider state.
   - `runtime_manager.rs` marked `ai_ready = true` purely from `GET /health` without verifying Groq provider or model availability.
   - `RuntimeStatusModal.tsx`, `useRuntimeStatus.ts`, and `FloatingAssistantOverlay.tsx` lacked unified visibility into database readiness, provider availability, model readiness, and auth state.

2. **Files Modified**
   - `backend/app/db/database.py`
   - `backend/app/models/responses.py`
   - `backend/app/services/system_service.py`
   - `backend/app/models/ai.py`
   - `backend/app/api/v1/endpoints/ai.py`
   - `frontend/src/types/index.ts`
   - `frontend/src-tauri/src/runtime_manager.rs`
   - `frontend/src/hooks/useRuntimeStatus.ts`
   - `frontend/src/components/StatusBar.tsx`
   - `frontend/src/components/RuntimeStatusModal.tsx`
   - `frontend/src/components/FloatingAssistantOverlay.tsx`
   - `backend/tests/test_ai_chat.py`
   - `backend/tests/test_ai_status.py`
   - `frontend/tests/stage2_regression.test.ts`

3. **Exact Implementation**
   - Added `check_database_health()`, enriched `/health` (`database_ready`, `ai_provider`, `ai_configured`), and enriched `/api/v1/ai/status` (`provider`, `provider_ready`, `database_ready`, `auth_valid`, `auth_status`, `error_code`).
   - Added `CloudManager::probe_cloud_status()` probing `/health` + `/api/v1/ai/status`, removed static ready defaults from Rust `UnifiedRuntimeStatus` and TS `DEFAULT_RUNTIME_STATUS`.
   - Added `reconcileRuntimeStatus`, `formatProviderModelLabel`, `deriveOverallAILabel`, separate DB/Auth/Provider/Model cards in `RuntimeStatusModal.tsx`, and synced overlay warning pills in `FloatingAssistantOverlay.tsx`.

4. **Tests Performed**
   - `cargo test --manifest-path frontend/src-tauri/Cargo.toml --lib`
   - `npm --prefix frontend test`
   - `test_health_and_ai_status_report_granularity`

5. **Actual Results**
   - Rust unit tests: **5/5 passed**.
   - Frontend reconciliation and backend status tests passed.

6. **Remaining Risks**
   - Cloud server does not expose `database_ready` on `/health` until Stage 12 Render deploy; client defaults cleanly to HTTP 200 fallback while gating `ai_ready` on `/api/v1/ai/status`.

7. **Updated Issue Status**
   - `TESTED`

---

## Issue 4: `H-021` — Windows Application Discovery & Launch Failures

1. **Root Cause**
   - `system_intelligence.py` collapsed all `(False, message)` outcomes to HTTP `400 Bad Request`, while `apiService.launchApp` ignored `error.message` and displayed `"Failed to launch application: Bad Request"`.
   - Registry entries lacking `DisplayIcon`/`InstallLocation` were skipped by Start Menu deduplication without upgrading `executable_path`, `App Paths`/UWP Store AUMIDs were not discovered, blank `app_name` could match built-ins, and `WinError 740` (UAC elevation required) lacked `os.startfile` ShellExecute handling.

2. **Files Modified**
   - `backend/app/services/windows_app_service.py`
   - `backend/app/api/v1/endpoints/system_intelligence.py`
   - `frontend/src/services/api.ts`
   - `backend/tests/test_module2_application_intelligence.py`

3. **Exact Implementation**
   - Implemented `AppLaunchOutcome`, `_clean_registry_path`, `_scan_app_paths`, `_scan_uwp_apps`, Start Menu `.lnk` executable upgrades for icon-less Registry records, and `_is_allowlisted_executable` / `UWP_APPSFOLDER_RE` validation.
   - Mapped errors accurately (`400` malformed/blank/injection/extension, `403` permission disabled / un-allowlisted path / UAC declined `1223`, `404` missing executable/not found, `WinError 740` -> `os.startfile` elevation or `409 Conflict`).

4. **Tests Performed**
   - `pytest backend/tests/test_module2_application_intelligence.py -v` (18 tests).
   - Host Windows runtime probe of `WindowsAppService.discover_installed_applications(force_refresh=True)`.

5. **Actual Results**
   - `test_module2_application_intelligence.py`: **18/18 passed**.
   - Host runtime discovery: **171 apps** (`start_menu: 98`, `registry: 64`, `builtin: 9`, `164` resolved launch targets).

6. **Remaining Risks**
   - Interactive UAC `WinError 740` consent requires an active interactive Windows desktop session.

7. **Updated Issue Status**
   - `TESTED`

---

## Issue 5: `H-022` — Incorrect `UI Placeholder` Labels Across Functional Modules

1. **Root Cause**
   - `frontend/src/components/SectionHeader.tsx` defaulted `badge = 'UI Placeholder'` and `phase = 'Phase 1 Foundation'`, labeling 9 functional pages as placeholders.

2. **Files Modified**
   - `frontend/src/components/SectionHeader.tsx`
   - `frontend/src/pages/BrowserPage.tsx`
   - `frontend/src/pages/EmailPage.tsx`
   - `frontend/tests/stage2_regression.test.ts`

3. **Exact Implementation**
   - Updated `SectionHeader` defaults to `'Live Module'` and `'Production Runtime'`, while explicitly marking `BrowserPage.tsx` and `EmailPage.tsx` with `badge="Incomplete • Planned"`, `phase="Roadmap Preview"`, and `<PlaceholderCard />`.

4. **Tests Performed**
   - `npm --prefix frontend test` + `npm --prefix frontend run build`.

5. **Actual Results**
   - `5/5` frontend unit tests passed; `tsc -b && vite build` passed (1,623 modules).

6. **Remaining Risks**
   - Visual verification inside running Tauri desktop window deferred to Stage 3/9.

7. **Updated Issue Status**
   - `TESTED`
