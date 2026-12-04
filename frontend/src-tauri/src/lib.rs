use std::sync::Mutex;
use tauri::{Manager, RunEvent};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

struct SidecarState(Mutex<Option<CommandChild>>);

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(SidecarState(Mutex::new(None)))
        .setup(|app| {
            let data_dir = app
                .path()
                .app_local_data_dir()
                .unwrap_or_else(|_| std::env::current_dir().unwrap_or_default());
            let _ = std::fs::create_dir_all(&data_dir);

            match app.shell().sidecar("klongchu-backend") {
                Ok(cmd) => {
                    let cmd = cmd
                        .env("KLONGCHU_ROOT", data_dir.to_string_lossy().to_string())
                        .env("KLONGCHU_PORT", "8010");

                    match cmd.spawn() {
                        Ok((mut rx, child)) => {
                            if let Ok(mut guard) = app.state::<SidecarState>().0.lock() {
                                *guard = Some(child);
                            }
                            tauri::async_runtime::spawn(async move {
                                while let Some(event) = rx.recv().await {
                                    match event {
                                        CommandEvent::Stdout(line) => {
                                            println!("[backend] {}", String::from_utf8_lossy(&line));
                                        }
                                        CommandEvent::Stderr(line) => {
                                            eprintln!("[backend] {}", String::from_utf8_lossy(&line));
                                        }
                                        _ => {}
                                    }
                                }
                            });
                        }
                        Err(err) => {
                            eprintln!("Failed to spawn klongchu-backend sidecar: {err}");
                        }
                    }
                }
                Err(err) => {
                    eprintln!("Sidecar klongchu-backend not bundled or not found (dev mode?): {err}");
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Klongchu-SaiYai desktop application");

    app.run(|app_handle, event| {
        if matches!(event, RunEvent::Exit) {
            if let Ok(mut guard) = app_handle.state::<SidecarState>().0.lock() {
                if let Some(child) = guard.take() {
                    let _ = child.kill();
                }
            }
        }
    });
}
