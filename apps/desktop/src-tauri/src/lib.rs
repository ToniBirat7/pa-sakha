//! Sakha's desktop capture pill (M4, #44): a global hotkey opens a small always-on-top pill,
//! you type what is on your mind, Enter sends it to Sakha, and the pill tucks itself away.
//!
//! Rust holds the tokens and makes every API call: the refresh token lives in the operating
//! system's credential store and the access token only in memory, so the webview (the pill's
//! UI) never sees either.

pub mod api;
pub mod auth;
pub mod settings;

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use serde::Serialize;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_autostart::ManagerExt as _;
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};
use tauri_plugin_opener::OpenerExt;
use tokio::sync::Mutex;

use api::{Api, ApiError, Dump, Stored, document_type};
use settings::{DEFAULT_HOTKEY, Settings, parse_hotkey};

const VAULT: &str = "app.pasakha.desktop";
const PILL: &str = "pill";
const SIGN_IN_TIMEOUT: Duration = Duration::from_secs(300);
const MAX_FILE_BYTES: u64 = 10 * 1024 * 1024; // the API's limit (ADR 0025)

fn api_url() -> &'static str {
    option_env!("PA_SAKHA_API_URL").unwrap_or("http://127.0.0.1:8000")
}

#[derive(Default)]
struct Session {
    access: Option<String>,
    adult: bool,
}

struct Hotkey {
    shortcut: Shortcut,
    label: String,
}

struct AppState {
    api: Api,
    session: Mutex<Session>,
    muted: AtomicBool,
    hotkey: std::sync::Mutex<Hotkey>,
    settings_path: PathBuf,
}

#[derive(Serialize)]
struct Status {
    signed_in: bool,
    adult: bool,
    muted: bool,
    hotkey: String,
    starts_at_login: bool,
}

fn vault(name: &str) -> Option<keyring::Entry> {
    keyring::Entry::new(VAULT, name).ok()
}

fn remembered(name: &str) -> Option<String> {
    vault(name).and_then(|entry| entry.get_password().ok())
}

fn remember(name: &str, value: &str) {
    if let Some(entry) = vault(name) {
        let _ = entry.set_password(value);
    }
}

fn forget(name: &str) {
    if let Some(entry) = vault(name) {
        let _ = entry.delete_credential();
    }
}

fn message(error: ApiError) -> String {
    match error {
        ApiError::Unauthorized => "Signed out. Sign in again from the tray.".into(),
        other => other.to_string(),
    }
}

/// An access token: the one in memory, or a fresh one from the stored refresh token.
async fn access(state: &AppState, session: &mut Session) -> Result<String, ApiError> {
    if let Some(token) = &session.access {
        return Ok(token.clone());
    }
    let refresh = remembered("refresh").ok_or(ApiError::Unauthorized)?;
    let tokens = match state.api.refresh(&refresh).await {
        Ok(tokens) => tokens,
        Err(ApiError::Unauthorized) => {
            forget("refresh");
            return Err(ApiError::Unauthorized);
        }
        Err(other) => return Err(other),
    };
    remember("refresh", &tokens.refresh_token);
    session.access = Some(tokens.access_token.clone());
    session.adult = state.api.adult(&tokens.access_token).await.unwrap_or(false);
    Ok(tokens.access_token)
}

async fn current(app: &AppHandle, state: &AppState) -> Status {
    let mut session = state.session.lock().await;
    let signed_in = access(state, &mut session).await.is_ok();
    Status {
        signed_in,
        adult: signed_in && session.adult,
        muted: state.muted.load(Ordering::Relaxed),
        hotkey: state.hotkey.lock().expect("hotkey lock").label.clone(),
        starts_at_login: app.autolaunch().is_enabled().unwrap_or(false),
    }
}

#[tauri::command]
async fn status(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    Ok(current(&app, &state).await)
}

/// Swaps the capture shortcut: the new one is registered before the old one is let go, so a
/// shortcut another app holds leaves the current one working.
#[tauri::command]
async fn set_hotkey(
    accelerator: String,
    app: AppHandle,
    state: State<'_, AppState>,
) -> Result<Status, String> {
    let (shortcut, label) = parse_hotkey(&accelerator)?;
    let old = state.hotkey.lock().expect("hotkey lock").shortcut;
    if shortcut != old {
        app.global_shortcut()
            .register(shortcut)
            .map_err(|_| format!("{label} is taken by another app or the system. Try another."))?;
        let _ = app.global_shortcut().unregister(old);
        *state.hotkey.lock().expect("hotkey lock") = Hotkey {
            shortcut,
            label: label.clone(),
        };
        let saved = Settings { hotkey: label };
        saved
            .save(&state.settings_path)
            .map_err(|e| e.to_string())?;
    }
    Ok(current(&app, &state).await)
}

