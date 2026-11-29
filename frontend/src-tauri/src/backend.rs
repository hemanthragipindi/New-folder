use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use tauri::AppHandle;

#[cfg(windows)]
use std::os::windows::io::{AsRawHandle, RawHandle};
#[cfg(windows)]
use std::os::windows::process::CommandExt;

static BACKEND_PROCESS: Mutex<Option<Child>> = Mutex::new(None);
static IS_STARTING: AtomicBool = AtomicBool::new(false);

#[cfg(windows)]
static JOB_OBJECT: Mutex<Option<WindowsJob>> = Mutex::new(None);

#[cfg(windows)]
pub struct WindowsJob {
    handle: RawHandle,
}

#[cfg(windows)]
unsafe impl Send for WindowsJob {}
#[cfg(windows)]
unsafe impl Sync for WindowsJob {}

#[cfg(windows)]
#[repr(C)]
struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
    per_process_user_time_limit: i64,
    per_job_user_time_limit: i64,
    limit_flags: u32,
    minimum_working_set_size: usize,
    maximum_working_set_size: usize,
    active_process_limit: u32,
    affinity: usize,
    priority_class: u32,
    scheduling_class: u32,
}

#[cfg(windows)]
#[repr(C)]
struct IO_COUNTERS {
    read_operation_count: u64,
    write_operation_count: u64,
    other_operation_count: u64,
    read_transfer_count: u64,
    write_transfer_count: u64,
    other_transfer_count: u64,
}

#[cfg(windows)]
#[repr(C)]
struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
    basic_limit_information: JOBOBJECT_BASIC_LIMIT_INFORMATION,
    io_info: IO_COUNTERS,
    process_memory_limit: usize,
    job_memory_limit: usize,
    peak_process_memory_limit: usize,
    peak_job_memory_limit: usize,
}

#[cfg(windows)]
const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x0000_2000;
#[cfg(windows)]
const JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK: u32 = 0x0000_1000;
#[cfg(windows)]
const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: i32 = 9;

#[cfg(windows)]
#[repr(C)]
struct UNICODE_STRING {
    length: u16,
    maximum_length: u16,
    buffer: *const u16,
}

#[cfg(windows)]
extern "system" {
    fn CreateJobObjectW(lp_job_attributes: *mut std::ffi::c_void, lp_name: *const u16) -> RawHandle;
    fn SetInformationJobObject(
        h_job: RawHandle,
        job_object_info_class: i32,
        lp_job_object_info: *const std::ffi::c_void,
        cb_job_object_info_length: u32,
    ) -> i32;
    fn AssignProcessToJobObject(h_job: RawHandle, h_process: RawHandle) -> i32;
    fn CloseHandle(h_object: RawHandle) -> i32;
    fn OpenProcess(dw_desired_access: u32, b_inherit_handle: i32, dw_process_id: u32) -> RawHandle;
    fn QueryFullProcessImageNameW(
        h_process: RawHandle,
        dw_flags: u32,
        lp_exe_name: *mut u16,
        lpdw_size: *mut u32,
    ) -> i32;
    fn GetModuleHandleA(lp_module_name: *const i8) -> RawHandle;
    fn GetProcAddress(h_module: RawHandle, lp_proc_name: *const i8) -> *const std::ffi::c_void;
}

#[cfg(windows)]
impl WindowsJob {
    pub fn new() -> Option<Self> {
        unsafe {
            let handle = CreateJobObjectW(std::ptr::null_mut(), std::ptr::null());
            if handle.is_null() {
                return None;
            }
            let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            info.basic_limit_information.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK;
            let success = SetInformationJobObject(
                handle,
                JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                &info as *const _ as *const _,
                std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            );
            if success == 0 {
                CloseHandle(handle);
                return None;
            }
            Some(WindowsJob { handle })
        }
    }

    pub fn assign_process(&self, process_handle: RawHandle) -> bool {
        unsafe { AssignProcessToJobObject(self.handle, process_handle) != 0 }
    }
}

#[cfg(windows)]
impl Drop for WindowsJob {
    fn drop(&mut self) {
        unsafe {
            if !self.handle.is_null() {
                CloseHandle(self.handle);
            }
        }
    }
}

