# HEVIKA AI — Signing Credential Management, Security & Backup Strategy

**Scope:** Website-Only Production Signing (`https://ai.hevikafunds.in/`) — Windows Authenticode & Android PKCS#12 Keystore  
**Date:** `2026-12-03`

---

## 1. Repository & Environment Isolation Rules

1. **Git Exclusions Enforced (`.gitignore` & `mobile/android/.gitignore`):**
   - Ignored patterns: `*.pfx`, `*.p12`, `*.key`, `*.pem`, `*.snk`, `*.spc`, `*.pvk`, `*.jks`, `*.keystore`, `keystore.properties`, `mobile/android/keystore.properties`, `certs/`, `android-release-certs/`, `tauri.signing.local.json`, `.env`, `.env.*`.
2. **Never Embedded in Client Bundles or Code:**
   - JavaScript, TypeScript, Vite assets, React Native JS bundles, APKs, and build logs must contain zero store paths, passwords, private keys, or signing tokens.
   - Gradle reads non-secret metadata (`storeFile`, `keyAlias`) from env vars or gitignored `mobile/android/keystore.properties`, and reads `HEVIKA_UPLOAD_STORE_PASSWORD` / `HEVIKA_UPLOAD_KEY_PASSWORD` strictly from temporary process environment variables (`keystore.properties` rejects password keys).
   - Windows release signing reads strictly from `HEVIKA_SIGN_CERT_THUMBPRINT` (Windows Cert Store / HSM / Azure Trusted Signing) or `HEVIKA_SIGN_PFX_PATH` + `HEVIKA_SIGN_PFX_PASSWORD`.
3. **Environment Separation:**
   - **Development / Local Verification:** Android `signingConfigs.debug` (`debug.keystore`); Windows `-AllowUnsigned` staging only (explicitly gated off from production `updater_eligible`).
   - **Production Website Releases:** Strictly trusted CA Authenticode certificate (Windows) + permanent 4096-bit RSA PKCS#12 release keystore (Android) with `-RequireSigned` / `-RequireProductionSigned` / `-PhevikaRequireReleaseSigning=true`.

---

## 2. Encrypted Backup & Recovery Strategy

### Android Production Keystore (Permanent Identity — Critical Asset)
Loss of the Android production keystore permanently breaks in-place upgrades for all existing website APK users under `ai.hevika.companion`.
1. **Primary Workstation Storage:** Store outside the repository (e.g., `C:\secure-certs\hevika-android-release.p12`) with NTFS ACL restricted to the build administrator user.
2. **Offline Redundant Backups (Minimum 2 Locations):**
   - Encrypted archive (e.g., VeraCrypt / BitLocker / AES-256 GPG) stored on an offline hardware drive and in the organization's password manager / secret vault (storing keystore file, keystore password, key alias, and key password separately from Git).
3. **CI/CD Secrets (When Automation Is Enabled):**
   - Store base64-encoded keystore and passwords solely in GitHub Actions Encrypted Environment Secrets behind manual **deployment approval reviewers**, never in workflow files or PR-triggered jobs.
4. **Recovery Drill:**
   - Periodically verify backup readability (`keytool -list -v`) and verify the extracted public certificate SHA-256 matches `release_manifest.json`'s `signature_thumbprint`.

### Windows Authenticode Certificate
1. Prefer **hardware token (EV/OV HSM)** or **cloud KMS / Azure Trusted Signing** so the private key is non-exportable.
2. If using an encrypted `.pfx`, store outside Git with the same NTFS ACL + offline encrypted vault backup and separate passphrase storage.
3. Renew certificates before expiration while ensuring RFC 3161 timestamps (`/tr ... /td SHA256`) are present on every historical release binary so previously distributed installers remain valid post-expiry.
