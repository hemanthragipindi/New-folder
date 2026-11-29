pub mod backend;
pub mod runtime_manager;
pub mod tray;

use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{AppHandle, Manager, WebviewWindow, WindowEvent};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut};
use runtime_manager::{RuntimeManager, UnifiedRuntimeStatus};

pub static IS_EXITING: AtomicBool = AtomicBool::new(false);

fn verify_caller(caller: &WebviewWindow) -> Result<(), String> {
    let label = caller.label();
    if label != "assistant" && label != "dashboard" {
        return Err(format!("Security rejection: IPC caller '{}' is not an authorized window.", label));
    }
    Ok(())
}

#[tauri::command]
fn open_dashboard_window(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    if let Some(dashboard) = app.get_webview_window("dashboard") {
        dashboard.show().map_err(|e| e.to_string())?;
        dashboard.unminimize().map_err(|e| e.to_string())?;
        dashboard.set_focus().map_err(|e| e.to_string())?;
    } else {
        return Err("Dashboard window not found in configuration".into());
    }
    Ok(())
}

pub fn toggle_assistant_window_internal(app: &AppHandle) -> Result<(), String> {
    if let Some(assistant) = app.get_webview_window("assistant") {
        let is_visible = assistant.is_visible().unwrap_or(false);
        if is_visible {
            assistant.hide().map_err(|e| e.to_string())?;
        } else {
            assistant.show().map_err(|e| e.to_string())?;
            assistant.unminimize().map_err(|e| e.to_string())?;
            assistant.set_focus().map_err(|e| e.to_string())?;
        }
    }
    Ok(())
}

#[tauri::command]
fn toggle_assistant_window(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    toggle_assistant_window_internal(&app)
}

#[tauri::command]
fn set_always_on_top(caller: WebviewWindow, app: AppHandle, window_label: String, always_on_top: bool) -> Result<(), String> {
    verify_caller(&caller)?;
    // Validate target window label argument to restrict IPC to authorized application windows only
    if window_label != "assistant" && window_label != "dashboard" {
        return Err(format!("Access denied: Window label '{}' is unauthorized.", window_label));
    }
    if let Some(window) = app.get_webview_window(&window_label) {
        window.set_always_on_top(always_on_top).map_err(|e| e.to_string())?;
    } else {
        return Err(format!("Window '{}' not found", window_label));
    }
    Ok(())
}

#[tauri::command]
async fn check_backend_status() -> Result<bool, String> {
    Ok(backend::is_backend_alive().await)
}

#[tauri::command]
fn get_runtime_status() -> Result<UnifiedRuntimeStatus, String> {
    Ok(RuntimeManager::get_status())
}

#[tauri::command]
fn retry_runtime_startup(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    let app_handle = app.clone();
    tauri::async_runtime::spawn(async move {
        RuntimeManager::run_startup_sequence(app_handle).await;
    });
    Ok(())
}

#[tauri::command]
fn get_runtime_diagnostics(caller: WebviewWindow) -> Result<String, String> {
    verify_caller(&caller)?;
    Ok(RuntimeManager::generate_diagnostics_report())
}

#[tauri::command]
fn set_stop_ollama_on_exit(caller: WebviewWindow, stop: bool) -> Result<(), String> {
    verify_caller(&caller)?;
    RuntimeManager::set_stop_ollama_on_exit(stop);
    Ok(())
}

pub fn run() {
    runtime_manager::RuntimeLogger::log("DESKTOP", "HEVIKA desktop application entrypoint starting.");

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            runtime_manager::RuntimeLogger::log("DESKTOP", "Second instance detected by single_instance plugin. Bringing assistant to focus.");
            if let Some(assistant) = app.get_webview_window("assistant") {
                let _ = assistant.show();
                let _ = assistant.unminimize();
                let _ = assistant.set_focus();
            }
        }))
        .plugin(tauri_plugin_autostart::Builder::new().arg("--minimized").build())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .setup(|app| {
            runtime_manager::RuntimeLogger::log("DESKTOP", "Tauri setup hook: configuring tray and runtime services.");

            // Initialize tray menu and icon
            let _ = tray::setup_tray(app.handle())?;

            // Register global shortcut: Alt + Space to toggle assistant
            let app_handle = app.handle().clone();
            if let Ok(shortcut) = "Alt+Space".parse::<Shortcut>() {
                let _ = app.global_shortcut().on_shortcut(shortcut, move |_app, _shortcut, _event| {
                    let _ = toggle_assistant_window_internal(&app_handle);
                });
            }

            // Start centralized Runtime Manager startup sequence and continuous monitoring
            let app_handle_for_runtime = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                RuntimeManager::run_startup_sequence(app_handle_for_runtime.clone()).await;
                RuntimeManager::start_continuous_monitor(app_handle_for_runtime);
            });

            // Prevent dashboard close button from quitting the app when not exiting: hide instead
            if let Some(dashboard) = app.get_webview_window("dashboard") {
                let dashboard_clone = dashboard.clone();
                dashboard.on_window_event(move |event| {
                    if let WindowEvent::CloseRequested { api, .. } = event {
                        if IS_EXITING.load(Ordering::SeqCst) {
                            runtime_manager::RuntimeLogger::log("DESKTOP", "Dashboard WindowEvent::CloseRequested during exit. Allowing close.");
                            return;
                        }
                        runtime_manager::RuntimeLogger::log("DESKTOP", "Dashboard WindowEvent::CloseRequested. Preventing close and hiding window.");
                        api.prevent_close();
                        let _ = dashboard_clone.hide();
                    }
                });
            }

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            open_dashboard_window,
            toggle_assistant_window,
            set_always_on_top,
            check_backend_status,
            get_runtime_status,
            retry_runtime_startup,
            get_runtime_diagnostics,
            set_stop_ollama_on_exit
        ])
        .build(tauri::generate_context!())
        .expect("error while building HEVIKA desktop application")
        .run(|_app_handle, event| {
            match event {
                tauri::RunEvent::ExitRequested { code, .. } => {
                    runtime_manager::RuntimeLogger::log("DESKTOP", &format!("Tauri RunEvent::ExitRequested (code: {:?})", code));
                    IS_EXITING.store(true, Ordering::SeqCst);
                    RuntimeManager::shutdown();
                }
                tauri::RunEvent::Exit => {
                    runtime_manager::RuntimeLogger::log("DESKTOP", "Tauri RunEvent::Exit received.");
                    IS_EXITING.store(true, Ordering::SeqCst);
                    RuntimeManager::shutdown();
                }
                _ => {}
            }
        });
}
