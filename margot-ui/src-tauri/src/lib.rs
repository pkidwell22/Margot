use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use tauri::Manager;

#[derive(Serialize, Deserialize, Clone, Debug, Default)]
#[serde(rename_all = "camelCase")]
struct DesktopConfig {
    allowed_directories: Vec<String>,
}

fn config_dir() -> Result<PathBuf, String> {
    let home = std::env::var("HOME").map_err(|_| "Failed to resolve home directory".to_string())?;
    Ok(PathBuf::from(home).join(".margot"))
}

fn config_path() -> Result<PathBuf, String> {
    Ok(config_dir()?.join("desktop_config.json"))
}

fn normalize_dirs(dirs: Vec<String>) -> Vec<String> {
    let mut out = Vec::new();
    for dir in dirs {
        let item = dir.trim();
        if item.is_empty() {
            continue;
        }
        if out.iter().any(|existing| existing == item) {
            continue;
        }
        out.push(item.to_string());
    }
    out
}

fn load_cfg() -> DesktopConfig {
    let path = match config_path() {
        Ok(path) => path,
        Err(_) => return DesktopConfig::default(),
    };

    let raw = match fs::read_to_string(path) {
        Ok(raw) => raw,
        Err(_) => return DesktopConfig::default(),
    };

    let mut cfg: DesktopConfig = serde_json::from_str(&raw).unwrap_or_default();
    cfg.allowed_directories = normalize_dirs(cfg.allowed_directories);
    cfg
}

fn save_cfg(cfg: &DesktopConfig) -> Result<(), String> {
    let dir = config_dir()?;
    fs::create_dir_all(&dir)
        .map_err(|err| format!("Failed to create config directory: {}", err))?;

    let path = config_path()?;
    let payload = serde_json::to_string_pretty(cfg)
        .map_err(|err| format!("Failed to serialize config: {}", err))?;
    fs::write(path, payload).map_err(|err| format!("Failed to write desktop config: {}", err))
}

#[tauri::command]
fn greet(name: &str) -> String {
    format!("Hello, {}! You've been greeted from Rust!", name)
}

#[tauri::command]
fn pick_directory() -> Option<String> {
    rfd::FileDialog::new()
        .pick_folder()
        .map(|path| path.to_string_lossy().to_string())
}

#[tauri::command]
fn get_desktop_config() -> DesktopConfig {
    load_cfg()
}

#[tauri::command]
fn set_allowed_directories(allowed_directories: Vec<String>) -> Result<DesktopConfig, String> {
    let cfg = DesktopConfig {
        allowed_directories: normalize_dirs(allowed_directories),
    };
    save_cfg(&cfg)?;
    Ok(cfg)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .invoke_handler(tauri::generate_handler![
            greet,
            pick_directory,
            get_desktop_config,
            set_allowed_directories
        ])
        .setup(|app| {
            #[cfg(debug_assertions)]
            {
                if let Some(window) = app.get_webview_window("main") {
                    window.eval("location.reload()").ok();
                }
            }
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
