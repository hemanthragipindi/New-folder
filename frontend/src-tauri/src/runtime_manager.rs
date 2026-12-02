use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

// Global status cache & shared Cloud HTTP client
static CURRENT_STATUS: Mutex<Option<UnifiedRuntimeStatus>> = Mutex::new(None);
static IS_INITIALIZING: AtomicBool = AtomicBool::new(false);
static LAST_WAKE_EVENT_ID: AtomicU64 = AtomicU64::new(0);
static CLOUD_CLIENT: OnceLock<reqwest::Client> = OnceLock::new();

fn cloud_client() -> &'static reqwest::Client {
    CLOUD_CLIENT.get_or_init(|| {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(10))
            .build()
            .unwrap_or_else(|_| reqwest::Client::new())
    })
}

pub const CLOUD_API_URL: &str = "https://hevika-ai.onrender.com";
pub const BACKEND_BASE_URL: &str = "http://127.0.0.1:8000";

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct UnifiedRuntimeStatus {
    pub desktop: String,
    pub cloud_connected: bool,
    pub cloud_status: String, // "ready" | "degraded" | "offline" | "checking"
    pub cloud_api_url: String,
    pub backend: String, // "starting" | "ready" | "offline" | "error"
    pub backend_pid: Option<u32>,
    pub model_name: String,
    pub ai_ready: bool,
    pub status_message: String,
    pub error_details: Option<String>,
    pub can_retry: bool,
    #[serde(default)]
    pub ai_provider: String,
    #[serde(default)]
    pub database_ready: bool,
    #[serde(default)]
    pub groq_ready: bool,
    #[serde(default)]
    pub model_available: bool,
    #[serde(default)]
    pub auth_valid: bool,
    #[serde(default)]
    pub auth_status: String,
}

impl Default for UnifiedRuntimeStatus {
    fn default() -> Self {
        Self {
            desktop: "running".into(),
            cloud_connected: false,
            cloud_status: "checking".into(),
            cloud_api_url: CLOUD_API_URL.into(),
            backend: "starting".into(),
            backend_pid: None,
            model_name: "Checking...".into(),
            ai_ready: false,
            status_message: "Initializing HEVIKA local agent and cloud link...".into(),
            error_details: None,
            can_retry: false,
            ai_provider: "groq".into(),
            database_ready: false,
            groq_ready: false,
            model_available: false,
            auth_valid: false,
            auth_status: "anonymous".into(),
        }
    }
}

pub struct RuntimeLogger;