pub fn log_lifecycle(message: &str) {
    let now = std::time::SystemTime::now();
    let duration = now
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let secs = duration.as_secs();
    let millis = duration.subsec_millis();
    let current_pid = std::process::id();
    let line = format!("[UNIX:{}.{:03}] [PID:{}] {}\n", secs, millis, current_pid, message);
    eprint!("{line}");

    if let Ok(appdata) = std::env::var("APPDATA") {
        let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
        let _ = std::fs::create_dir_all(&log_dir);
        let log_file = log_dir.join("backend-startup.log");
        if let Ok(mut file) = OpenOptions::new()
            .create(true)
            .append(true)
            .open(&log_file)
        {
            let _ = file.write_all(line.as_bytes());
        }
    }
}

#[cfg(windows)]
fn kill_process_tree(pid: u32) {
    log_lifecycle(&format!("Executing taskkill /F /T /PID {}", pid));
    let mut cmd = Command::new("taskkill");
    cmd.args(["/F", "/T", "/PID", &pid.to_string()]);
    cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
    match cmd.status() {
        Ok(status) => {
            log_lifecycle(&format!("taskkill for PID {} exited with status: {}", pid, status));
        }
        Err(e) => {
            log_lifecycle(&format!("taskkill execution failed for PID {}: {}", pid, e));
        }
    }
}

#[cfg(not(windows))]
fn kill_process_tree(pid: u32) {
    let _ = Command::new("kill").args(["-9", &pid.to_string()]).status();
}

#[cfg(windows)]
pub fn get_process_details(pid: u32) -> (Option<String>, Option<String>) {
    unsafe {
        let process_handle = OpenProcess(0x1000, 0, pid); // PROCESS_QUERY_LIMITED_INFORMATION
        if process_handle.is_null() {
            return (None, None);
        }

        // 1. Get canonical executable path via QueryFullProcessImageNameW
        let mut path_buf = [0u16; 1024];
        let mut path_len = 1024u32;
        let exe_path = if QueryFullProcessImageNameW(process_handle, 0, path_buf.as_mut_ptr(), &mut path_len) != 0 {
            Some(String::from_utf16_lossy(&path_buf[..path_len as usize]))
        } else {
            None
        };

        // 2. Get command line via NtQueryInformationProcess (class 60 = ProcessCommandLineInformation)
        let mut cmd_line: Option<String> = None;
        let ntdll = GetModuleHandleA(b"ntdll.dll\0".as_ptr() as *const i8);
        if !ntdll.is_null() {
            let proc_addr = GetProcAddress(ntdll, b"NtQueryInformationProcess\0".as_ptr() as *const i8);
            if !proc_addr.is_null() {
                type NtQIP = unsafe extern "system" fn(RawHandle, i32, *mut u8, u32, *mut u32) -> i32;
                let nt_query: NtQIP = std::mem::transmute(proc_addr);
                let mut buffer = vec![0u8; 8192];
                let mut ret_len = 0u32;
                let status = nt_query(process_handle, 60, buffer.as_mut_ptr(), buffer.len() as u32, &mut ret_len);
                if status == 0 && ret_len >= std::mem::size_of::<UNICODE_STRING>() as u32 {
                    let us = &*(buffer.as_ptr() as *const UNICODE_STRING);
                    if !us.buffer.is_null() && us.length > 0 {
                        let len = (us.length / 2) as usize;
                        let slice = std::slice::from_raw_parts(us.buffer, len);
                        cmd_line = Some(String::from_utf16_lossy(slice));
                    }
                }
            }
        }

        CloseHandle(process_handle);
        (exe_path, cmd_line)
    }
}

