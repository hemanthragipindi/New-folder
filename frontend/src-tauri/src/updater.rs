use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

pub static MANDATORY_UPDATE_LOCKED: AtomicBool = AtomicBool::new(false);

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct UpdateProgressEvent {
    pub stage: String, // "downloading" | "verifying" | "ready" | "installing" | "error"
    pub downloaded_bytes: u64,
    pub total_bytes: Option<u64>,
    pub percent: u8,
    pub message: String,
}

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct VerifiedUpdateArtifact {
    pub installer_path: String,
    pub sha256: String,
    pub sha256_verified: bool,
    pub signature_status: String,
    pub signature_verified: bool,
    pub signer_thumbprint: Option<String>,
}

pub fn is_mandatory_locked() -> bool {
    MANDATORY_UPDATE_LOCKED.load(Ordering::SeqCst)
}

pub fn set_mandatory_locked(locked: bool) {
    MANDATORY_UPDATE_LOCKED.store(locked, Ordering::SeqCst);
}

fn parse_version_tuple(v: &str) -> Vec<u32> {
    v.trim()
        .trim_start_matches(['v', 'V'])
        .split(['-', '+'])
        .next()
        .unwrap_or("0")
        .split('.')
        .map(|s| s.parse::<u32>().unwrap_or(0))
        .collect()
}

pub fn is_newer_version(target: &str, current: &str) -> bool {
    let mut a = parse_version_tuple(target);
    let mut b = parse_version_tuple(current);
    let max_len = a.len().max(b.len());
    a.resize(max_len, 0);
    b.resize(max_len, 0);
    a > b
}

pub fn effective_require_signature(requested: bool) -> bool {
    if cfg!(debug_assertions) {
        requested
    } else {
        true
    }
}

pub fn validate_signer_thumbprint(
    expected_thumbprint: Option<&str>,
    actual_thumbprint: Option<&str>,
) -> Result<(), String> {
    if let Some(exp) = expected_thumbprint.map(|t| t.trim().to_uppercase()).filter(|t| !t.is_empty()) {
        let actual_upper = actual_thumbprint.map(|t| t.trim().to_uppercase());
        if actual_upper.as_deref() != Some(exp.as_str()) {
            return Err("Signature verification failed: Signer certificate thumbprint mismatch.".into());
        }
    }
    Ok(())
}

pub fn enforce_artifact_integrity(
    actual_sha256: &str,
    expected_sha256: &str,
    sig_status: &str,
    signer_thumb: Option<&str>,
    expected_thumbprint: Option<&str>,
    require_signature: bool,
) -> Result<bool, String> {
    if !actual_sha256.eq_ignore_ascii_case(expected_sha256.trim()) {
        return Err(format!(
            "Integrity verification failed: SHA-256 mismatch (expected {}, got {}).",
            expected_sha256.trim().to_uppercase(),
            actual_sha256
        ));
    }

    let sig_valid = sig_status.eq_ignore_ascii_case("Valid");
    if effective_require_signature(require_signature) && !sig_valid {
        return Err(format!(
            "Signature verification failed: Installer digital signature status is '{}'. Refusing to install.",
            sig_status
        ));
    }

    validate_signer_thumbprint(expected_thumbprint, signer_thumb)?;
    Ok(sig_valid)
}

fn emit_progress(app: &AppHandle, event: UpdateProgressEvent) {
    let _ = app.emit("update://progress", event);
}

fn is_trusted_update_download_url(url_str: &str) -> bool {
    let trimmed = url_str.trim();
    if let Ok(parsed) = reqwest::Url::parse(trimmed) {
        if parsed.scheme() != "https" {
            return false;
        }
        if let Some(host) = parsed.host_str() {
            let h = host.to_ascii_lowercase();
            return matches!(
                h.as_str(),
                "github.com"
                    | "objects.githubusercontent.com"
                    | "release-assets.githubusercontent.com"
                    | "ai.hevikafunds.in"
                    | "hevika-ai.onrender.com"
                    | "hevika-frontend.onrender.com"
            );
        }
    }
    false
}