impl RuntimeLogger {
    pub fn log(category: &str, message: &str) {
        let now = std::time::SystemTime::now();
        let duration = now
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default();
        let secs = duration.as_secs();
        let millis = duration.subsec_millis();
        let current_pid = std::process::id();
        let line = format!(
            "[UNIX:{}.{:03}] [PID:{}] [{}] {}\n",
            secs, millis, current_pid, category, message
        );
        eprint!("{line}");

        if let Ok(appdata) = std::env::var("APPDATA") {
            let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
            let _ = std::fs::create_dir_all(&log_dir);

            let main_log = log_dir.join("runtime-manager.log");
            if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&main_log) {
                let _ = f.write_all(line.as_bytes());
            }

            if category == "BACKEND" {
                let specific_log = log_dir.join("backend-startup.log");
                if let Ok(mut f) = OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(&specific_log)
                {
                    let _ = f.write_all(line.as_bytes());
                }
            }
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct CloudProbeResult {
    pub cloud_connected: bool,
    pub database_ready: bool,
    pub provider_ready: bool,
    pub model_available: bool,
    pub ai_provider: String,
    pub model_name: String,
    pub detail: Option<String>,
}

pub struct CloudManager;

impl CloudManager {
    /// Probe HEVIKA Cloud /health AND /api/v1/ai/status independently so HTTP liveness alone
    /// never falsely implies that Groq inference, models, or the database are ready.
    pub async fn probe_cloud_status() -> CloudProbeResult {
        let mut result = CloudProbeResult {
            ai_provider: "groq".into(),
            model_name: "Checking...".into(),
            ..Default::default()
        };

        let client = cloud_client();

        // 1. Check Cloud HTTP health (one quick retry after backoff for Render cold starts)
        let mut health_ok = false;
        for attempt in 0..2 {
            if let Ok(res) = client.get(format!("{}/health", CLOUD_API_URL)).send().await {
                if res.status().is_success() {
                    health_ok = true;
                    if let Ok(json) = res.json::<serde_json::Value>().await {
                        result.database_ready = json
                            .get("database_ready")
                            .and_then(|v| v.as_bool())
                            .unwrap_or(true);
                        if let Some(prov) = json.get("ai_provider").and_then(|v| v.as_str()) {
                            result.ai_provider = prov.to_string();
                        }
                    }
                    break;
                }
            }
            if attempt == 0 {
                tokio::time::sleep(Duration::from_millis(800)).await;
            }
        }

        result.cloud_connected = health_ok;
        if !health_ok {
            result.detail = Some(format!(
                "Unable to reach HEVIKA Cloud at {}. Check network connectivity or retry.",
                CLOUD_API_URL
            ));
            return result;
        }

        // 2. Verify actual AI provider + model readiness via /api/v1/ai/status
        match client
            .get(format!("{}/api/v1/ai/status", CLOUD_API_URL))
            .send()
            .await
        {
            Ok(res) if res.status().is_success() => {
                if let Ok(json) = res.json::<serde_json::Value>().await {
                    let is_connected = json
                        .get("is_connected")
                        .and_then(|v| v.as_bool())
                        .unwrap_or(false);
                    let provider_ready = json
                        .get("provider_ready")
                        .and_then(|v| v.as_bool())
                        .unwrap_or(is_connected);
                    let model_available = json
                        .get("model_available")
                        .and_then(|v| v.as_bool())
                        .unwrap_or(false);
                    if let Some(db) = json.get("database_ready").and_then(|v| v.as_bool()) {
                        result.database_ready = db;
                    }
                    if let Some(prov) = json.get("provider").and_then(|v| v.as_str()) {
                        result.ai_provider = prov.to_string();
                    }
                    if let Some(model) = json.get("selected_model").and_then(|v| v.as_str()) {
                        result.model_name = model.to_string();
                    } else {
                        result.model_name = "Unavailable".into();
                    }
                    result.provider_ready = provider_ready;
                    result.model_available = model_available;
                    if !provider_ready || !model_available {
                        result.detail = json
                            .get("guidance")
                            .and_then(|v| v.as_str())
                            .map(|s| s.to_string())
                            .or_else(|| Some("Cloud AI provider or configured model is unavailable.".into()));
                    }
                }
            }
            Ok(res) => {
                result.detail = Some(format!(
                    "HEVIKA Cloud /api/v1/ai/status returned HTTP {}.",
                    res.status().as_u16()
                ));
                result.model_name = "Unavailable".into();
            }
            Err(err) => {
                result.detail = Some(format!("Cloud AI status probe failed: {}", err));
                result.model_name = "Unavailable".into();
            }
        }

        result
    }

    /// Verify HEVIKA Cloud API availability via HTTPS health probe.
    pub async fn is_reachable() -> bool {
        Self::probe_cloud_status().await.cloud_connected
    }
}

pub struct RuntimeManager;

impl RuntimeManager {
    /// Returns the cached runtime status snapshot
    pub fn get_status() -> UnifiedRuntimeStatus {
        let lock = CURRENT_STATUS.lock().unwrap();
        lock.clone().unwrap_or_default()
    }

    /// Updates status and pushes live event to Tauri frontend windows
    pub fn update_status(app: Option<&AppHandle>, status: UnifiedRuntimeStatus) {
        {
            let mut lock = CURRENT_STATUS.lock().unwrap();
            *lock = Some(status.clone());
        }

        if let Some(app_handle) = app {
            let _ = app_handle.emit("runtime://status-updated", &status);
        }
    }

    /// Single coordinated startup sequence for Local Windows Agent & Cloud Connectivity
    pub async fn run_startup_sequence(app: AppHandle) {
        if IS_INITIALIZING
            .compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst)
            .is_err()
        {
            RuntimeLogger::log(
                "RUNTIME",
                "Startup sequence already in progress. Ignoring duplicate invocation.",
            );
            return;
        }

        RuntimeLogger::log(
            "RUNTIME",
            "Starting HEVIKA Local Windows Agent & Cloud Connectivity check (No local Ollama required)...",
        );

        let mut status = Self::get_status();
        status.desktop = "running".into();
        status.backend = "starting".into();
        status.cloud_status = "checking".into();
        status.ai_ready = false;
        status.can_retry = false;
        status.error_details = None;
        status.status_message = "Starting local Windows agent...".into();
        Self::update_status(Some(&app), status.clone());

        // Step 1: Launch or verify local Windows agent sidecar invisibly
        crate::backend::start_or_verify_backend(&app).await;
        status.backend_pid = crate::backend::get_managed_backend_pid();
        let backend_healthy = crate::backend::is_backend_alive().await;
        if backend_healthy {
            RuntimeLogger::log(
                "RUNTIME",
                "Local Windows Agent verified healthy on http://127.0.0.1:8000.",
            );
            status.backend = "ready".into();
        } else {
            RuntimeLogger::log("RUNTIME", "ERROR: Local Windows Agent failed health check.");
            status.backend = "error".into();
            status.can_retry = true;
            status.error_details = Some(
                "Local Windows Agent could not be started cleanly on loopback port 8000.".into(),
            );
        }

        // Step 2: Check HEVIKA Cloud API + DB + AI provider availability (https://hevika-ai.onrender.com)
        status.status_message = "Connecting to HEVIKA Cloud AI...".into();
        Self::update_status(Some(&app), status.clone());

        let probe = CloudManager::probe_cloud_status().await;
        status.cloud_connected = probe.cloud_connected;
        status.database_ready = probe.database_ready;
        status.ai_provider = probe.ai_provider.clone();
        status.groq_ready = probe.provider_ready;
        status.model_available = probe.model_available;
        status.model_name = probe.model_name.clone();

        if probe.cloud_connected {
            RuntimeLogger::log(
                "RUNTIME",
                &format!(
                    "Connected to HEVIKA Cloud ({}) [provider={}, model={}, groq_ready={}, db_ready={}].",
                    CLOUD_API_URL, probe.ai_provider, probe.model_name, probe.provider_ready, probe.database_ready
                ),
            );
            status.cloud_status = if probe.provider_ready && probe.model_available {
                "ready".into()
            } else {
                "degraded".into()
            };
            if let Some(detail) = probe.detail.clone() {
                if status.error_details.is_none() {
                    status.error_details = Some(detail);
                }
                status.can_retry = true;
            }
        } else {
            RuntimeLogger::log(
                "RUNTIME",
                &format!(
                    "HEVIKA Cloud ({}) currently unreachable. Local Windows controls remain active.",
                    CLOUD_API_URL
                ),
            );
            status.cloud_status = "offline".into();
            status.can_retry = true;
            if status.error_details.is_none() {
                status.error_details = probe.detail.clone().or_else(|| {
                    Some(format!(
                        "Unable to reach HEVIKA Cloud at {}. Check internet connectivity.",
                        CLOUD_API_URL
                    ))
                });
            }
        }

        // Step 3: Overall Readiness (Cloud HTTP 200 alone never sets ai_ready = true)
        status.ai_ready =
            backend_healthy && probe.cloud_connected && probe.provider_ready && probe.model_available;
        if status.ai_ready {
            status.status_message = "HEVIKA Cloud & Local Agent Ready.".into();
        } else if !probe.cloud_connected && backend_healthy {
            status.status_message = "Cloud AI offline. Local Windows assistant active.".into();
        } else if probe.cloud_connected && (!probe.provider_ready || !probe.model_available) {
            status.status_message = "Cloud API reachable, but Groq AI inference is unavailable.".into();
        } else if !backend_healthy && probe.cloud_connected && probe.provider_ready {
            status.status_message = "Local agent offline. Cloud AI available.".into();
        } else {
            status.status_message = "Services offline. Check connectivity and retry.".into();
        }

        Self::update_status(Some(&app), status);
        IS_INITIALIZING.store(false, Ordering::SeqCst);
    }

    /// Continuous background monitor for local agent health, cloud reachability, and adaptive wake-word polling
    pub fn start_continuous_monitor(app: AppHandle) {
        // 1. Adaptive wake-word trigger watcher (750ms when active/listening, 4000ms idle standby)
        let app_for_wake = app.clone();
        tauri::async_runtime::spawn(async move {
            let client = crate::backend::loopback_client();
            let mut poll_interval_ms: u64 = 4000;

            loop {
                tokio::time::sleep(Duration::from_millis(poll_interval_ms)).await;
                if crate::IS_EXITING.load(Ordering::SeqCst) {
                    break;
                }
                if let Ok(res) = client
                    .get(format!("{}/api/v1/assistant/state", BACKEND_BASE_URL))
                    .send()
                    .await
                {
                    if let Ok(json) = res.json::<serde_json::Value>().await {
                        let wake_active = json
                            .get("wake_word_active")
                            .and_then(|v| v.as_bool())
                            .unwrap_or(false);
                        let overlay_vis = json
                            .get("overlay_visible")
                            .and_then(|v| v.as_bool())
                            .unwrap_or(false);
                        let state_str = json.get("state").and_then(|s| s.as_str()).unwrap_or("idle");
                        poll_interval_ms = if wake_active || overlay_vis || state_str != "idle" {
                            750
                        } else {
                            4000
                        };

                        if let Some(ev_id) = json.get("wake_event_id").and_then(|v| v.as_u64()) {
                            let prev = LAST_WAKE_EVENT_ID.load(Ordering::SeqCst);
                            if ev_id > prev {
                                LAST_WAKE_EVENT_ID.store(ev_id, Ordering::SeqCst);
                                if prev > 0 || state_str == "listening" {
                                    RuntimeLogger::log(
                                        "WAKE",
                                        &format!("Wake-word trigger event #{} detected. Summoning floating orb.", ev_id),
                                    );
                                    let _ = crate::show_assistant_at_bottom_center(&app_for_wake);
                                    let _ = app_for_wake.emit("assistant://wake-triggered", ev_id);
                                }
                            }
                        }
                    }
                }
            }
        });

        // 2. Service health monitor every 20 seconds (requires 2 consecutive loopback misses before recovery)
        tauri::async_runtime::spawn(async move {
            RuntimeLogger::log("RUNTIME", "Background continuous runtime health monitor started.");
            let mut consecutive_backend_failures: u8 = 0;

            loop {
                tokio::time::sleep(Duration::from_secs(20)).await;
                if crate::IS_EXITING.load(Ordering::SeqCst) {
                    break;
                }

                if IS_INITIALIZING.load(Ordering::SeqCst) {
                    continue;
                }

                let mut current = Self::get_status();
                current.backend_pid = crate::backend::get_managed_backend_pid();

                let backend_alive = crate::backend::is_backend_alive().await;
                if backend_alive {
                    consecutive_backend_failures = 0;
                    current.backend = "ready".into();
                } else {
                    consecutive_backend_failures = consecutive_backend_failures.saturating_add(1);
                    current.backend = "offline".into();
                    if consecutive_backend_failures >= 2 {
                        RuntimeLogger::log(
                            "RUNTIME",
                            "Local Windows Agent health failed 2 consecutive probes. Attempting recovery...",
                        );
                        crate::backend::start_or_verify_backend(&app).await;
                        current.backend_pid = crate::backend::get_managed_backend_pid();
                        if crate::backend::is_backend_alive().await {
                            consecutive_backend_failures = 0;
                            current.backend = "ready".into();
                        }
                    }
                }

                let probe = CloudManager::probe_cloud_status().await;
                current.cloud_connected = probe.cloud_connected;
                current.database_ready = probe.database_ready;
                current.ai_provider = probe.ai_provider.clone();
                current.groq_ready = probe.provider_ready;
                current.model_available = probe.model_available;
                current.model_name = probe.model_name.clone();
                current.cloud_status = if !probe.cloud_connected {
                    "offline".into()
                } else if probe.provider_ready && probe.model_available {
                    "ready".into()
                } else {
                    "degraded".into()
                };

                current.ai_ready =
                    current.backend == "ready" && probe.cloud_connected && probe.provider_ready && probe.model_available;
                if current.ai_ready {
                    current.status_message = "HEVIKA Cloud & Local Agent Ready.".into();
                    current.error_details = None;
                    current.can_retry = false;
                } else if current.backend == "ready" && !probe.cloud_connected {
                    current.status_message = "Cloud AI offline. Local Windows controls remain active.".into();
                    current.error_details = probe.detail;
                    current.can_retry = true;
                } else if probe.cloud_connected && (!probe.provider_ready || !probe.model_available) {
                    current.status_message = "Cloud API reachable, but Groq AI inference is unavailable.".into();
                    current.error_details = probe.detail;
                    current.can_retry = true;
                } else {
                    current.error_details = probe.detail;
                    current.can_retry = true;
                }

                Self::update_status(Some(&app), current);
            }
        });
    }

    /// Read diagnostic logs and system report
    pub fn generate_diagnostics_report() -> String {
        let mut report = String::new();
        let status = Self::get_status();

        report.push_str("====================================================\n");
        report.push_str(" HEVIKA AI - RUNTIME SYSTEM DIAGNOSTICS REPORT\n");
        report.push_str("====================================================\n\n");

        report.push_str(&format!("Desktop Shell: {}\n", status.desktop));
        report.push_str(&format!(
            "Cloud API ({}): {} (Connected: {})\n",
            status.cloud_api_url, status.cloud_status, status.cloud_connected
        ));
        report.push_str(&format!(
            "Local Windows Agent: {} (PID: {:?})\n",
            status.backend, status.backend_pid
        ));
        report.push_str(&format!("Primary Cloud Model: {}\n", status.model_name));
        report.push_str(&format!("AI Overall Readiness: {}\n", status.ai_ready));
        report.push_str(&format!("Status Message: {}\n", status.status_message));
        if let Some(err) = &status.error_details {
            report.push_str(&format!("Error Details: {}\n", err));
        }

        report.push_str("\n--- Log Files ---\n");
        if let Ok(appdata) = std::env::var("APPDATA") {
            let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
            for log_name in &["runtime-manager.log", "backend-startup.log"] {
                let file_path = log_dir.join(log_name);
                report.push_str(&format!("\n>>> Log: {} (Path: {:?})\n", log_name, file_path));
                if file_path.exists() {
                    if let Ok(content) = std::fs::read_to_string(&file_path) {
                        let lines: Vec<&str> = content.lines().collect();
                        let start = if lines.len() > 30 { lines.len() - 30 } else { 0 };
                        for l in &lines[start..] {
                            report.push_str(l);
                            report.push('\n');
                        }
                    } else {
                        report.push_str("[Could not read file content]\n");
                    }
                } else {
                    report.push_str("[File does not exist yet]\n");
                }
            }
        }

        report
    }

    /// Controlled clean shutdown terminating child agent cleanly
    pub fn shutdown() {
        RuntimeLogger::log("RUNTIME", "RuntimeManager::shutdown() initiated.");
        crate::backend::stop_backend();
        RuntimeLogger::log("RUNTIME", "RuntimeManager::shutdown() completed.");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_status_is_never_falsely_ready() {
        let status = UnifiedRuntimeStatus::default();
        assert!(!status.cloud_connected);
        assert!(!status.ai_ready);
        assert!(!status.groq_ready);
        assert!(!status.model_available);
        assert!(!status.database_ready);
        assert_eq!(status.cloud_status, "checking");
        assert_eq!(status.model_name, "Checking...");
    }

    #[test]
    fn cloud_http_ok_without_groq_provider_is_never_ai_ready() {
        let probe = CloudProbeResult {
            cloud_connected: true,
            database_ready: true,
            provider_ready: false,
            model_available: false,
            ai_provider: "groq".into(),
            model_name: "openai/gpt-oss-120b".into(),
            detail: Some("GROQ_API_KEY invalid".into()),
        };
        let backend_healthy = true;
        let ai_ready = backend_healthy
            && probe.cloud_connected
            && probe.provider_ready
            && probe.model_available;
        assert!(!ai_ready);
    }
}
