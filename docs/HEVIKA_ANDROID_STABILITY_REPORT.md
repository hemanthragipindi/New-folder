# HEVIKA AI — Android Companion Stability & Hardening Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Android Companion Hardening, Desktop Device Linking & Backend Integration  
**Issue ID:** `H-028`  
**Workspace:** `mobile/` (`ai.hevika.companion`, version `0.5.0`, `versionCode: 1`)

---

## 1. Executive Summary

Stage 7 transformed the HEVIKA Android Companion from a standalone email/password client with an offline bypass and fake simulated messages into an architecture-aligned WhatsApp Web-style Desktop-linked companion:

- Removed [`AuthLoginScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/AuthLoginScreen.tsx) completely, eliminated standalone email/password login and registration flows from Android, removed `"Continue Offline"` / `"Open Offline Mode"` auth bypasses in [`App.tsx`](file:///A:/New%20folder/mobile/App.tsx), and stripped the hardcoded fake `msg_welcome` chat message seed in [`ChatScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/ChatScreen.tsx).
- Replaced misleading default `isOnline = true` states across [`HomeScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/HomeScreen.tsx), [`ChatScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/ChatScreen.tsx), [`TasksScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/TasksScreen.tsx), and [`WorkflowsScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/WorkflowsScreen.tsx) with honest initial `false` states resolved asynchronously by `mobileApi.probeConnection()`.
- Replaced simulated `"Listening to your voice..."` / `"Thinking..."` / `"Speaking..."` fake voice orb copy in `HomeScreen.tsx` with honest labeling routing to `Chat` while preserving [`voiceService`](file:///A:/New%20folder/mobile/src/services/voice.ts) timer cancellation stability.
- Hardened startup routing in [`startup.ts`](file:///A:/New%20folder/mobile/src/services/startup.ts) so unlinked or revoked devices deterministically land on `'link_desktop'`, whereas linked devices with valid local `hvk_dev_` credentials launch offline into `'home'` without crashing even if the server or SecureStore experiences transient or corruption errors.

---

## 2. Startup & Lifecycle Flow

```
Cold Boot -> Expo SecureStore Adapter Initialization
  ├─ CorruptStorageError -> Preserve local pending state safely, warn user, route to 'link_desktop'
  ├─ Legacy Cloud Account Keys Found -> Purged cleanly in loadStoredCredentials()
  ├─ No Linked Device Token -> Route to 'link_desktop' (LinkDesktopScreen)
  └─ Linked Device Token Present (isPaired + deviceId + authToken)
       ├─ Offline / Network Timeout -> Trust stored Keystore token locally, route to 'home'
       ├─ Online & GET /api/v1/pairing/device 200 Active -> Route to 'home'
       └─ Online & HTTP 401/403 (AuthenticationExpiredOrRevokedError)
            -> Clear device credentials in Keystore, emit revokedNotice, route to 'link_desktop'
```

On foreground `AppState` `'active'` transitions inside [`App.tsx`](file:///A:/New%20folder/mobile/App.tsx), `verifyDeviceLinkOnResume()` executes `mobileApi.getDeviceInfo()`, ensuring Desktop-side revocations terminate mobile companion access cleanly on next foreground focus.

---

## 3. Crash-Resilience & Verification Scope

| Check | Result | Notes |
| :--- | :--- | :--- |
| TypeScript check (`npm --prefix mobile run check`) | Passed (`exit 0`) | Verified across all updated TSX/TS modules including `expo-camera` and `App.tsx`. |
| Mobile unit & security tests (`npm --prefix mobile test`) | Passed (`39/39`) | Includes startup resilience, corrupt Keystore recovery, legacy bypass block, revocation wipe, and Stage 7 source integrity checks. |
| Physical/Emulator ADB boot & `logcat` | **Not Run (Blocked by Hardware)** | `adb devices -l` empty; `emulator.exe` absent on host. Recorded accurately in `HEVIKA_ANDROID_DEVICE_TEST_REPORT.md`. |
