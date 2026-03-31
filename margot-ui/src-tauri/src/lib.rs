use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;
use tauri::Manager;

#[derive(Serialize, Deserialize, Clone, Debug, Default)]
#[serde(rename_all = "camelCase")]
struct DirectoryAccessEntry {
    path: String,
    #[serde(default = "default_directory_access")]
    access: String,
}

fn default_directory_access() -> String {
    "read".to_string()
}

#[derive(Serialize, Deserialize, Clone, Debug, Default)]
#[serde(rename_all = "camelCase")]
struct DesktopConfig {
    allowed_directories: Vec<DirectoryAccessEntry>,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum DirectoryAccessInput {
    Path(String),
    Entry(DirectoryAccessEntry),
}

fn config_dir() -> Result<PathBuf, String> {
    let home = std::env::var("HOME").map_err(|_| "Failed to resolve home directory".to_string())?;
    Ok(PathBuf::from(home).join(".margot"))
}

fn config_path() -> Result<PathBuf, String> {
    Ok(config_dir()?.join("desktop_config.json"))
}

fn normalize_dirs(dirs: Vec<DirectoryAccessInput>) -> Vec<DirectoryAccessEntry> {
    let mut out = Vec::new();
    let mut seen = std::collections::HashSet::new();
    for dir in dirs {
        let (raw_path, raw_access) = match dir {
            DirectoryAccessInput::Path(path) => (path, "read".to_string()),
            DirectoryAccessInput::Entry(entry) => (entry.path, entry.access),
        };
        let item = raw_path.trim();
        if item.is_empty() {
            continue;
        }
        if seen.contains(item) {
            continue;
        }
        seen.insert(item.to_string());
        let access = if raw_access == "read-write" {
            "read-write".to_string()
        } else {
            "read".to_string()
        };
        out.push(DirectoryAccessEntry {
            path: item.to_string(),
            access,
        });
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

    let parsed: serde_json::Value = serde_json::from_str(&raw).unwrap_or_default();
    let allowed_directories = parsed
        .get("allowedDirectories")
        .cloned()
        .and_then(|value| serde_json::from_value::<Vec<DirectoryAccessInput>>(value).ok())
        .unwrap_or_default();

    DesktopConfig {
        allowed_directories: normalize_dirs(allowed_directories),
    }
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
fn set_allowed_directories(
    allowed_directories: Vec<DirectoryAccessInput>,
) -> Result<DesktopConfig, String> {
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
