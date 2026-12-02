use std::collections::hash_map::RandomState;
use std::fs::OpenOptions;
use std::hash::BuildHasher;
use std::io::{Read as IoRead, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;
use tauri::AppHandle;

#[cfg(windows)]
use std::os::windows::io::{AsRawHandle, RawHandle};
#[cfg(windows)]
use std::os::windows::process::CommandExt;

static BACKEND_PROCESS: Mutex<Option<Child>> = Mutex::new(None);
static SIDECAR_SHUTDOWN_TOKEN: Mutex<Option<String>> = Mutex::new(None);
static MANAGED_BACKEND_PID: AtomicU32 = AtomicU32::new(0);
static IS_STARTING: AtomicBool = AtomicBool::new(false);
static LOOPBACK_CLIENT: OnceLock<reqwest::Client> = OnceLock::new();

pub fn loopback_client() -> &'static reqwest::Client {
    LOOPBACK_CLIENT.get_or_init(|| {
        reqwest::Client::builder()
            .no_proxy()
            .timeout(Duration::from_millis(1200))
            .build()
            .unwrap_or_else(|_| reqwest::Client::new())
    })
}

pub fn get_managed_backend_pid() -> Option<u32> {
    let pid = MANAGED_BACKEND_PID.load(Ordering::SeqCst);
    if pid > 0 { Some(pid) } else { None }
}

#[cfg(windows)]
#[link(name = "bcrypt")]
extern "system" {
    fn BCryptGenRandom(
        h_algorithm: *mut std::ffi::c_void,
        pb_buffer: *mut u8,
        cb_buffer: u32,
        dw_flags: u32,
    ) -> i32;
}

