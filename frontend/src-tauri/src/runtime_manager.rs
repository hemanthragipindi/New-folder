use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

// Global process tracking for Ollama
static OLLAMA_PROCESS: Mutex<Option<Child>> = Mutex::new(None);
static HEVIKA_STARTED_OLLAMA: AtomicBool = AtomicBool::new(false);
static STOP_OLLAMA_ON_EXIT: AtomicBool = AtomicBool::new(false);

// Global status cache
static CURRENT_STATUS: Mutex<Option<UnifiedRuntimeStatus>> = Mutex::new(None);
static IS_INITIALIZING: AtomicBool = AtomicBool::new(false);

const DEFAULT_MODEL: &str = "llama3.2:latest";
const OLLAMA_BASE_URL: &str = "http://127.0.0.1:11434";
pub const BACKEND_BASE_URL: &str = "http://127.0.0.1:8000";

#[derive(Serialize, Deserialize, Clone, Debug)]
pub struct UnifiedRuntimeStatus {
    pub desktop: String,
    pub ollama: String,             // "starting" | "ready" | "offline" | "missing" | "error"
    pub ollama_installed: bool,
    pub ollama_managed: bool,
    pub ollama_path: Option<String>,
    pub backend: String,            // "starting" | "ready" | "offline" | "error"
    pub backend_pid: Option<u32>,
    pub model: String,              // "checking" | "downloading" | "ready" | "missing"
    pub model_name: String,
    pub model_installed: bool,
    pub ai_ready: bool,
    pub status_message: String,
    pub error_details: Option<String>,
    pub can_retry: bool,
    pub stop_ollama_on_exit: bool,
}

impl Default for UnifiedRuntimeStatus {
    fn default() -> Self {
        Self {
            desktop: "running".into(),
            ollama: "starting".into(),
            ollama_installed: false,
            ollama_managed: false,
            ollama_path: None,
            backend: "starting".into(),
            backend_pid: None,
            model: "checking".into(),
            model_name: DEFAULT_MODEL.into(),
            model_installed: false,
            ai_ready: false,
            status_message: "Initializing HEVIKA runtime services...".into(),
            error_details: None,
            can_retry: false,
            stop_ollama_on_exit: false,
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
        let line = format!("[UNIX:{}.{:03}] [PID:{}] [{}] {}\n", secs, millis, current_pid, category, message);
        eprint!("{line}");

        if let Ok(appdata) = std::env::var("APPDATA") {
            let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
            let _ = std::fs::create_dir_all(&log_dir);

            // Log to runtime-manager.log
            let main_log = log_dir.join("runtime-manager.log");
            if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&main_log) {
                let _ = f.write_all(line.as_bytes());
            }

            // Also mirror to specific category log
            let cat_file = match category {
                "OLLAMA" => Some("ollama.log"),
                "BACKEND" => Some("backend-startup.log"),
                _ => None,
            };

            if let Some(cf) = cat_file {
                let specific_log = log_dir.join(cf);
                if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&specific_log) {
                    let _ = f.write_all(line.as_bytes());
                }
            }
        }
    }
}

pub struct OllamaManager;

impl OllamaManager {
    /// Check whether the Ollama HTTP API is reachable and returns HTTP 200
    pub async fn is_alive() -> bool {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_millis(800))
            .build();