#[tauri::command]
async fn sign_in(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    let pkce = auth::pkce();
    let expected = auth::state();
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0")
        .await
        .map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let redirect = format!("http://127.0.0.1:{port}/callback");
    let url = state
        .api
        .authorize(&redirect, &pkce.challenge, &expected)
        .await
        .map_err(message)?;
    app.opener()
        .open_url(url, None::<&str>)
        .map_err(|e| e.to_string())?;
    let code = tokio::time::timeout(SIGN_IN_TIMEOUT, auth::receive_code(listener, &expected))
        .await
        .map_err(|_| "Sign-in timed out. Try again.".to_string())?
        .map_err(|e| e.to_string())?;
    let device = remembered("device");
    let tokens = state
        .api
        .token(&code, &pkce.verifier, device.as_deref())
        .await
        .map_err(message)?;
    remember("refresh", &tokens.refresh_token);
    if let Some(device) = &tokens.device_id {
        remember("device", device);
    }
    *state.session.lock().await = Session {
        access: Some(tokens.access_token),
        adult: tokens.adult_confirmed,
    };
    Ok(current(&app, &state).await)
}

#[tauri::command]
async fn confirm_adult(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    {
        let mut session = state.session.lock().await;
        let token = access(&state, &mut session).await.map_err(message)?;
        state.api.confirm_adult(&token).await.map_err(message)?;
        session.adult = true;
    }
    Ok(current(&app, &state).await)
}

#[tauri::command]
async fn capture(text: String, state: State<'_, AppState>) -> Result<Dump, String> {
    let text = text.trim();
    if text.is_empty() {
        return Err("Nothing to send.".into());
    }
    let zone = iana_time_zone::get_timezone().unwrap_or_else(|_| "UTC".into());
    let mut session = state.session.lock().await;
    let token = access(&state, &mut session).await.map_err(message)?;
    // One id for this capture, whatever is resent below: the API stores it once.
    let id = auth::client_id();
    match state.api.dump(&token, text, &zone, &id).await {
        Err(ApiError::Unauthorized) => {
            // The access token expired while the pill was idle: refresh once and resend.
            session.access = None;
            let token = access(&state, &mut session).await.map_err(message)?;
            state
                .api
                .dump(&token, text, &zone, &id)
                .await
                .map_err(message)
        }
        // No answer at all: nobody knows whether it arrived, so send the same id once more.
        Err(ApiError::Network(_)) => state
            .api
            .dump(&token, text, &zone, &id)
            .await
            .map_err(message),
        other => other.map_err(message),
    }
}

/// A file dropped on the pill: read here, sent with the token the webview never sees.
#[tauri::command]
async fn upload(path: String, mine: bool, state: State<'_, AppState>) -> Result<Stored, String> {
    let path = PathBuf::from(path);
    let name = path
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or("That file has no name Sakha can read.")?
        .to_string();
    let mime = document_type(&name).ok_or("PDF, Word, text or Markdown files for now.")?;
    let size = tokio::fs::metadata(&path)
        .await
        .map_err(|e| e.to_string())?
        .len();
    if size > MAX_FILE_BYTES {
        return Err("Files up to 10 MB for now.".into());
    }
    let bytes = tokio::fs::read(&path).await.map_err(|e| e.to_string())?;
    let zone = iana_time_zone::get_timezone().unwrap_or_else(|_| "UTC".into());
    let mut session = state.session.lock().await;
    let token = access(&state, &mut session).await.map_err(message)?;
    match state
        .api
        .upload(&token, &name, bytes.clone(), mime, mine, &zone)
        .await
    {
        Err(ApiError::Unauthorized) => {
            session.access = None;
            let token = access(&state, &mut session).await.map_err(message)?;
            state
                .api
                .upload(&token, &name, bytes, mime, mine, &zone)
                .await
                .map_err(message)
        }
        other => other.map_err(message),
    }
}

