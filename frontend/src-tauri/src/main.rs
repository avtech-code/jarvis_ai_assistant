#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::Manager;

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let app_handle = app.app_handle();

            // Get the orb window
            if let Some(orb_window) = app_handle.get_webview_window("jarvis-orb") {
                // Make sure it's visible and focused
                let _ = orb_window.show();
                let _ = orb_window.set_focus();
            }

            // Get the panel window - start hidden
            if let Some(panel_window) = app_handle.get_webview_window("jarvis-panel") {
                let _ = panel_window.hide();
            }

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            // Commands will be added here for body-brain communication
        ])
        .run(tauri::generate_context!())
        .expect("error while running Jarvis application");
}