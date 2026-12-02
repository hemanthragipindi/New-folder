pub mod backend;
pub mod runtime_manager;
pub mod tray;
pub mod updater;

use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{AppHandle, Manager, PhysicalPosition, WebviewWindow, WindowEvent};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};
use runtime_manager::{RuntimeManager, UnifiedRuntimeStatus};

pub static IS_EXITING: AtomicBool = AtomicBool::new(false);

fn verify_caller(caller: &WebviewWindow) -> Result<(), String> {
    let label = caller.label();
    if label != "assistant" && label != "dashboard" {
        return Err(format!(
            "Security rejection: IPC caller '{}' is not an authorized window.",
            label
        ));
    }
    Ok(())
}

/// Position the floating assistant orb window cleanly at the bottom centre of the active or primary display.
pub fn position_assistant_bottom_center_internal(window: &WebviewWindow) {
    let monitor_opt = window
        .current_monitor()
        .ok()
        .flatten()
        .or_else(|| window.primary_monitor().ok().flatten());

    if let Some(monitor) = monitor_opt {
        let mon_pos = monitor.position();
        let mon_size = monitor.size();
        if let Ok(win_size) = window.outer_size() {
            let x = mon_pos.x + ((mon_size.width as i32 - win_size.width as i32) / 2);
            let bottom_margin = (44.0 * monitor.scale_factor()) as i32;
            let y = mon_pos.y + (mon_size.height as i32 - win_size.height as i32 - bottom_margin);
            let _ = window.set_position(PhysicalPosition::new(x.max(mon_pos.x), y.max(mon_pos.y)));
        }
    }
}

pub fn show_assistant_at_bottom_center(app: &AppHandle) -> Result<(), String> {
    if updater::is_mandatory_locked() {
        if let Some(dashboard) = app.get_webview_window("dashboard") {
            let _ = dashboard.show();
            let _ = dashboard.unminimize();
            let _ = dashboard.set_focus();
        }
        return Ok(());
    }
    if let Some(assistant) = app.get_webview_window("assistant") {
        position_assistant_bottom_center_internal(&assistant);
        assistant.show().map_err(|e| e.to_string())?;
        assistant.unminimize().map_err(|e| e.to_string())?;
        let _ = assistant.set_always_on_top(true);
        assistant.set_focus().map_err(|e| e.to_string())?;
    }
    Ok(())
}