fn generate_shutdown_token() -> String {
    #[cfg(windows)]
    {
        let mut buf = [0u8; 16];
        const BCRYPT_USE_SYSTEM_PREFERRED_RNG: u32 = 0x0000_0002;
        let status = unsafe {
            BCryptGenRandom(
                std::ptr::null_mut(),
                buf.as_mut_ptr(),
                buf.len() as u32,
                BCRYPT_USE_SYSTEM_PREFERRED_RNG,
            )
        };
        if status == 0 {
            let mut out = String::with_capacity(32);
            for b in buf {
                out.push_str(&format!("{:02x}", b));
            }
            return out;
        }
    }
    let h1 = RandomState::new().hash_one(std::process::id());
    let h2 = RandomState::new().hash_one(
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos(),
    );
    format!("{:016x}{:016x}", h1, h2)
}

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
            // Do NOT set JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK: PyInstaller's --onefile
            // bootloader spawns a worker child process that must remain inside this Job Object
            // so closing or crashing the desktop host kills the entire sidecar tree.
            info.basic_limit_information.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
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
        // (A) Virtual Environment Path Boundary Check: strict backend\.venv layout
        let is_hevika_venv = exe_path.contains("\\backend\\.venv\\scripts\\")
            || exe_path.contains("\\hevika\\backend\\.venv\\");

        if !is_hevika_venv {
            return false;
        }

        // (B) Exact Entrypoint Check
        let has_exact_entrypoint = cmd_line.contains("run_sidecar.py")
            || (cmd_line.contains("-m app.main") || (cmd_line.contains("uvicorn") && cmd_line.contains("app.main:app")));

        if is_hevika_venv && has_exact_entrypoint {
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
    if let Ok(res) = loopback_client()
        .get("http://127.0.0.1:8000/health")
        .send()
        .await
    {
        return res.status().is_success();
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

    // 3. Check if port 8000 is already active and owned by a verified HEVIKA sidecar process
    if is_backend_alive().await {
        #[cfg(windows)]
        let verified_owner = {
            let mut owned = false;
            let mut cmd = Command::new("cmd");
            cmd.args(["/c", "netstat -ano -p tcp | findstr :8000 | findstr LISTENING"]);
            cmd.creation_flags(0x08000000);
            if let Ok(output) = cmd.output() {
                for line in String::from_utf8_lossy(&output.stdout).lines() {
                    if let Some(pid) = line.split_whitespace().last().and_then(|s| s.parse::<u32>().ok()) {
                        if is_hevika_backend_process(pid) {
                            MANAGED_BACKEND_PID.store(pid, Ordering::SeqCst);
                            owned = true;
                            break;
                        }
                    }
                }
            }
            owned
        };
        #[cfg(not(windows))]
        let verified_owner = true;

        if verified_owner {
            log_lifecycle("Backend is currently responding on http://127.0.0.1:8000 (verified HEVIKA process reused).");
            IS_STARTING.store(false, Ordering::SeqCst);
            return;
        }
        log_lifecycle("SECURITY WARNING: Port 8000 responded to /health but listener is NOT a verified HEVIKA process. Refusing reuse.");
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
            let shutdown_token = generate_shutdown_token();
            let mut cmd = Command::new(&path);
            if let Some(parent) = path.parent() {
                cmd.current_dir(parent);
            }
            cmd.env("HEVIKA_SIDECAR_SHUTDOWN_TOKEN", &shutdown_token);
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
                    MANAGED_BACKEND_PID.store(child_pid, Ordering::SeqCst);
                    {
                        let mut tok_lock = SIDECAR_SHUTDOWN_TOKEN.lock().unwrap();
                        *tok_lock = Some(shutdown_token);
                    }
                    log_lifecycle(&format!(
                        "Backend sidecar spawned successfully (Bootloader PID: {}). Parent PID: {}",
                        child_pid,
                        std::process::id()
                    ));

                    #[cfg(windows)]
                    {
                        // Assign to Windows Job Object with KILL_ON_JOB_CLOSE (covers bootloader + worker child)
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

    // Polling readiness check for up to 35 seconds (accommodates cold PyInstaller --onefile decompression)
    log_lifecycle("Waiting for backend /health readiness on port 8000...");
    for i in 1..=70 {
        tokio::time::sleep(Duration::from_millis(500)).await;
        if is_backend_alive().await {
            log_lifecycle(&format!(
                "Backend successfully initialized and verified on port 8000 (attempt {} / {:.1}s).",
                i,
                (i as f32) * 0.5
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
                        MANAGED_BACKEND_PID.store(0, Ordering::SeqCst);
                        break;
                    }
                    _ => {}
                }
            }
        }
    }

    log_lifecycle("WARNING: Backend health check timed out after 35 seconds. Frontend continuing.");
    IS_STARTING.store(false, Ordering::SeqCst);
}

fn try_graceful_http_shutdown(token: &str) -> bool {
    if let Ok(mut stream) = TcpStream::connect_timeout(
        &"127.0.0.1:8000".parse().unwrap(),
        Duration::from_millis(500),
    ) {
        let _ = stream.set_read_timeout(Some(Duration::from_millis(800)));
        let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
        let req = format!(
            "POST /_internal/shutdown HTTP/1.1\r\nHost: 127.0.0.1:8000\r\nX-Hevika-Shutdown-Token: {}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
            token
        );
        if stream.write_all(req.as_bytes()).is_ok() {
            let mut buf = [0u8; 256];
            let _ = stream.read(&mut buf);
            return true;
        }
    }
    false
}

pub fn stop_backend() {
    log_lifecycle("stop_backend() invoked.");
    let token_opt = {
        let mut tok_lock = SIDECAR_SHUTDOWN_TOKEN.lock().unwrap();
        tok_lock.take()
    };

    let mut lock = BACKEND_PROCESS.lock().unwrap();
    if let Some(mut child) = lock.take() {
        let pid = child.id();
        let mut exited_gracefully = false;

        if let Some(token) = token_opt {
            if try_graceful_http_shutdown(&token) {
                log_lifecycle(&format!(
                    "Sent graceful shutdown signal to backend PID {}. Waiting up to 2.5s for clean _MEI cleanup...",
                    pid
                ));
                for _ in 0..25 {
                    if let Ok(Some(st)) = child.try_wait() {
                        log_lifecycle(&format!("Backend PID {} exited gracefully with status: {}", pid, st));
                        exited_gracefully = true;
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
            }
        }

        if !exited_gracefully {
            log_lifecycle(&format!("Terminating backend child process tree (PID: {})...", pid));
            kill_process_tree(pid);
            let _ = child.kill();
            match child.wait() {
                Ok(status) => log_lifecycle(&format!("Child PID {} wait completed with: {}", pid, status)),
                Err(e) => log_lifecycle(&format!("Child PID {} wait error: {}", pid, e)),
            }
        }
    } else {
        log_lifecycle("stop_backend() called but no child process is registered in BACKEND_PROCESS.");
    }
    MANAGED_BACKEND_PID.store(0, Ordering::SeqCst);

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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shutdown_token_is_32_hex_chars_and_unique() {
        let t1 = generate_shutdown_token();
        let t2 = generate_shutdown_token();
        assert_eq!(t1.len(), 32);
        assert_eq!(t2.len(), 32);
        assert!(t1.chars().all(|c| c.is_ascii_hexdigit()));
        assert_ne!(t1, t2);
    }

    #[test]
    fn reject_current_and_system_pids_as_backend_process() {
        assert!(!is_hevika_backend_process(0));
        assert!(!is_hevika_backend_process(4));
        assert!(!is_hevika_backend_process(std::process::id()));
    }

    #[cfg(windows)]
    #[test]
    fn windows_job_creates_valid_handle_without_silent_breakaway() {
        let job = WindowsJob::new();
        assert!(job.is_some());
        let job = job.unwrap();
        assert!(!job.handle.is_null());
    }
}
