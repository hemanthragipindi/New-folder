# HEVIKA AI — Android QR Code Scanner & Deep-Link Validation Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Real Camera QR Scanning & Input Safety  
**Files:** [`LinkDesktopScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/LinkDesktopScreen.tsx), [`pairing.ts`](file:///A:/New%20folder/mobile/src/utils/pairing.ts), [`package.json`](file:///A:/New%20folder/mobile/package.json), [`AndroidManifest.xml`](file:///A:/New%20folder/mobile/android/app/src/main/AndroidManifest.xml)

---

## 1. Camera QR Implementation (`expo-camera`)

- Added `expo-camera@~16.0.18` (autolinked cleanly in `:expo` Gradle config alongside Expo SDK 52 and compiled into the release APK).
- Replaced the legacy mock QR text-paste box on initial pairing with [`LinkDesktopScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/LinkDesktopScreen.tsx):
  - Runtime permissions requested transparently via `useCameraPermissions()`.
  - If permission has not been granted and `permission.canAskAgain` is true, displays `"Allow Camera Access"` calling `requestPermission()`.
  - If permanently denied (`!permission.canAskAgain`), offers `"Open Device Settings"` (`Linking.openSettings()`) and `"Use 6-Digit Pairing Code Instead"` without crashing.
  - Renders `<CameraView facing="back" enableTorch={torchOn} barcodeScannerSettings={{ barcodeTypes: ['qr'] }} />` with a visual reticle overlay, torch toggle (`Flash On`/`Flash Off`), **Reset Scanner** control, and synchronous `scanLockedRef` duplicate-scan lock preventing redundant backend `/pairing/request` submissions (respecting the backend `5/60s` rate limit).

---

## 2. QR & Deep-Link Validation Rules ([`pairing.ts`](file:///A:/New%20folder/mobile/src/utils/pairing.ts))

| Rule | Implemented Behavior |
| :--- | :--- |
| Scheme allowlist | Accepts only `hevika://pair?...` and `ai.hevika.companion://pair?...`. Explicitly blocks `http://`, `https://`, `javascript:`, `data:`, `file:`, and arbitrary URIs. |
| Length & host bounds | Rejects empty strings or payloads > `2048` characters; requires host `pair`. |
| Credential & format validation | Enforces `^\d{6}$` for `code`, `token.length >= 8`, and `^[A-Fa-f0-9:]{16,128}$` for optional `fp` SHA-256 certificate fingerprints. |
| Server transport guard | Validates optional `server=` param through `validatePairingServerUrl()`, rejecting embedded URL credentials and external plain HTTP endpoints (`HVK-NET-002`). |
| Stage-6 Subscription Code vs Pairing PIN | `validateManualLinkingCode()` detects `HVK-XXXX-XXXX-...` Stage-6 access codes via `isStage6AccessCodeShape()` and guides the user cleanly instead of submitting an invalid PIN. |

---

## 3. APK Merged Permission Finding

- Source `app.json` and `mobile/android/app/src/main/AndroidManifest.xml` intentionally declare `CAMERA` (and removed unused `RECORD_AUDIO`).
- Inspecting the compiled Stage 7 APK (`81,559,472` bytes) via `aapt2 dump permissions` confirmed `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`, and `SYSTEM_ALERT_WINDOW` were dropped, while `RECORD_AUDIO` still merges transitively from `expo-camera`'s library AAR manifest (`Audio/Video` support inside the `expo-camera` native library), though HEVIKA's JS/TS code never activates video or audio capture.
- **Physical Camera Hardware Test**: **Pending physical Android device** (`adb devices -l` empty; no Android emulator image present on build machine).
