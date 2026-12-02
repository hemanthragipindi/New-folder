use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Emitter, Manager,
};

pub fn setup_tray(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let show_assistant_i = MenuItem::with_id(app, "show_assistant", "Show HEVIKA Assistant", true, None::<&str>)?;
    let open_dashboard_i = MenuItem::with_id(app, "open_dashboard", "Open Control Dashboard", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let pause_voice_i = MenuItem::with_id(app, "pause_voice", "Pause Voice Listening", true, None::<&str>)?;
    let resume_voice_i = MenuItem::with_id(app, "resume_voice", "Resume Voice Listening", true, None::<&str>)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let settings_i = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
    let sep3 = PredefinedMenuItem::separator(app)?;
    let exit_i = MenuItem::with_id(app, "exit", "Exit HEVIKA", true, None::<&str>)?;

    let menu = Menu::with_items(
        app,
        &[
            &show_assistant_i,
            &open_dashboard_i,
            &sep1,
            &pause_voice_i,
            &resume_voice_i,
            &sep2,
            &settings_i,
            &sep3,
            &exit_i,
        ],
    )?;

    let _tray = TrayIconBuilder::with_id("hevika-tray")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "show_assistant" => {
                let _ = crate::show_assistant_at_bottom_center(app);
            }
            "open_dashboard" => {
                if let Some(w) = app.get_webview_window("dashboard") {
                    let _ = w.show();
                    let _ = w.unminimize();
                    let _ = w.set_focus();
                }
            }
            "pause_voice" => {
                if crate::updater::is_mandatory_locked() {
                    return;
                }
                let app_handle = app.clone();
                tauri::async_runtime::spawn(async move {
                    if let Ok(resp) = crate::backend::loopback_client()
                        .post("http://127.0.0.1:8000/api/v1/voice/wakeword/control")
                        .json(&serde_json::json!({ "enabled": false }))
                        .send()
                        .await
                    {
                        if resp.status().is_success() {
                            let _ = app_handle.emit("wakeword://updated", serde_json::json!({ "enabled": false }));
                        }
                    }
                });
            }
            "resume_voice" => {
                if crate::updater::is_mandatory_locked() {
                    return;
                }
                let app_handle = app.clone();
                tauri::async_runtime::spawn(async move {
                    if let Ok(resp) = crate::backend::loopback_client()
                        .post("http://127.0.0.1:8000/api/v1/voice/wakeword/control")
                        .json(&serde_json::json!({ "enabled": true }))
                        .send()
                        .await
                    {
                        if resp.status().is_success() {
                            let _ = app_handle.emit("wakeword://updated", serde_json::json!({ "enabled": true }));
                        }
                    }
                });
            }
            "settings" => {
                if let Some(w) = app.get_webview_window("dashboard") {
                    let _ = w.show();
                    let _ = w.unminimize();
                    let _ = w.set_focus();
                    let _ = w.eval("window.location.hash = '#/settings';");
                }
            }
            "exit" => {
                crate::runtime_manager::RuntimeLogger::log("DESKTOP", "Tray menu 'Exit HEVIKA' clicked by user.");
                crate::IS_EXITING.store(true, std::sync::atomic::Ordering::SeqCst);

                // Terminate runtime services (backend tree + managed Ollama per policy)
                crate::runtime_manager::RuntimeManager::shutdown();

                // Destroy all windows so CloseRequested is not intercepted
                for (label, window) in app.webview_windows() {
                    crate::runtime_manager::RuntimeLogger::log("DESKTOP", &format!("Destroying window '{}' before exit.", label));
                    let _ = window.destroy();
                }

                crate::runtime_manager::RuntimeLogger::log("DESKTOP", "Invoking app.exit(0) and terminating process cleanly.");
                app.exit(0);
                std::process::exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| match event {
            TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } => {
                let app = tray.app_handle();
                let _ = crate::toggle_assistant_window_internal(app);
            }
            TrayIconEvent::DoubleClick {
                button: MouseButton::Left,
                ..
            } => {
                let app = tray.app_handle();
                if let Some(w) = app.get_webview_window("dashboard") {
                    let _ = w.show();
                    let _ = w.unminimize();
                    let _ = w.set_focus();
                }
            }
            _ => {}
        })
        .build(app)?;

    Ok(())
}