fn updates_staging_dir_path() -> PathBuf {
    std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .map(|p| p.join("HEVIKA").join("updates"))
        .unwrap_or_else(|| std::env::temp_dir().join("hevika_updates"))
}

fn updates_staging_dir() -> Result<PathBuf, String> {
    let base = updates_staging_dir_path();
    if !base.exists() {
        fs::create_dir_all(&base).map_err(|e| format!("Failed to create staging dir: {}", e))?;
    }
    Ok(base)
}

fn sanitize_installer_filename(version: &str, url: &str) -> String {
    let from_url = url
        .split('?')
        .next()
        .and_then(|u| u.rsplit('/').next())
        .filter(|s| s.to_lowercase().ends_with(".exe"))
        .map(|s| {
            s.chars()
                .map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_') { c } else { '_' })
                .collect::<String>()
        });

    from_url.unwrap_or_else(|| format!("HEVIKA_AI_{}_x64-setup.exe", version.replace(['/', '\\'], "_")))
}

#[cfg(target_os = "windows")]
fn compute_sha256_and_signature(file_path: &Path) -> Result<(String, String, Option<String>), String> {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x08000000;

    let escaped = file_path.to_string_lossy().replace('\'', "''");
    let script = format!(
        "$p = '{}'; \
         $h = (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash; \
         $sig = Get-AuthenticodeSignature -LiteralPath $p; \
         $thumb = if ($sig.SignerCertificate) {{ $sig.SignerCertificate.Thumbprint }} else {{ '' }}; \
         [PSCustomObject]@{{ sha256 = $h; status = [string]$sig.Status; thumbprint = $thumb }} | ConvertTo-Json -Compress",
        escaped
    );

    let output = Command::new("powershell.exe")
        .creation_flags(CREATE_NO_WINDOW)
        .args(["-NoProfile", "-NonInteractive", "-Command", &script])
        .output()
        .map_err(|e| format!("Failed to invoke Windows verification service: {}", e))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return Err(format!("Verification failed: {}", stderr.trim()));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let parsed: serde_json::Value = serde_json::from_str(stdout.trim())
        .map_err(|e| format!("Failed to parse verification result: {} ({})", e, stdout.trim()))?;

    let sha256 = parsed["sha256"].as_str().unwrap_or("").to_uppercase();
    let sig_status = parsed["status"].as_str().unwrap_or("Unknown").to_string();
    let thumb = parsed["thumbprint"]
        .as_str()
        .map(|s| s.trim().to_uppercase())
        .filter(|s| !s.is_empty());

    Ok((sha256, sig_status, thumb))
}

#[cfg(not(target_os = "windows"))]
fn compute_sha256_and_signature(_file_path: &Path) -> Result<(String, String, Option<String>), String> {
    Err("Windows Authenticode verification is only supported on Windows.".into())
}

