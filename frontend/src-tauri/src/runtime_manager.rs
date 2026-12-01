use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

// Global status cache
static CURRENT_STATUS: Mutex<Option<UnifiedRuntimeStatus>> = Mutex::new(None);
static IS_INITIALIZING: AtomicBool = AtomicBool::new(false);
static LAST_WAKE_EVENT_ID: AtomicU64 = AtomicU64::new(0);

pub const CLOUD_API_URL: &str = "https://hevika-ai.onrender.com";
pub const BACKEND_BASE_URL: &str = "http://127.0.0.1:8000";
const DEFAULT_CLOUD_MODEL: &str = "openai/gpt-oss-120b";

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct UnifiedRuntimeStatus {
    pub desktop: String,
    pub cloud_connected: bool,
    pub cloud_status: String, // "ready" | "offline" | "checking"
    pub cloud_api_url: String,
    pub backend: String, // "starting" | "ready" | "offline" | "error"
    pub backend_pid: Option<u32>,
    pub model_name: String,
    pub ai_ready: bool,
    pub status_message: String,
    pub error_details: Option<String>,
    pub can_retry: bool,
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
            model_name: DEFAULT_CLOUD_MODEL.into(),
            ai_ready: false,
            status_message: "Initializing HEVIKA local agent and cloud link...".into(),
            error_details: None,
            can_retry: false,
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

pub struct CloudManager;

impl CloudManager {
    /// Verify HEVIKA Cloud API availability via HTTPS health probe.
    pub async fn is_reachable() -> bool {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_millis(3500))
            .build();

        if let Ok(c) = client {
            if let Ok(res) = c.get(format!("{}/health", CLOUD_API_URL)).send().await {
                return res.status().is_success();
            }
        }
        false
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

        // Step 2: Check HEVIKA Cloud API availability (https://hevika-ai.onrender.com)
        status.status_message = "Connecting to HEVIKA Cloud AI...".into();
        Self::update_status(Some(&app), status.clone());

        let cloud_ok = CloudManager::is_reachable().await;
        status.cloud_connected = cloud_ok;
        if cloud_ok {
            RuntimeLogger::log(
                "RUNTIME",
                &format!("Connected to HEVIKA Cloud ({}).", CLOUD_API_URL),
            );
            status.cloud_status = "ready".into();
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
                status.error_details = Some(format!(
                    "Unable to reach HEVIKA Cloud at {}. Check internet connectivity.",
                    CLOUD_API_URL
                ));
            }
        }

        // Step 3: Overall Readiness
        status.ai_ready = backend_healthy && cloud_ok;
        if status.ai_ready {
            status.status_message = "HEVIKA Cloud & Local Agent Ready.".into();
        } else if backend_healthy && !cloud_ok {
            status.status_message = "Cloud AI offline. Local Windows assistant active.".into();
        } else if !backend_healthy && cloud_ok {
            status.status_message = "Local agent offline. Cloud AI available.".into();
        } else {
            status.status_message = "Services offline. Check connectivity and retry.".into();
        }

        Self::update_status(Some(&app), status);
        IS_INITIALIZING.store(false, Ordering::SeqCst);
    }

    /// Continuous background monitor for local agent health, cloud reachability, and wake-word triggers
    pub fn start_continuous_monitor(app: AppHandle) {
        // 1. Fast wake-word trigger watcher (local loopback only, minimal overhead)
        let app_for_wake = app.clone();
        tauri::async_runtime::spawn(async move {
            let client = reqwest::Client::builder()
                .timeout(Duration::from_millis(600))
                .build()
                .unwrap_or_default();

            loop {
                tokio::time::sleep(Duration::from_millis(750)).await;
                if let Ok(res) = client
                    .get(format!("{}/api/v1/assistant/state", BACKEND_BASE_URL))
                    .send()
                    .await
                {
                    if let Ok(json) = res.json::<serde_json::Value>().await {
                        if let Some(ev_id) = json.get("wake_event_id").and_then(|v| v.as_u64()) {
                            let prev = LAST_WAKE_EVENT_ID.load(Ordering::SeqCst);
                            if ev_id > prev {
                                LAST_WAKE_EVENT_ID.store(ev_id, Ordering::SeqCst);
                                if prev > 0 || json.get("state").and_then(|s| s.as_str()) == Some("listening") {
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

        // 2. Service health monitor every 15 seconds (cloud + local agent recovery)
        tauri::async_runtime::spawn(async move {
            RuntimeLogger::log("RUNTIME", "Background continuous runtime health monitor started.");
            loop {
                tokio::time::sleep(Duration::from_secs(15)).await;

                if IS_INITIALIZING.load(Ordering::SeqCst) {
                    continue;
                }

                let mut current = Self::get_status();

                let backend_alive = crate::backend::is_backend_alive().await;
                if backend_alive {
                    current.backend = "ready".into();
                } else {
                    current.backend = "offline".into();
                    RuntimeLogger::log(
                        "RUNTIME",
                        "Local Windows Agent health failed during monitoring. Attempting recovery...",
                    );
                    crate::backend::start_or_verify_backend(&app).await;
                    if crate::backend::is_backend_alive().await {
                        current.backend = "ready".into();
                    }
                }

                let cloud_ok = CloudManager::is_reachable().await;
                current.cloud_connected = cloud_ok;
                current.cloud_status = if cloud_ok { "ready".into() } else { "offline".into() };

                current.ai_ready = current.backend == "ready" && cloud_ok;
                if current.ai_ready {
                    current.status_message = "HEVIKA Cloud & Local Agent Ready.".into();
                    current.error_details = None;
                } else if current.backend == "ready" && !cloud_ok {
                    current.status_message = "Cloud AI offline. Local Windows controls remain active.".into();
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