#[tauri::command]
async fn sign_out(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    {
        let mut session = state.session.lock().await;
        if let Some(token) = session.access.take() {
            state.api.sign_out(&token).await;
        }
        forget("refresh");
    }
    Ok(current(&app, &state).await)
}

#[tauri::command]
fn hide(app: AppHandle) {
    if let Some(window) = app.get_webview_window(PILL) {
        let _ = window.hide();
    }
}

fn show(app: &AppHandle, event: &str) {
    let Some(window) = app.get_webview_window(PILL) else {
        return;
    };
    let _ = window.center();
    let _ = window.show();
    let _ = window.set_focus();
    let _ = app.emit_to(PILL, event, ());
}

fn toggle(app: &AppHandle) {
    match app.get_webview_window(PILL) {
        Some(window) if window.is_visible().unwrap_or(false) => {
            let _ = window.hide();
        }
        _ => show(app, "pill-shown"),
    }
}

fn tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "Capture", true, None::<&str>)?;
    let mute = CheckMenuItem::with_id(app, "mute", "Mute listening", true, false, None::<&str>)?;
    let shortcut = MenuItem::with_id(app, "hotkey", "Change shortcut", true, None::<&str>)?;
    let starts = app.autolaunch().is_enabled().unwrap_or(false);
    let login = CheckMenuItem::with_id(app, "login", "Start at login", true, starts, None::<&str>)?;
    let out = MenuItem::with_id(app, "sign_out", "Sign out", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Sakha", true, None::<&str>)?;
    let gap = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(
        app,
        &[&open, &mute, &gap, &shortcut, &login, &gap, &out, &quit],
    )?;
    let mut builder = TrayIconBuilder::with_id("sakha")
        .tooltip("Sakha")
        .menu(&menu);
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder
        .on_menu_event(move |app, event| match event.id.as_ref() {
            "open" => toggle(app),
            "mute" => {
                // Nothing listens yet (voice arrives in #45); the switch is kept for it.
                let state = app.state::<AppState>();
                let muted = !state.muted.load(Ordering::Relaxed);
                state.muted.store(muted, Ordering::Relaxed);
            }
            "hotkey" => show(app, "pill-hotkey"),
            "login" => {
                // The check mark flips on click; make the system match it, or put it back.
                let launcher = app.autolaunch();
                let result = if launcher.is_enabled().unwrap_or(false) {
                    launcher.disable()
                } else {
                    launcher.enable()
                };
                if let Err(error) = result {
                    eprintln!("start at login could not be changed: {error}");
                }
                let _ = login.set_checked(launcher.is_enabled().unwrap_or(false));
            }
            "sign_out" => {
                let app = app.clone();
                tauri::async_runtime::spawn(async move {
                    let _ = sign_out(app.clone(), app.state::<AppState>()).await;
                    let _ = app.emit_to(PILL, "pill-shown", ());
                });
            }
            "quit" => app.exit(0),
            _ => {}
        })
        .build(app)?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_autostart::Builder::new().build())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(|app, shortcut, event| {
                    let ours = app
                        .state::<AppState>()
                        .hotkey
                        .lock()
                        .expect("hotkey lock")
                        .shortcut;
                    if shortcut == &ours && event.state() == ShortcutState::Pressed {
                        toggle(app);
                    }
                })
                .build(),
        )
        .setup(|app| {
            let settings_path = app.path().app_config_dir()?.join("settings.json");
            let saved = Settings::load(&settings_path);
            let (shortcut, label) = parse_hotkey(&saved.hotkey)
                .or_else(|_| parse_hotkey(DEFAULT_HOTKEY))
                .expect("the default shortcut parses");
            app.manage(AppState {
                api: Api::new(api_url()),
                session: Mutex::new(Session::default()),
                muted: AtomicBool::new(false),
                hotkey: std::sync::Mutex::new(Hotkey { shortcut, label }),
                settings_path,
            });
            tray(app.handle())?;
            // On Wayland a global hotkey may be refused; the tray still opens the pill.
            if let Err(error) = app.global_shortcut().register(shortcut) {
                eprintln!("the capture hotkey is unavailable: {error}");
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            status,
            set_hotkey,
            sign_in,
            confirm_adult,
            capture,
            upload,
            sign_out,
            hide
        ])
        .run(tauri::generate_context!())
        .expect("Sakha's desktop app failed to start");
}
