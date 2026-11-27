pub mod backend;
pub mod tray;

use tauri::{AppHandle, Manager, State, WindowEvent};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut};

#[tauri::command]
pub fn open_dashboard_window(app: AppHandle) -> Result<(), String> {
    if let Some(dashboard) = app.get_webview_window("dashboard") {
        dashboard.show().map_err(|e| e.to_string())?;
        dashboard.unminimize().map_err(|e| e.to_string())?;
        dashboard.set_focus().map_err(|e| e.to_string())?;
    } else {
        return Err("Dashboard window not found in configuration".into());
    }
    Ok(())
}

#[tauri::command]
pub fn toggle_assistant_window(app: AppHandle) -> Result<(), String> {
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
pub fn set_always_on_top(app: AppHandle, window_label: String, always_on_top: bool) -> Result<(), String> {
    if let Some(window) = app.get_webview_window(&window_label) {
        window.set_always_on_top(always_on_top).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
pub async fn check_backend_status() -> Result<bool, String> {
    Ok(backend::is_backend_alive().await)
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            // When user opens a second instance, bring the assistant window to front
            if let Some(assistant) = app.get_webview_window("assistant") {
                let _ = assistant.show();
                let _ = assistant.unminimize();
                let _ = assistant.set_focus();
            }
        }))
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacPreferredPath::Default,
            Some(vec!["--minimized"]),
        ))
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .setup(|app| {
            // Initialize tray menu and icon
            let _ = tray::setup_tray(app.handle())?;

            // Register global shortcut: Alt + Space to toggle assistant
            let app_handle = app.handle().clone();
            if let Ok(shortcut) = "Alt+Space".parse::<Shortcut>() {
                let _ = app.global_shortcut().on_shortcut(shortcut, move |_app, _shortcut, _event| {
                    let _ = toggle_assistant_window(app_handle.clone());
                });
            }

            // Start backend lifecycle monitoring
            let app_handle_for_backend = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                backend::start_or_verify_backend(&app_handle_for_backend).await;
            });

            // Prevent dashboard close from quitting the app: hide instead
            if let Some(dashboard) = app.get_webview_window("dashboard") {
                let dashboard_clone = dashboard.clone();
                dashboard.on_window_event(move |event| {
                    if let WindowEvent::CloseRequested { api, .. } = event {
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
            check_backend_status
        ])
        .run(tauri::generate_context!())
        .expect("error while running HEVIKA desktop application");
}
