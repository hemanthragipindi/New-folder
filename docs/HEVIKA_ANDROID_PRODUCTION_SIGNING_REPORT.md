# HEVIKA AI — Website-Only Android Production Signing Report

**Audit & Verification Date:** `2026-12-03`  
**Package ID:** `ai.hevika.companion` (`versionName: "0.5.0"`, `versionCode: 1`)  
**Distribution Channel:** `https://ai.hevikafunds.in/` (Website Direct APK — Google Play Store explicitly out of scope)  
**Issue ID:** `H-027` (`TESTED` — Production-Signed APK Built & Verified Locally; Not Published)  

---

## 1. Existing Production Keystore Inventory (Preserved Untouched)

| Property | Verified Value |
| :--- | :--- |
| **Path** | `C:\secure-certs\hevika-android-release.p12` (`4,440` bytes, modified `2026-12-03 16:16:58` IST) |
| **Alias** | `hevika_release` |
| **Format / Algorithm** | `PKCS12` / `RSA 4096` |
| **Signer DN** | `CN=HEVIKA AI, OU=Mobile Companion, O=HEVIKA, L=Hyderabad, ST=TS, C=IN` |
| **Public Certificate SHA-256** | `1C:BF:BB:98:E0:CA:43:E9:7A:FB:90:D9:3B:FD:D4:82:91:E5:D3:C7:C3:93:42:03:5B:7A:E2:CC:1E:3A:F8:E9` |
| **`mobile/android/keystore.properties`** | Present (gitignored), contains **only** non-secret keys `storeFile` and `keyAlias` |

---

## 2. Production-Signed Release APK Verification (`apksigner` & `verify_android_signing.ps1`)

Executed against the built APK (`BUILD SUCCESSFUL in 1m 14s`):

| Property | Observed Verified Value |
| :--- | :--- |
| **Output Path** | [`A:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk) |
| **File Size** | `81,564,080` bytes (~`77.79 MiB`) |
| **Modified Timestamp** | `2026-12-03 16:27:28` IST |
| **APK File SHA-256** | `6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268` |
| **Package ID / Version** | `ai.hevika.companion`, `versionName: 0.5.0`, `versionCode: 1` |
| **Signature Schemes** | v1: `false`, v2: **`true`**, v3: **`true`** |
| **Signer #1 Certificate DN** | `CN=HEVIKA AI, OU=Mobile Companion, O=HEVIKA, L=Hyderabad, ST=TS, C=IN` (`RSA 4096`) |
| **Signer #1 Cert SHA-256** | `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9` (**Exact Match**) |
| **Debug Signed** | **`False`** |
| **Verifier Exit Code** | **`0`** (`verify_android_signing.ps1 -ApkPath ... -RequireProductionSigned -ExpectedCertSha256 1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9`) |

---

## 3. Verification Script Invocation Fix ([`scripts/build_android_signed.ps1`](file:///a:/New%20folder/scripts/build_android_signed.ps1))

- **Bug Fixed:** Previously used array splatting (`$verifyArgs = @("-RequireProductionSigned"); & $VerifyScript @verifyArgs`), causing PowerShell to bind `"-RequireProductionSigned"` positionally to `$ApkPath`.
- **Repair:** Switched to explicit named parameter hashtable splatting (`$verifyParams = @{ ApkPath = $builtApkPath; RequireProductionSigned = $true; ... }; & $VerifyScript @verifyParams`) where `$builtApkPath` points directly to `mobile\android\app\build\outputs\apk\release\app-release.apk`.
- **Parser Check:** `System.Management.Automation.Language.Parser::ParseFile` reported `PARSE_ERRORS=0`.

---

## 4. Compatibility & Migration Notes

- **Future Updates (`ai.hevika.companion`):** All future website updates built via [`scripts/build_android_signed.ps1`](file:///a:/New%20folder/scripts/build_android_signed.ps1) with `C:\secure-certs\hevika-android-release.p12` share certificate SHA-256 `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9` and upgrade in-place preserving Android Keystore / `SecureStore` credentials and offline sync data.
- **One-Time Migration From Prior Debug `v1.0.0` APK:** Devices still running the older `CN=Android Debug` (`FAC61745...`) website APK must uninstall once before installing this production-signed APK (`6320B6A6...`).
- **Scope Preserved:** APK remains **local / unpublished**; no Git commit/push, release upload, or `releases.json` modification was performed.