pub async fn download_and_verify_installer(
    app: &AppHandle,
    download_url: String,
    expected_sha256: String,
    target_version: String,
    expected_thumbprint: Option<String>,
    require_signature: bool,
) -> Result<VerifiedUpdateArtifact, String> {
    let current_ver = env!("CARGO_PKG_VERSION");
    if !is_newer_version(&target_version, current_ver) {
        return Err(format!(
            "Security block: Update version '{}' is not newer than installed '{}'. Downgrades are prohibited.",
            target_version, current_ver
        ));
    }

    if !is_trusted_update_download_url(&download_url) {
        return Err("Security block: Installer download URL must use HTTPS on an approved HEVIKA release domain.".into());
    }

    let expected_hash = expected_sha256.trim().to_uppercase();
    if expected_hash.len() != 64 || !expected_hash.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("Update verification failed: Server release manifest is missing a valid SHA-256 checksum.".into());
    }

    let staging = updates_staging_dir()?;
    let filename = sanitize_installer_filename(&target_version, &download_url);
    let dest_path = staging.join(&filename);
    let part_path = staging.join(format!("{}.part", filename));
    let _ = fs::remove_file(&part_path);

    emit_progress(
        app,
        UpdateProgressEvent {
            stage: "downloading".into(),
            downloaded_bytes: 0,
            total_bytes: None,
            percent: 0,
            message: format!("Downloading HEVIKA AI v{}...", target_version),
        },
    );

    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(300))
        .build()
        .map_err(|e| format!("HTTP client error: {}", e))?;

    let mut resp = client
        .get(download_url.trim())
        .send()
        .await
        .map_err(|e| format!("Failed to download update: {}", e))?;

    if !resp.status().is_success() {
        return Err(format!("Download failed with HTTP status {}", resp.status()));
    }

    let total_bytes = resp.content_length();
    let mut file = fs::File::create(&part_path)
        .map_err(|e| format!("Could not create staging file: {}", e))?;
    let mut downloaded: u64 = 0;

    while let Some(chunk) = resp
        .chunk()
        .await
        .map_err(|e| format!("Download interrupted: {}", e))?
    {
        file.write_all(&chunk)
            .map_err(|e| format!("Disk write error: {}", e))?;
        downloaded += chunk.len() as u64;
        let percent = match total_bytes {
            Some(total) if total > 0 => ((downloaded.saturating_mul(100)) / total).min(100) as u8,
            _ => 50,
        };
        emit_progress(
            app,
            UpdateProgressEvent {
                stage: "downloading".into(),
                downloaded_bytes: downloaded,
                total_bytes,
                percent,
                message: format!("Downloading HEVIKA AI v{} ({}%)...", target_version, percent),
            },
        );
    }
    drop(file);

    emit_progress(
        app,
        UpdateProgressEvent {
            stage: "verifying".into(),
            downloaded_bytes: downloaded,
            total_bytes,
            percent: 100,
            message: "Verifying SHA-256 checksum and digital signature...".into(),
        },
    );

    let (actual_sha256, sig_status, signer_thumb) = compute_sha256_and_signature(&part_path)?;
    let sig_valid = match enforce_artifact_integrity(
        &actual_sha256,
        &expected_hash,
        &sig_status,
        signer_thumb.as_deref(),
        expected_thumbprint.as_deref(),
        require_signature,
    ) {
        Ok(v) => v,
        Err(err) => {
            let _ = fs::remove_file(&part_path);
            return Err(format!("{} File removed.", err));
        }
    };

    if dest_path.exists() {
        let _ = fs::remove_file(&dest_path);
    }
    fs::rename(&part_path, &dest_path)
        .map_err(|e| format!("Failed to finalize staged installer: {}", e))?;

    emit_progress(
        app,
        UpdateProgressEvent {
            stage: "ready".into(),
            downloaded_bytes: downloaded,
            total_bytes,
            percent: 100,
            message: format!("HEVIKA AI v{} verified and ready to install.", target_version),
        },
    );

    Ok(VerifiedUpdateArtifact {
        installer_path: dest_path.to_string_lossy().to_string(),
        sha256: actual_sha256,
        sha256_verified: true,
        signature_status: sig_status,
        signature_verified: sig_valid,
        signer_thumbprint: signer_thumb,
    })
}

