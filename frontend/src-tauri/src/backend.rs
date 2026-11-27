use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::Duration;
use tauri::AppHandle;

static BACKEND_PROCESS: Mutex<Option<Child>> = Mutex::new(None);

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
    if is_backend_alive().await {
        println!("[HEVIKA Desktop] Backend already running on http://127.0.0.1:8000");
        return;
    }

    println!("[HEVIKA Desktop] Backend not detected on port 8000. Checking for sidecar executable...");

    // Check if packaged sidecar binary exists
    let sidecar_paths = [
        "hevika-backend.exe",
        "binaries/hevika-backend-x86_64-pc-windows-msvc.exe",
        "../backend/dist/hevika-backend.exe",
    ];

    for path in sidecar_paths {
        if std::path::Path::new(path).exists() {
            println!("[HEVIKA Desktop] Launching packaged backend: {}", path);
            match Command::new(path).spawn() {
                Ok(child) => {
                    let mut lock = BACKEND_PROCESS.lock().unwrap();
                    *lock = Some(child);
                    break;
                }
                Err(e) => {
                    eprintln!("[HEVIKA Desktop] Failed to spawn sidecar {}: {}", path, e);
                }
            }
        }
    }

    // Polling readiness check for up to 10 seconds
    for _ in 0..20 {
        tokio::time::sleep(Duration::from_millis(500)).await;
        if is_backend_alive().await {
            println!("[HEVIKA Desktop] Backend successfully initialized and responding.");
            return;
        }
    }

    eprintln!("[HEVIKA Desktop] Warning: Backend could not be verified within 10s. Running in frontend-ready mode.");
}

pub fn stop_backend() {
    let mut lock = BACKEND_PROCESS.lock().unwrap();
    if let Some(mut child) = lock.take() {
        println!("[HEVIKA Desktop] Gracefully terminating backend child process...");
        let _ = child.kill();
    }
}
