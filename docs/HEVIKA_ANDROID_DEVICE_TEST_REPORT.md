# HEVIKA AI — Android Physical Device & Emulator Test Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Hardware & Runtime Verification Status (`H-028`)  
**Workspace:** `A:\New folder\mobile`

---

## 1. Local Hardware & Emulator Probe Results

| Check | Command Run | Observed Result |
| :--- | :--- | :--- |
| Connected ADB devices | `adb devices -l` | `List of devices attached` (empty — `0` physical phones attached) |
| Android Emulator binary | File check `C:\Users\ADMIN\AppData\Local\Android\Sdk\emulator\emulator.exe` | Absent (`NO_EMULATOR_EXE`; no AVD image available on host) |
| Android SDK Build-Tools & JDK | `ANDROID_HOME`, `JAVA_HOME` (`jdk-17.0.10.7-hotspot`), `build-tools 34.0.0 / 35.0.0 / 36.0.0` | Present and functional (`assembleRelease` succeeded) |

---

## 2. Classification of Verified vs Pending Runtime Checks

> [!WARNING]
> Because neither a physical Android device nor an Android emulator image is connected to this host, **on-device interactive UI and camera hardware execution checks remain unexecuted (`NOT RUN — HARDWARE REQUIRED`)** and are **NOT** claimed as passed.

### A. Verified in Code, Compilation, APK Packaging & Automated Tests
- Cold-start state transitions (`'link_desktop'` vs `'home'`, legacy key purge, corrupt Keystore recovery, offline launch when paired): **Passed** (`npm --prefix mobile test` — `39/39`).
- TypeScript compilation with React Native, Expo SDK 52, and `expo-camera@~16.0.18`: **Passed** (`npm --prefix mobile run check` — `exit 0`).
- Full Android Gradle release compilation, Hermes/Metro JS bundling (`573 modules`), `expo-camera` native Kotlin compilation, Lint Vital release checks, and APK packaging: **Passed** (`.\gradlew.bat assembleRelease` — `BUILD SUCCESSFUL in 8m 8s`, `331 actionable tasks`).
- Merged APK manifest inspection (`aapt2 dump permissions` & `badging`) and APK v2/v3 verification (`apksigner verify --print-certs`): **Passed** (verified below).

### B. Pending Physical Android Device Verification Checklist (ADB Protocol)
Once a physical Android device (`API 24+`, e.g., Android 13/14/15) is connected over USB (`adb devices`):
1. Install APK cleanly: `adb install -r mobile/android/app/build/outputs/apk/release/app-release.apk`.
2. Capture `adb logcat -s ReactNative:V ReactNativeJS:V AndroidRuntime:E ExpoModulesCore:V`.
3. Verify cold launch lands directly on **Link to HEVIKA Desktop** with zero email/password form and zero crash.
4. Exercise **Scan QR Code** runtime camera permission grant + live `CameraView` scan against Windows Desktop **Devices -> Pair Mobile Device** SVG QR.
5. Exercise **Deny -> Don't ask again -> Open Device Settings** camera fallback and **Link with Code** manual 6-digit PIN flow.
6. Exercise **Desktop Approve -> Android Home -> Chat -> Tasks -> Workflows -> Desktop Revoke -> Foreground AppState Resume** immediate session termination back to **Link to HEVIKA Desktop**.
7. Test incoming OS deep-link handling: `adb shell am start -W -a android.intent.action.VIEW -d "hevika://pair?..." ai.hevika.companion`.
8. Document Android hardware device voice capability honestly as **Simulated/Deferred UI Preview** (`HomeScreen` routes orb tap to `Chat`; native Android audio capture/STT/TTS is not yet implemented).