pub fn launch_verified_installer_and_exit(
    app: &AppHandle,
    installer_path: &str,
    expected_sha256: &str,
    require_signature: bool,
) -> Result<(), String> {
    let path = PathBuf::from(installer_path);
    let staging = updates_staging_dir()?;
    let canon_path = fs::canonicalize(&path).map_err(|_| "Staged installer not found.".to_string())?;
    let canon_staging = fs::canonicalize(&staging).map_err(|_| "Staging directory missing.".to_string())?;

    if !canon_path.starts_with(&canon_staging) {
        return Err("Security rejection: Installer path is outside verified staging directory.".into());
    }

    let (actual_sha256, sig_status, signer_thumb) = compute_sha256_and_signature(&canon_path)?;
    enforce_artifact_integrity(
        &actual_sha256,
        expected_sha256,
        &sig_status,
        signer_thumb.as_deref(),
        None,
        require_signature,
    )?;

    emit_progress(
        app,
        UpdateProgressEvent {
            stage: "installing".into(),
            downloaded_bytes: 0,
            total_bytes: None,
            percent: 100,
            message: "Launching verified HEVIKA installer and restarting...".into(),
        },
    );

    crate::IS_EXITING.store(true, Ordering::SeqCst);
    crate::runtime_manager::RuntimeManager::shutdown();

    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        let current_exe = std::env::current_exe()
            .map(|p| p.to_string_lossy().to_string())
            .unwrap_or_default();
        let inst_esc = canon_path.to_string_lossy().replace('\'', "''");
        let exe_esc = current_exe.replace('\'', "''");

        // Run silent/attended NSIS update cleanly (preserving AppData user data) and relaunch HEVIKA
        let ps_cmd = format!(
            "Start-Sleep -Milliseconds 600; \
             $p = Start-Process -FilePath '{}' -ArgumentList '/S' -Wait -PassThru; \
             if (Test-Path '{}') {{ Start-Process -FilePath '{}' }}",
            inst_esc, exe_esc, exe_esc
        );
        Command::new("powershell.exe")
            .creation_flags(CREATE_NO_WINDOW)
            .args(["-NoProfile", "-WindowStyle", "Hidden", "-Command", &ps_cmd])
            .spawn()
            .map_err(|e| format!("Failed to spawn installer process: {}", e))?;
    }

    app.exit(0);
    std::process::exit(0);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_version_comparison_blocks_downgrades() {
        assert!(is_newer_version("0.5.0", "0.4.0"));
        assert!(is_newer_version("v0.4.1", "0.4.0"));
        assert!(!is_newer_version("0.4.0", "0.4.0"));
        assert!(!is_newer_version("0.3.9", "0.4.0"));
    }

    #[test]
    fn test_mandatory_lock_state_toggle() {
        set_mandatory_locked(false);
        assert!(!is_mandatory_locked());
        set_mandatory_locked(true);
        assert!(is_mandatory_locked());
        set_mandatory_locked(false);
    }

    #[test]
    fn test_sha256_and_signature_verification_on_real_file() {
        let dir = std::env::temp_dir().join("hevika_updater_unit_test");
        let _ = fs::create_dir_all(&dir);
        let sample = dir.join("sample.bin");
        fs::write(&sample, b"hevika-integrity-check").unwrap();
        let (sha, sig_status, _thumb) = compute_sha256_and_signature(&sample).unwrap();
        assert_eq!(sha.len(), 64);
        assert_ne!(sig_status.to_lowercase(), "valid");

        // Unsigned binary must be rejected when signature is required
        let unsigned_err = enforce_artifact_integrity(&sha, &sha, &sig_status, None, None, true).unwrap_err();
        assert!(unsigned_err.contains("Signature verification failed"));

        // Tampered binary SHA-256 must be rejected
        let tamper_err = enforce_artifact_integrity(&"0".repeat(64), &sha, "Valid", Some("ABC123"), None, true).unwrap_err();
        assert!(tamper_err.contains("SHA-256 mismatch"));

        // Thumbprint mismatch must be rejected
        let thumb_err = enforce_artifact_integrity(&sha, &sha, "Valid", Some("AAA111"), Some("BBB222"), true).unwrap_err();
        assert!(thumb_err.contains("thumbprint mismatch"));

        // Valid SHA-256 + Valid Authenticode + Matching thumbprint succeeds
        let ok = enforce_artifact_integrity(&sha, &sha, "Valid", Some("bbb222"), Some("BBB222"), true).unwrap();
        assert!(ok);

        let _ = fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_download_url_domain_allowlist_and_staging_dir() {
        assert!(is_trusted_update_download_url("https://github.com/hemanthragipindi/New-folder/releases/download/v1.0.0/setup.exe"));
        assert!(is_trusted_update_download_url("https://objects.githubusercontent.com/abc/setup.exe"));
        assert!(is_trusted_update_download_url("https://ai.hevikafunds.in/setup.exe"));
        assert!(!is_trusted_update_download_url("http://github.com/setup.exe"));
        assert!(!is_trusted_update_download_url("https://evil.example.com/setup.exe"));
        let staging = updates_staging_dir_path();
        assert!(staging.to_string_lossy().to_lowercase().contains("hevika"));
    }
}