#[cfg(windows)]
pub fn is_hevika_backend_process(pid: u32) -> bool {
    let current_pid = std::process::id();
    if pid == 0 || pid <= 4 || pid == current_pid {
        return false;
    }

    let (exe_path_opt, cmd_line_opt) = get_process_details(pid);

    let exe_path = match exe_path_opt {
        Some(p) if !p.is_empty() => p.to_lowercase().replace('/', "\\"),
        _ => return false, // Inaccessible, exited, or unretrievable: FAIL SAFE
    };

    let cmd_line = match cmd_line_opt {
        Some(c) if !c.is_empty() => c.to_lowercase().replace('/', "\\"),
        _ => return false, // Command line unretrievable: FAIL SAFE
    };

    // =========================================================================
    // 1. Packaged Native Backend Verification
    // =========================================================================
    let is_packaged_backend_name = exe_path.ends_with("\\hevika-backend.exe")
        || exe_path.ends_with("\\hevika-backend-x86_64-pc-windows-msvc.exe");

    if is_packaged_backend_name {
        // Verify canonical executable path resides in approved HEVIKA installation / build directories:
        let in_installed_dir = if let Ok(local_appdata) = std::env::var("LOCALAPPDATA") {
            let approved_installed = format!("{}\\programs\\hevika ai", local_appdata.to_lowercase());
            exe_path.starts_with(&approved_installed)
        } else {
            false
        };

        let in_current_exe_dir = if let Ok(current_exe) = std::env::current_exe() {
            if let Some(parent) = current_exe.parent() {
                let parent_str = parent.to_string_lossy().to_lowercase().replace('/', "\\");
                exe_path.starts_with(&parent_str)
            } else {
                false
            }
        } else {
            false
        };

        let in_workspace_build = exe_path.contains("\\backend\\dist\\")
            || exe_path.contains("\\binaries\\")
            || exe_path.contains("\\src-tauri\\binaries\\");

        if in_installed_dir || in_current_exe_dir || in_workspace_build {
            return true;
        }
        // Named hevika-backend.exe but outside approved paths -> ambiguous/untrusted
        return false;
    }

    // =========================================================================
    // 2. Development Mode Python Backend Verification
    // Must satisfy BOTH:
    // (A) Executable belongs to HEVIKA's dedicated virtual environment
    // (B) Command line specifies exact HEVIKA backend entrypoint under project root
    // =========================================================================
    let is_python_exe = exe_path.ends_with("\\python.exe") || exe_path.ends_with("\\pythonw.exe");

    if is_python_exe {
        // (A) Virtual Environment Path Boundary Check
        // Executable MUST reside inside the HEVIKA virtual environment:
        // e.g. <project_root>\backend\.venv\scripts\python.exe
        let is_hevika_venv = (exe_path.contains("\\backend\\.venv\\scripts\\")
            || exe_path.contains("\\.venv\\scripts\\")
            || exe_path.contains("\\hevika\\backend\\.venv\\"))
            && (exe_path.contains("hevika") || exe_path.contains("new folder"));

        if !is_hevika_venv {
            // Unrelated python executable (e.g. C:\Python312\python.exe or another venv)
            return false;
        }

        // (B) Exact Entrypoint & Project Path Check
        // Command line must identify the HEVIKA backend entrypoint script
        let has_exact_entrypoint = cmd_line.contains("run_sidecar.py")
            || (cmd_line.contains("-m app.main") || cmd_line.contains("uvicorn") && cmd_line.contains("app.main:app"));

        // Must also verify project directory containment in arguments:
        let has_project_context = cmd_line.contains("new folder")
            || cmd_line.contains("hevika")
            || cmd_line.contains("backend");

        if is_hevika_venv && has_exact_entrypoint && has_project_context {
            return true;
        }
    }

    false
}

#[cfg(windows)]
fn clean_stale_port_8000_if_any() {
    let mut cmd = Command::new("cmd");
    cmd.args(["/c", "netstat -ano -p tcp | findstr :8000 | findstr LISTENING"]);
    cmd.creation_flags(0x08000000);
    if let Ok(output) = cmd.output() {
        let stdout = String::from_utf8_lossy(&output.stdout);
        for line in stdout.lines() {
            let parts: Vec<&str> = line.split_whitespace().collect();
            if let Some(pid_str) = parts.last() {
                if let Ok(stale_pid) = pid_str.parse::<u32>() {
                    let current_pid = std::process::id();
                    if stale_pid > 0 && stale_pid != current_pid {
                        if is_hevika_backend_process(stale_pid) {
                            log_lifecycle(&format!(
                                "Verified stale HEVIKA backend process on port 8000 (PID: {}). Cleaning stale instance.",
                                stale_pid
                            ));
                            kill_process_tree(stale_pid);
                        } else {
                            log_lifecycle(&format!(
                                "SECURITY GUARD: Port 8000 is occupied by an unrelated non-HEVIKA process (PID: {}). Refusing to terminate.",
                                stale_pid
                            ));
                        }
                    }
                }
            }
        }
    }
}