pub fn hide_assistant_internal(app: &AppHandle) -> Result<(), String> {
    if let Some(assistant) = app.get_webview_window("assistant") {
        assistant.hide().map_err(|e| e.to_string())?;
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
    if updater::is_mandatory_locked() {
        if let Some(dashboard) = app.get_webview_window("dashboard") {
            let _ = dashboard.show();
            let _ = dashboard.unminimize();
            let _ = dashboard.set_focus();
        }
        return Ok(());
    }
    if let Some(assistant) = app.get_webview_window("assistant") {
        let is_visible = assistant.is_visible().unwrap_or(false);
        if is_visible {
            assistant.hide().map_err(|e| e.to_string())?;
        } else {
            position_assistant_bottom_center_internal(&assistant);
            assistant.show().map_err(|e| e.to_string())?;
            assistant.unminimize().map_err(|e| e.to_string())?;
            let _ = assistant.set_always_on_top(true);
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
fn show_assistant_orb(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    show_assistant_at_bottom_center(&app)
}

#[tauri::command]
fn hide_assistant_orb(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    hide_assistant_internal(&app)
}

#[tauri::command]
fn set_always_on_top(
    caller: WebviewWindow,
    app: AppHandle,
    window_label: String,
    always_on_top: bool,
) -> Result<(), String> {
    verify_caller(&caller)?;
    if window_label != "assistant" && window_label != "dashboard" {
        return Err(format!(
            "Access denied: Window label '{}' is unauthorized.",
            window_label
        ));
    }
    if let Some(window) = app.get_webview_window(&window_label) {
        window.set_always_on_top(always_on_top).map_err(|e| e.to_string())?;
    } else {
        return Err(format!("Window '{}' not found", window_label));
    }
    Ok(())
}

#[tauri::command]
async fn check_backend_status(caller: WebviewWindow) -> Result<bool, String> {
    verify_caller(&caller)?;
    Ok(backend::is_backend_alive().await)
}

#[tauri::command]
fn get_runtime_status(caller: WebviewWindow) -> Result<UnifiedRuntimeStatus, String> {
    verify_caller(&caller)?;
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
fn get_app_version(caller: WebviewWindow) -> Result<String, String> {
    verify_caller(&caller)?;
    Ok(env!("CARGO_PKG_VERSION").to_string())
}

#[tauri::command]
fn set_mandatory_update_lock(
    caller: WebviewWindow,
    app: AppHandle,
    locked: bool,
) -> Result<(), String> {
    verify_caller(&caller)?;
    updater::set_mandatory_locked(locked);
    if locked {
        let _ = hide_assistant_internal(&app);
        if let Some(dashboard) = app.get_webview_window("dashboard") {
            let _ = dashboard.show();
            let _ = dashboard.unminimize();
            let _ = dashboard.set_focus();
        }
    }
    Ok(())
}

#[tauri::command]
async fn download_and_verify_update(
    caller: WebviewWindow,
    app: AppHandle,
    download_url: String,
    expected_sha256: String,
    target_version: String,
    expected_thumbprint: Option<String>,
    require_signature: bool,
) -> Result<updater::VerifiedUpdateArtifact, String> {
    verify_caller(&caller)?;
    updater::download_and_verify_installer(
        &app,
        download_url,
        expected_sha256,
        target_version,
        expected_thumbprint,
        require_signature,
    )
    .await
}

#[tauri::command]
fn install_verified_update(
    caller: WebviewWindow,
    app: AppHandle,
    installer_path: String,
    expected_sha256: String,
    require_signature: bool,
) -> Result<(), String> {
    verify_caller(&caller)?;
    updater::launch_verified_installer_and_exit(&app, &installer_path, &expected_sha256, require_signature)
}

#[tauri::command]
fn quit_application(caller: WebviewWindow, app: AppHandle) -> Result<(), String> {
    verify_caller(&caller)?;
    IS_EXITING.store(true, Ordering::SeqCst);
    RuntimeManager::shutdown();
    for (_, w) in app.webview_windows() {
        let _ = w.destroy();
    }
    app.exit(0);
    std::process::exit(0);
}

pub fn run() {
    runtime_manager::RuntimeLogger::log(
        "DESKTOP",
        "HEVIKA desktop application entrypoint starting in background assistant mode.",
    );

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            runtime_manager::RuntimeLogger::log(
                "DESKTOP",
                "Second instance detected by single_instance plugin. Summoning floating orb.",
            );
            let _ = show_assistant_at_bottom_center(app);
        }))
        .plugin(tauri_plugin_autostart::Builder::new().arg("--minimized").build())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .setup(|app| {
            runtime_manager::RuntimeLogger::log(
                "DESKTOP",
                "Tauri setup hook: configuring tray, global hotkey, and invisible local agent.",
            );

            // Position assistant orb window in standby (hidden) at bottom center
            if let Some(assistant) = app.get_webview_window("assistant") {
                position_assistant_bottom_center_internal(&assistant);
                let assistant_clone = assistant.clone();
                assistant.on_window_event(move |event| {
                    if let WindowEvent::CloseRequested { api, .. } = event {
                        if IS_EXITING.load(Ordering::SeqCst) {
                            return;
                        }
                        api.prevent_close();
                        let _ = assistant_clone.hide();
                    }
                });
            }

            // Initialize tray menu and icon
            let _ = tray::setup_tray(app.handle())?;

            // Register global shortcut: Alt + Space to toggle assistant orb (Pressed only so KeyUp doesn't immediately close it)
            let app_handle = app.handle().clone();
            if let Ok(shortcut) = "Alt+Space".parse::<Shortcut>() {
                match app.global_shortcut().on_shortcut(shortcut, move |_app, _shortcut, event| {
                    if event.state() == ShortcutState::Pressed {
                        let _ = toggle_assistant_window_internal(&app_handle);
                    }
                }) {
                    Ok(_) => runtime_manager::RuntimeLogger::log(
                        "DESKTOP",
                        "Global shortcut 'Alt+Space' registered successfully.",
                    ),
                    Err(err) => runtime_manager::RuntimeLogger::log(
                        "DESKTOP",
                        &format!("WARNING: Failed to register global shortcut 'Alt+Space': {}", err),
                    ),
                }
            }

            // Start Local Windows Agent + Cloud Health check (without Ollama)
            let app_handle_for_runtime = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                RuntimeManager::run_startup_sequence(app_handle_for_runtime.clone()).await;
                RuntimeManager::start_continuous_monitor(app_handle_for_runtime);
            });

            // Prevent dashboard close button from quitting HEVIKA: hide instead
            if let Some(dashboard) = app.get_webview_window("dashboard") {
                let dashboard_clone = dashboard.clone();
                dashboard.on_window_event(move |event| {
                    if let WindowEvent::CloseRequested { api, .. } = event {
                        if IS_EXITING.load(Ordering::SeqCst) {
                            runtime_manager::RuntimeLogger::log(
                                "DESKTOP",
                                "Dashboard WindowEvent::CloseRequested during exit. Allowing close.",
                            );
                            return;
                        }
                        runtime_manager::RuntimeLogger::log(
                            "DESKTOP",
                            "Dashboard WindowEvent::CloseRequested. Preventing close and hiding window.",
                        );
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
            show_assistant_orb,
            hide_assistant_orb,
            set_always_on_top,
            check_backend_status,
            get_runtime_status,
            retry_runtime_startup,
            get_runtime_diagnostics,
            get_app_version,
            set_mandatory_update_lock,
            download_and_verify_update,
            install_verified_update,
            quit_application
        ])
        .build(tauri::generate_context!())
        .expect("error while building HEVIKA desktop application")
        .run(|_app_handle, event| match event {
            tauri::RunEvent::ExitRequested { code, .. } => {
                runtime_manager::RuntimeLogger::log(
                    "DESKTOP",
                    &format!("Tauri RunEvent::ExitRequested (code: {:?})", code),
                );
                IS_EXITING.store(true, Ordering::SeqCst);
                RuntimeManager::shutdown();
            }
            tauri::RunEvent::Exit => {
                runtime_manager::RuntimeLogger::log("DESKTOP", "Tauri RunEvent::Exit received.");
                IS_EXITING.store(true, Ordering::SeqCst);
                RuntimeManager::shutdown();
            }
            _ => {}
        });
}