        if let Ok(c) = client {
            if let Ok(res) = c.get(format!("{}/api/version", OLLAMA_BASE_URL)).send().await {
                return res.status().is_success();
            }
            // Fallback check to /api/tags
            if let Ok(res) = c.get(format!("{}/api/tags", OLLAMA_BASE_URL)).send().await {
                return res.status().is_success();
            }
        }
        false
    }

    /// Detect installed Ollama executable paths on Windows
    pub fn find_executable() -> Option<PathBuf> {
        let mut candidates = Vec::new();

        // 1. Check LOCALAPPDATA / Programs / Ollama / ollama.exe
        if let Ok(local_app_data) = std::env::var("LOCALAPPDATA") {
            candidates.push(PathBuf::from(&local_app_data).join("Programs").join("Ollama").join("ollama.exe"));
            candidates.push(PathBuf::from(&local_app_data).join("Ollama").join("ollama.exe"));
        }

        // 2. Check Program Files
        if let Ok(pf) = std::env::var("ProgramFiles") {
            candidates.push(PathBuf::from(&pf).join("Ollama").join("ollama.exe"));
        }
        if let Ok(pf86) = std::env::var("ProgramFiles(x86)") {
            candidates.push(PathBuf::from(&pf86).join("Ollama").join("ollama.exe"));
        }

        // 3. User profile path
        if let Ok(userprofile) = std::env::var("USERPROFILE") {
            candidates.push(PathBuf::from(&userprofile).join("AppData").join("Local").join("Programs").join("Ollama").join("ollama.exe"));
        }

        for path in candidates {
            if path.exists() {
                RuntimeLogger::log("OLLAMA", &format!("Detected Ollama executable at candidate: {:?}", path));
                return Some(path);
            }
        }

        // 4. PATH lookup via where.exe
        #[cfg(windows)]
        {
            let mut cmd = Command::new("where.exe");
            cmd.arg("ollama");
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
            if let Ok(output) = cmd.output() {
                if output.status.success() {
                    let text = String::from_utf8_lossy(&output.stdout);
                    if let Some(first_line) = text.lines().next() {
                        let p = PathBuf::from(first_line.trim());
                        if p.exists() {
                            RuntimeLogger::log("OLLAMA", &format!("Detected Ollama in PATH via where.exe: {:?}", p));
                            return Some(p);
                        }
                    }
                }
            }
        }

        RuntimeLogger::log("OLLAMA", "Ollama executable not found in standard Windows directories or PATH.");
        None
    }

    /// Start Ollama silently with hidden window and track ownership
    pub fn start_process(exe_path: &PathBuf) -> Result<u32, String> {
        RuntimeLogger::log("OLLAMA", &format!("Spawning Ollama process with 'serve' from {:?}", exe_path));
        let mut cmd = Command::new(exe_path);
        cmd.arg("serve");

        #[cfg(windows)]
        {
            cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }

        match cmd.spawn() {
            Ok(child) => {
                let pid = child.id();
                RuntimeLogger::log("OLLAMA", &format!("Ollama child process spawned (PID: {})", pid));
                let mut lock = OLLAMA_PROCESS.lock().unwrap();
                *lock = Some(child);
                HEVIKA_STARTED_OLLAMA.store(true, Ordering::SeqCst);
                Ok(pid)
            }
            Err(e) => {
                let err_msg = format!("Failed to spawn Ollama executable: {}", e);
                RuntimeLogger::log("OLLAMA", &err_msg);
                Err(err_msg)
            }
        }
    }

    /// Terminate HEVIKA-started Ollama process cleanly if configured
    pub fn stop_managed_process() {
        if !HEVIKA_STARTED_OLLAMA.load(Ordering::SeqCst) {
            RuntimeLogger::log("OLLAMA", "Ollama was not started by HEVIKA. Preserving external instance.");
            return;
        }

        let should_stop = STOP_OLLAMA_ON_EXIT.load(Ordering::SeqCst);
        if !should_stop {
            RuntimeLogger::log(
                "OLLAMA",
                "HEVIKA-started Ollama shutdown policy is set to persist (stop_ollama_on_exit = false). Leaving running."
            );
            return;
        }

        RuntimeLogger::log("OLLAMA", "Stopping HEVIKA-managed Ollama process per configured policy...");
        let mut lock = OLLAMA_PROCESS.lock().unwrap();
        if let Some(mut child) = lock.take() {
            let pid = child.id();
            RuntimeLogger::log("OLLAMA", &format!("Terminating Ollama PID {}", pid));
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

pub struct ModelManager;

impl ModelManager {
    /// Query Ollama /api/tags and check if target model exists
    pub async fn is_model_installed(target_model: &str) -> Result<bool, String> {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(4))
            .build()
            .map_err(|e| e.to_string())?;

        let res = client
            .get(format!("{}/api/tags", OLLAMA_BASE_URL))
            .send()
            .await
            .map_err(|e| format!("Failed to connect to Ollama /api/tags: {}", e))?;

        if !res.status().is_success() {
            return Err(format!("Ollama /api/tags returned status {}", res.status()));
        }

        let json: serde_json::Value = res
            .json()
            .await
            .map_err(|e| format!("Failed to parse Ollama /api/tags JSON: {}", e))?;

        let models = json.get("models").and_then(|m| m.as_array());
        if let Some(model_list) = models {
            let target_lower = target_model.to_lowercase();
            let target_prefix = target_lower.split(':').next().unwrap_or(&target_lower);

            for m in model_list {
                if let Some(name) = m.get("name").and_then(|n| n.as_str()) {
                    let name_lower = name.to_lowercase();
                    if name_lower == target_lower || name_lower.split(':').next().unwrap_or(&name_lower) == target_prefix {
                        RuntimeLogger::log("MODEL", &format!("Target model '{}' confirmed installed (matched: '{}')", target_model, name));
                        return Ok(true);
                    }
                }
            }
        }

        RuntimeLogger::log("MODEL", &format!("Target model '{}' not found in installed models list.", target_model));
        Ok(false)
    }
}

pub struct RuntimeManager;

impl RuntimeManager {
    /// Returns the cached status snapshot
    pub fn get_status() -> UnifiedRuntimeStatus {
        let lock = CURRENT_STATUS.lock().unwrap();
        lock.clone().unwrap_or_default()
    }

    /// Updates status and emits event to Tauri UI
    pub fn update_status(app: Option<&AppHandle>, status: UnifiedRuntimeStatus) {
        {
            let mut lock = CURRENT_STATUS.lock().unwrap();
            *lock = Some(status.clone());
        }

        if let Some(app_handle) = app {
            let _ = app_handle.emit("runtime://status-updated", &status);
        }
    }

    /// Single coordinated startup sequence
    pub async fn run_startup_sequence(app: AppHandle) {
        if IS_INITIALIZING.compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst).is_err() {
            RuntimeLogger::log("RUNTIME", "Startup sequence already in progress. Ignoring duplicate invocation.");
            return;
        }

        RuntimeLogger::log("RUNTIME", "Starting HEVIKA Coordinated Runtime Startup Sequence...");

        let mut status = Self::get_status();
        status.desktop = "running".into();
        status.status_message = "Detecting Ollama...".into();
        status.ollama = "starting".into();
        status.backend = "starting".into();
        status.model = "checking".into();
        status.ai_ready = false;
        status.can_retry = false;
        Self::update_status(Some(&app), status.clone());

        // Step 1: Detect Ollama
        let ollama_already_running = OllamaManager::is_alive().await;
        let mut ollama_ready = false;

        if ollama_already_running {
            RuntimeLogger::log("RUNTIME", "Ollama is already running and responding to HTTP API. Reusing instance.");
            status.ollama = "ready".into();
            status.ollama_installed = true;
            status.ollama_managed = false;
            status.status_message = "Checking local AI models...".into();
            Self::update_status(Some(&app), status.clone());
            ollama_ready = true;
        } else {
            RuntimeLogger::log("RUNTIME", "Ollama not currently responding. Searching for installed executable...");
            status.status_message = "Locating local AI runtime...".into();
            Self::update_status(Some(&app), status.clone());

            if let Some(ollama_exe) = OllamaManager::find_executable() {
                status.ollama_installed = true;
                status.ollama_path = Some(ollama_exe.to_string_lossy().into_owned());
                status.status_message = "Starting local AI runtime...".into();
                Self::update_status(Some(&app), status.clone());

                match OllamaManager::start_process(&ollama_exe) {
                    Ok(pid) => {
                        RuntimeLogger::log("RUNTIME", &format!("Ollama started by HEVIKA (PID: {}). Awaiting HTTP readiness...", pid));
                        status.ollama_managed = true;

                        // Wait up to 15 seconds with exponential backoff
                        let mut backoff_ms = 400;
                        for attempt in 1..=20 {
                            tokio::time::sleep(Duration::from_millis(backoff_ms)).await;
                            if OllamaManager::is_alive().await {
                                RuntimeLogger::log("RUNTIME", &format!("Ollama HTTP API ready on port 11434 (attempt {}).", attempt));
                                status.ollama = "ready".into();
                                ollama_ready = true;
                                break;
                            }
                            backoff_ms = (backoff_ms as f64 * 1.25).min(2000.0) as u64;
                        }

                        if !ollama_ready {
                            RuntimeLogger::log("RUNTIME", "ERROR: Ollama process started but HTTP API did not respond within timeout.");
                            status.ollama = "error".into();
                            status.error_details = Some("Ollama started but failed to respond on http://127.0.0.1:11434 within 15 seconds.".into());
                            status.can_retry = true;
                        }
                    }
                    Err(e) => {
                        RuntimeLogger::log("RUNTIME", &format!("ERROR: Failed to launch Ollama executable: {}", e));
                        status.ollama = "error".into();
                        status.error_details = Some(e);
                        status.can_retry = true;
                    }
                }
            } else {
                RuntimeLogger::log("RUNTIME", "Ollama is not installed on this system. Marking missing.");
                status.ollama = "missing".into();
                status.ollama_installed = false;
                status.error_details = Some("Ollama local AI runtime is not installed. Download from https://ollama.com to enable AI capabilities.".into());
                status.can_retry = true;
            }
        }

        Self::update_status(Some(&app), status.clone());

        // Step 2: Check Model if Ollama is ready
        let mut model_ready = false;
        if ollama_ready {
            status.status_message = format!("Checking {}...", status.model_name);
            Self::update_status(Some(&app), status.clone());

            match ModelManager::is_model_installed(&status.model_name).await {
                Ok(installed) => {
                    if installed {
                        RuntimeLogger::log("RUNTIME", &format!("Required model '{}' is ready.", status.model_name));
                        status.model = "ready".into();
                        status.model_installed = true;
                        model_ready = true;
                    } else {
                        RuntimeLogger::log("RUNTIME", &format!("Model '{}' is missing. User installation needed.", status.model_name));
                        status.model = "missing".into();
                        status.model_installed = false;
                    }
                }
                Err(e) => {
                    RuntimeLogger::log("RUNTIME", &format!("Error querying model tags: {}", e));
                    status.model = "missing".into();
                    status.error_details = Some(e);
                }
            }
        } else {
            status.model = "missing".into();
        }

        Self::update_status(Some(&app), status.clone());

        // Step 3: Start or verify HEVIKA backend
        status.status_message = "Starting HEVIKA backend...".into();
        Self::update_status(Some(&app), status.clone());

        crate::backend::start_or_verify_backend(&app).await;

        let backend_healthy = crate::backend::is_backend_alive().await;
        if backend_healthy {
            RuntimeLogger::log("RUNTIME", "HEVIKA backend verified healthy on http://127.0.0.1:8000.");
            status.backend = "ready".into();
        } else {
            RuntimeLogger::log("RUNTIME", "ERROR: HEVIKA backend failed to achieve health check.");
            status.backend = "error".into();
            status.can_retry = true;
        }

        // Step 4: Final AI Readiness check
        if ollama_ready && model_ready && backend_healthy {
            status.ai_ready = true;
            status.status_message = "HEVIKA is ready.".into();
            RuntimeLogger::log("RUNTIME", "SUCCESS: All runtime services initialized. HEVIKA AI is fully ready.");
        } else if !ollama_ready {
            status.ai_ready = false;
            status.status_message = if status.ollama == "missing" {
                "Ollama is not installed. AI features disabled.".into()
            } else {
                "Ollama offline. Local dashboard available.".into()
            };
        } else if !model_ready {
            status.ai_ready = false;
            status.status_message = format!("Model {} not installed. Confirmation needed.", status.model_name);
        } else {
            status.ai_ready = false;
            status.status_message = "Backend service issue. Check diagnostics.".into();
        }

        Self::update_status(Some(&app), status);
        IS_INITIALIZING.store(false, Ordering::SeqCst);
    }

    /// Continuous background health monitor running every 8 seconds
    pub fn start_continuous_monitor(app: AppHandle) {
        tauri::async_runtime::spawn(async move {
            RuntimeLogger::log("RUNTIME", "Background continuous runtime health monitor started.");
            loop {
                tokio::time::sleep(Duration::from_secs(8)).await;

                // Only monitor if not currently in coordinated startup
                if IS_INITIALIZING.load(Ordering::SeqCst) {
                    continue;
                }

                let mut current = Self::get_status();
                let prev_ai_ready = current.ai_ready;

                // Check backend
                let backend_alive = crate::backend::is_backend_alive().await;
                if backend_alive {
                    current.backend = "ready".into();
                } else {
                    current.backend = "offline".into();
                    // Attempt one controlled restart if backend crashed
                    RuntimeLogger::log("RUNTIME", "Backend health failed during monitoring. Attempting recovery...");
                    crate::backend::start_or_verify_backend(&app).await;
                }

                // Check Ollama
                let ollama_alive = OllamaManager::is_alive().await;
                if ollama_alive {
                    current.ollama = "ready".into();
                    // Recheck model if previously missing
                    if current.model != "ready" && current.model != "downloading" {
                        if let Ok(installed) = ModelManager::is_model_installed(&current.model_name).await {
                            if installed {
                                current.model = "ready".into();
                                current.model_installed = true;
                            }
                        }
                    }
                } else {
                    if current.ollama_installed {
                        current.ollama = "offline".into();
                        // Attempt one controlled restart if HEVIKA started it
                        if HEVIKA_STARTED_OLLAMA.load(Ordering::SeqCst) {
                            RuntimeLogger::log("RUNTIME", "HEVIKA-managed Ollama stopped. Attempting recovery...");
                            if let Some(exe) = OllamaManager::find_executable() {
                                let _ = OllamaManager::start_process(&exe);
                            }
                        }
                    } else {
                        current.ollama = "missing".into();
                    }
                }

                // Compute overall AI readiness
                current.ai_ready = current.ollama == "ready" && current.model == "ready" && current.backend == "ready";
                if current.ai_ready {
                    current.status_message = "HEVIKA is ready.".into();
                } else if prev_ai_ready && !current.ai_ready {
                    current.status_message = "Service connectivity lost. Reconnecting...".into();
                    RuntimeLogger::log("RUNTIME", "WARNING: Service lost during runtime monitoring.");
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
        report.push_str(&format!("Ollama Status: {} (Installed: {}, Managed by HEVIKA: {})\n", status.ollama, status.ollama_installed, status.ollama_managed));
        report.push_str(&format!("Ollama Path: {:?}\n", status.ollama_path));
        report.push_str(&format!("Backend Status: {} (PID: {:?})\n", status.backend, status.backend_pid));
        report.push_str(&format!("Model: {} (Status: {}, Installed: {})\n", status.model_name, status.model, status.model_installed));
        report.push_str(&format!("AI Overall Readiness: {}\n", status.ai_ready));
        report.push_str(&format!("Status Message: {}\n", status.status_message));
        if let Some(err) = &status.error_details {
            report.push_str(&format!("Error Details: {}\n", err));
        }

        report.push_str("\n--- Log Files ---\n");
        if let Ok(appdata) = std::env::var("APPDATA") {
            let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
            for log_name in &["runtime-manager.log", "ollama.log", "backend-startup.log"] {
                let file_path = log_dir.join(log_name);
                report.push_str(&format!("\n>>> Log: {} (Path: {:?})\n", log_name, file_path));
                if file_path.exists() {
                    if let Ok(content) = std::fs::read_to_string(&file_path) {
                        // Take last 30 lines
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

    /// Controlled clean shutdown
    pub fn shutdown() {
        RuntimeLogger::log("RUNTIME", "RuntimeManager::shutdown() initiated.");
        // Terminate backend process tree
        crate::backend::stop_backend();
        // Handle Ollama according to policy
        OllamaManager::stop_managed_process();
        RuntimeLogger::log("RUNTIME", "RuntimeManager::shutdown() completed.");
    }

    pub fn set_stop_ollama_on_exit(stop: bool) {
        STOP_OLLAMA_ON_EXIT.store(stop, Ordering::SeqCst);
        let mut status = Self::get_status();
        status.stop_ollama_on_exit = stop;
        Self::update_status(None, status);
    }
}