pub async fn is_backend_alive() -> bool {
    let client = reqwest::Client::builder()
        .timeout(Duration::from_millis(800))
        .build();

    if let Ok(c) = client {
        if let Ok(res) = c.get("http://127.0.0.1:8000/health").send().await {
            return res.status().is_success();
        }
    }
    false
}

pub async fn start_or_verify_backend(_app: &AppHandle) {
    // 1. Idempotency guard: prevent concurrent startup routines
    if IS_STARTING.compare_exchange(false, true, Ordering::SeqCst, Ordering::SeqCst).is_err() {
        log_lifecycle("start_or_verify_backend already in progress. Ignoring duplicate call.");
        return;
    }

    log_lifecycle("start_or_verify_backend: Checking if backend is already alive on port 8000...");

    // 2. Check if a managed child process is already running
    {
        let mut lock = BACKEND_PROCESS.lock().unwrap();
        if let Some(ref mut child) = *lock {
            match child.try_wait() {
                Ok(None) => {
                    log_lifecycle(&format!(
                        "Backend process PID {} already actively running and managed. Skipping spawn.",
                        child.id()
                    ));
                    IS_STARTING.store(false, Ordering::SeqCst);
                    return;
                }
                _ => {
                    log_lifecycle("Previously registered child process has exited. Clearing handle.");
                    *lock = None;
                }
            }
        }
    }

    // 3. Check if port 8000 is already active
    if is_backend_alive().await {
        log_lifecycle("Backend is currently responding on http://127.0.0.1:8000 (reusing healthy instance).");
        IS_STARTING.store(false, Ordering::SeqCst);
        return;
    }

    // 4. Clean any dead/stale socket holder on port 8000 if not responding
    #[cfg(windows)]
    clean_stale_port_8000_if_any();

    log_lifecycle("Resolving sidecar executable candidates...");

    let mut candidate_paths: Vec<PathBuf> = Vec::new();

    // Current executable directory (production installed sidecar next to hevika-desktop.exe)
    if let Ok(current_exe) = std::env::current_exe() {
        if let Some(exe_dir) = current_exe.parent() {
            candidate_paths.push(exe_dir.join("hevika-backend.exe"));
            candidate_paths.push(exe_dir.join("hevika-backend-x86_64-pc-windows-msvc.exe"));
            candidate_paths.push(exe_dir.join("binaries").join("hevika-backend.exe"));
            candidate_paths.push(exe_dir.join("binaries").join("hevika-backend-x86_64-pc-windows-msvc.exe"));
        }
    }

    // Relative paths for development mode
    candidate_paths.push(PathBuf::from("binaries/hevika-backend-x86_64-pc-windows-msvc.exe"));
    candidate_paths.push(PathBuf::from("binaries/hevika-backend.exe"));
    candidate_paths.push(PathBuf::from("src-tauri/binaries/hevika-backend-x86_64-pc-windows-msvc.exe"));
    candidate_paths.push(PathBuf::from("frontend/src-tauri/binaries/hevika-backend-x86_64-pc-windows-msvc.exe"));
    candidate_paths.push(PathBuf::from("../backend/dist/hevika-backend.exe"));
    candidate_paths.push(PathBuf::from("backend/dist/hevika-backend.exe"));
    candidate_paths.push(PathBuf::from("hevika-backend.exe"));

    let mut spawned = false;

    for path in candidate_paths {
        if path.exists() {
            log_lifecycle(&format!("Selected backend sidecar binary: {:?}", path));
            let mut cmd = Command::new(&path);
            if let Some(parent) = path.parent() {
                cmd.current_dir(parent);
            }
            #[cfg(windows)]
            {
                cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
            }

            // Capture stdout and stderr to %APPDATA%\HEVIKA\logs\backend-console.log
            if let Ok(appdata) = std::env::var("APPDATA") {
                let log_dir = PathBuf::from(appdata).join("HEVIKA").join("logs");
                let _ = std::fs::create_dir_all(&log_dir);
                let console_log = log_dir.join("backend-console.log");
                if let Ok(file_out) = OpenOptions::new().create(true).append(true).open(&console_log) {
                    if let Ok(file_err) = file_out.try_clone() {
                        cmd.stdout(std::process::Stdio::from(file_out));
                        cmd.stderr(std::process::Stdio::from(file_err));
                    }
                }
            }

            match cmd.spawn() {
                Ok(child) => {
                    let child_pid = child.id();
                    log_lifecycle(&format!(
                        "Backend sidecar spawned successfully (Bootloader PID: {}). Parent PID: {}",
                        child_pid,
                        std::process::id()
                    ));

                    #[cfg(windows)]
                    {
                        // Assign to Windows Job Object with SILENT_BREAKAWAY_OK if supported,
                        // while preserving process tree termination via taskkill /F /T on exit.
                        let mut job_lock = JOB_OBJECT.lock().unwrap();
                        let job = job_lock.get_or_insert_with(|| {
                            WindowsJob::new().unwrap_or(WindowsJob { handle: std::ptr::null_mut() })
                        });
                        if !job.handle.is_null() {
                            let assigned = job.assign_process(child.as_raw_handle());
                            log_lifecycle(&format!(
                                "Assigned Bootloader PID {} to Windows Job Object: {}",
                                child_pid, assigned
                            ));
                        }
                    }

                    let mut lock = BACKEND_PROCESS.lock().unwrap();
                    *lock = Some(child);
                    spawned = true;
                    break;
                }
                Err(e) => {
                    log_lifecycle(&format!("Failed to spawn sidecar {:?}: {}", path, e));
                }
            }
        }
    }

    if !spawned {
        log_lifecycle("ERROR: No valid backend sidecar binary could be launched.");
        IS_STARTING.store(false, Ordering::SeqCst);
        return;
    }

    // Polling readiness check for up to 15 seconds
    log_lifecycle("Waiting for backend /health readiness on port 8000...");
    for i in 1..=30 {
        tokio::time::sleep(Duration::from_millis(500)).await;
        if is_backend_alive().await {
            log_lifecycle(&format!(
                "Backend successfully initialized and verified on port 8000 (attempt {} / 15s).",
                i
            ));
            IS_STARTING.store(false, Ordering::SeqCst);
            return;
        }

        // Early detection if child process exited prematurely
        {
            let mut lock = BACKEND_PROCESS.lock().unwrap();
            if let Some(ref mut child) = *lock {
                match child.try_wait() {
                    Ok(Some(status)) => {
                        log_lifecycle(&format!("ERROR: Backend child process exited prematurely with status: {:?}", status));
                        *lock = None;
                        break;
                    }
                    _ => {}
                }
            }
        }
    }

    log_lifecycle("WARNING: Backend health check timed out after 15 seconds. Frontend continuing.");
    IS_STARTING.store(false, Ordering::SeqCst);
}

pub fn stop_backend() {
    log_lifecycle("stop_backend() invoked.");
    let mut lock = BACKEND_PROCESS.lock().unwrap();
    if let Some(mut child) = lock.take() {
        let pid = child.id();
        log_lifecycle(&format!("Terminating backend child process tree (PID: {})...", pid));
        kill_process_tree(pid);
        let _ = child.kill();
        match child.wait() {
            Ok(status) => log_lifecycle(&format!("Child PID {} wait completed with: {}", pid, status)),
            Err(e) => log_lifecycle(&format!("Child PID {} wait error: {}", pid, e)),
        }
    } else {
        log_lifecycle("stop_backend() called but no child process is registered in BACKEND_PROCESS.");
    }

    #[cfg(windows)]
    {
        let mut job_lock = JOB_OBJECT.lock().unwrap();
        if job_lock.is_some() {
            log_lifecycle("Dropping Windows Job Object to trigger kernel tree termination.");
            *job_lock = None;
        }
        clean_stale_port_8000_if_any();
    }

    log_lifecycle("stop_backend() cleanup finished.");
}
