//! Sakha's desktop capture pill (M4, #44): a global hotkey opens a small always-on-top pill,
//! you type what is on your mind, Enter sends it to Sakha, and the pill tucks itself away.
//!
//! Rust holds the tokens and makes every API call: the refresh token lives in the operating
//! system's credential store and the access token only in memory, so the webview (the pill's
//! UI) never sees either. A capture that cannot be sent is kept sealed on disk and sent later
//! (`outbox`).

pub mod api;
pub mod auth;
pub mod outbox;
pub mod settings;

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use rand::Rng;
use serde::Serialize;
use tauri::menu::{CheckMenuItem, Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_autostart::ManagerExt as _;
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut, ShortcutState};
use tauri_plugin_opener::OpenerExt;
use tokio::sync::{Mutex, Notify};

use api::{Api, ApiError, Dump, Question, Stored, document_type};
use outbox::{KEY_BYTES, Kept, Outbox};
use settings::{DEFAULT_HOTKEY, Settings, parse_hotkey};

const VAULT: &str = "app.pasakha.desktop";
const PILL: &str = "pill";
const SIGN_IN_TIMEOUT: Duration = Duration::from_secs(300);
const MAX_FILE_BYTES: u64 = 10 * 1024 * 1024; // the API's limit (ADR 0025)
const LOOK_AGAIN: Duration = Duration::from_secs(60); // for Sakha, while something is kept
const KEPT: &str = "Kept on this computer. Sakha gets it when it can be reached.";
/// The pill's width, and the most it grows to for a question card.
const PILL_WIDTH: f64 = 560.0;
const PILL_HEIGHTS: (f64, f64) = (128.0, 560.0);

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
    /// Notified to end a sign-in that is waiting for the browser.
    cancel_sign_in: Notify,
    muted: AtomicBool,
    hotkey: std::sync::Mutex<Hotkey>,
    settings_path: PathBuf,
    /// Captures not yet sent; None where the credential store cannot hold its key. Read and
    /// written only while the session lock is held, so two changes never overlap.
    outbox: Option<Outbox>,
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

/// What the credential store says about an entry. "Nothing there" and "could not be read"
/// are different answers: a locked keyring or a store that fails for a moment used to read
/// as nothing stored, and the pill then made a new outbox key (after which the kept captures
/// never opened) or took the person for signed out and cleared what was kept.
#[derive(Debug, PartialEq, Eq)]
enum InStore {
    Value(String),
    Nothing,
    Unreadable,
}

fn stored(name: &str) -> InStore {
    match vault(name).map(|entry| entry.get_password()) {
        Some(Ok(value)) => InStore::Value(value),
        Some(Err(keyring::Error::NoEntry)) => InStore::Nothing,
        _ => InStore::Unreadable,
    }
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

/// The key that seals the kept captures: made on first use and held by the credential store.
/// Only a key that reads back is used; one the store did not keep would seal captures that
/// nothing could open after a restart.
fn outbox_key() -> Option<[u8; KEY_BYTES]> {
    key_from(stored("outbox"), || {
        let mut key = [0u8; KEY_BYTES];
        rand::rng().fill_bytes(&mut key);
        remember("outbox", &STANDARD.encode(key));
        (remembered("outbox").and_then(decode_key)? == key).then_some(key)
    })
}

fn decode_key(stored: String) -> Option<[u8; KEY_BYTES]> {
    <[u8; KEY_BYTES]>::try_from(STANDARD.decode(stored).ok()?).ok()
}

/// The stored key, or a new one only when the store says there is none. A store that could
/// not be read gives no key for this run: nothing is kept, and nothing kept is lost.
fn key_from(
    read: InStore,
    make: impl FnOnce() -> Option<[u8; KEY_BYTES]>,
) -> Option<[u8; KEY_BYTES]> {
    match read {
        InStore::Value(value) => decode_key(value).or_else(make),
        InStore::Nothing => make(),
        InStore::Unreadable => None,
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
    let refresh = match stored("refresh") {
        InStore::Value(refresh) => refresh,
        InStore::Nothing => return Err(ApiError::Unauthorized),
        // Not "signed out": that would clear what is kept. Tried again later.
        InStore::Unreadable => {
            return Err(ApiError::Network(
                "the credential store could not be read".into(),
            ));
        }
    };
    let tokens = match state.api.refresh(&refresh).await {
        Ok(tokens) => tokens,
        Err(ApiError::Unauthorized) => {
            // The session is over, and the next person to sign in may be someone else: what
            // was kept unsent goes with it rather than into their account.
            forget("refresh");
            forget("adult");
            if let Some(outbox) = &state.outbox {
                let _ = outbox.clear();
            }
            return Err(ApiError::Unauthorized);
        }
        Err(other) => return Err(other),
    };
    remember("refresh", &tokens.refresh_token);
    session.access = Some(tokens.access_token.clone());
    session.adult = match state.api.adult(&tokens.access_token).await {
        Ok(adult) => {
            if adult {
                keep_adult(true);
            }
            adult
        }
        // A `/v1/me` that did not answer (asleep, the network back a moment ago) says nothing
        // of their age: what was known stands, rather than the 18+ screen for an hour.
        Err(_) => remembered("adult").is_some(),
    };
    Ok(tokens.access_token)
}

/// What a start with no connection reads to know the person confirmed their age, so it still
/// takes a capture: written whenever the answer is known, not only on a refresh, or the first
/// start after signing in and confirming came up offline asking again with no way to answer.
fn keep_adult(adult: bool) {
    if adult {
        remember("adult", "1");
    } else {
        forget("adult");
    }
}

async fn current(app: &AppHandle, state: &AppState) -> Status {
    let mut session = state.session.lock().await;
    let asked = access(state, &mut session).await;
    let (signed_in, adult) = standing(&asked, session.adult, || remembered("adult").is_some());
    Status {
        signed_in,
        adult,
        muted: state.muted.load(Ordering::Relaxed),
        hotkey: state.hotkey.lock().expect("hotkey lock").label.clone(),
        starts_at_login: app.autolaunch().is_enabled().unwrap_or(false),
    }
}

/// Whether the pill takes a capture now: (signed in, 18 or older confirmed). A start with no
/// connection cannot refresh the session, which used to read as signed out, so the pill
/// asked for a sign-in it could not do instead of keeping the capture for later. Someone
/// with a stored session whose API cannot be reached is still that person; whether they
/// confirmed their age is what the last reachable start remembered.
fn standing(
    asked: &Result<String, ApiError>,
    adult: bool,
    confirmed_before: impl FnOnce() -> bool,
) -> (bool, bool) {
    match asked {
        Ok(_) => (true, adult),
        Err(error) if later(error) => (true, confirmed_before()),
        Err(_) => (false, false),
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
    state.cancel_sign_in.notify_waiters(); // one sign-in at a time: a new one ends the last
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
    let waiting = auth::wait_for_code(listener, &expected, SIGN_IN_TIMEOUT, &state.cancel_sign_in);
    let code = waiting.await.map_err(|e| e.to_string())?;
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
    keep_adult(tokens.adult_confirmed); // the person signing in may not be the last one
    *state.session.lock().await = Session {
        access: Some(tokens.access_token),
        adult: tokens.adult_confirmed,
    };
    Ok(current(&app, &state).await)
}

/// Stops waiting for the browser: the person closed the tab, or changed their mind.
#[tauri::command]
fn cancel_sign_in(state: State<'_, AppState>) {
    state.cancel_sign_in.notify_waiters();
}

#[tauri::command]
async fn confirm_adult(
    app: AppHandle,
    state: State<'_, AppState>,
    notice_version: u32,
) -> Result<Status, String> {
    {
        let mut session = state.session.lock().await;
        let token = access(&state, &mut session).await.map_err(message)?;
        state
            .api
            .confirm_adult(&token, notice_version)
            .await
            .map_err(message)?;
        session.adult = true;
        keep_adult(true);
    }
    Ok(current(&app, &state).await)
}

#[tauri::command]
async fn capture(text: String, state: State<'_, AppState>) -> Result<Dump, String> {
    keep(&state, &text).await
}

/// One capture from the pill: sent now, or kept and sent later when Sakha cannot be reached.
async fn keep(state: &AppState, text: &str) -> Result<Dump, String> {
    let text = text.trim();
    if text.is_empty() {
        return Err("Nothing to send.".into());
    }
    // One id for this capture, however often it is sent: the API stores it once.
    let kept = Kept {
        id: auth::client_id(),
        text: text.to_string(),
        timezone: iana_time_zone::get_timezone().unwrap_or_else(|_| "UTC".into()),
    };
    // Written down before the network is tried, and before waiting on anything else.
    let held = state
        .outbox
        .as_ref()
        .is_some_and(|outbox| outbox.add(kept.clone()).is_ok());
    let sent = send(state, &kept, true).await;
    match sent {
        Err(error) if held && later(&error) => Ok(Dump {
            id: kept.id,
            status: "kept".into(),
            message: KEPT.into(),
        }),
        // Sent, or refused for good: either way it is no longer waiting. Refused, the words
        // stay in the pill's box.
        sent => {
            if let Some(outbox) = &state.outbox {
                let _ = outbox.remove(&kept.id);
            }
            sent.map_err(message)
        }
    }
}

/// Sends one capture: a fresh access token once if the old one expired while the pill was
/// idle, and with `again` the same id once more when nobody answered, since nobody knows
/// whether it arrived. The session is held only while a token is got, never while the API
/// is waited on: a hung API kept a new capture waiting behind the minute's flush.
async fn send(state: &AppState, kept: &Kept, again: bool) -> Result<Dump, ApiError> {
    let token = access(state, &mut *state.session.lock().await).await?;
    let dump = |token: String| async move {
        let api = &state.api;
        api.dump(&token, &kept.text, &kept.timezone, &kept.id).await
    };
    match dump(token.clone()).await {
        Err(ApiError::Unauthorized) => {
            let fresh = {
                let mut session = state.session.lock().await;
                // Another send may have got a fresh one meanwhile: only the refused one goes.
                if session.access.as_deref() == Some(token.as_str()) {
                    session.access = None;
                }
                access(state, &mut session).await?
            };
            dump(fresh).await
        }
        Err(ApiError::Network(_)) if again => dump(token).await,
        other => other,
    }
}

/// Whether a capture that failed is worth keeping: nobody answered, or the API was down or
/// busy. Any other answer is the API's final word on it.
fn later(error: &ApiError) -> bool {
    matches!(
        error,
        ApiError::Network(_) | ApiError::Status(429 | 500..=599)
    )
}

/// Sends what was kept, oldest first, and stops at the first that still gets no answer.
/// Returns the words of any the API refused for good, so they can be put back in front of
/// the person instead of dropped.
async fn flush(state: &AppState) -> Vec<String> {
    let Some(outbox) = &state.outbox else {
        return Vec::new();
    };
    let mut refused = Vec::new();
    for kept in outbox.load() {
        // Tried once each: what gets no answer waits for the next minute.
        match send(state, &kept, false).await {
            Ok(_) => {
                let _ = outbox.remove(&kept.id);
            }
            Err(error) if later(&error) => break,
            Err(ApiError::Unauthorized) => {
                let _ = outbox.clear();
                break;
            }
            Err(_) => {
                let _ = outbox.remove(&kept.id);
                refused.push(kept.text);
            }
        }
    }
    refused
}

/// While the app runs: when something is kept, try to send it, once a minute. Costs one look
/// at the file system a minute when nothing is kept.
async fn keep_flushing(app: AppHandle) {
    loop {
        let state = app.state::<AppState>();
        if state
            .outbox
            .as_ref()
            .is_some_and(|outbox| outbox.path().exists())
        {
            let refused = flush(&state).await;
            if !refused.is_empty() {
                if let Some(window) = app.get_webview_window(PILL) {
                    let _ = window.center();
                    let _ = window.show();
                    let _ = window.set_focus();
                }
                let _ = app.emit_to(PILL, "pill-refused", refused.join("\n"));
            }
        }
        tokio::time::sleep(LOOK_AGAIN).await;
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
    let mime = document_type(&name).ok_or("PDF, Word, text, Markdown or a picture for now.")?;
    let size = tokio::fs::metadata(&path)
        .await
        .map_err(|e| e.to_string())?
        .len();
    if size > MAX_FILE_BYTES {
        return Err("Files up to 10 MB for now.".into());
    }
    let bytes = tokio::fs::read(&path).await.map_err(|e| e.to_string())?;
    let zone = iana_time_zone::get_timezone().unwrap_or_else(|_| "UTC".into());
    // The session lock is held to get a token, not while the file travels: a capture typed
    // meanwhile is not kept waiting behind 10 MB (report 29, D9).
    let token = {
        let mut session = state.session.lock().await;
        access(&state, &mut session).await.map_err(message)?
    };
    match state
        .api
        .upload(&token, &name, bytes.clone(), mime, mine, &zone)
        .await
    {
        Err(ApiError::Unauthorized) => {
            let token = {
                let mut session = state.session.lock().await;
                if session.access.as_deref() == Some(token.as_str()) {
                    session.access = None; // unless someone else already got a new one
                }
                access(&state, &mut session).await.map_err(message)?
            };
            state
                .api
                .upload(&token, &name, bytes, mime, mine, &zone)
                .await
                .map_err(message)
        }
        other => other.map_err(message),
    }
}

/// One call with the access token, and once more with a fresh one when it had expired
/// while the pill was idle. A refused token means the call was not taken, so it is safe again.
async fn authorized<T, F, Fut>(state: &AppState, call: F) -> Result<T, String>
where
    F: Fn(String) -> Fut,
    Fut: std::future::Future<Output = Result<T, ApiError>>,
{
    let token = {
        let mut session = state.session.lock().await;
        access(state, &mut session).await.map_err(message)?
    };
    match call(token.clone()).await {
        Err(ApiError::Unauthorized) => {
            let token = {
                let mut session = state.session.lock().await;
                if session.access.as_deref() == Some(token.as_str()) {
                    session.access = None; // unless someone else already got a new one
                }
                access(state, &mut session).await.map_err(message)?
            };
            call(token).await.map_err(message)
        }
        other => other.map_err(message),
    }
}

/// The questions waiting for the person (C1): the pill shows the first.
#[tauri::command]
async fn questions(state: State<'_, AppState>) -> Result<Vec<Question>, String> {
    let api = &state.api;
    authorized(&state, |token| async move { api.questions(&token).await }).await
}

#[tauri::command]
async fn answer(
    id: String,
    chosen: Vec<String>,
    other: Option<String>,
    skip: bool,
    state: State<'_, AppState>,
) -> Result<(), String> {
    let zone = iana_time_zone::get_timezone().unwrap_or_else(|_| "UTC".into());
    authorized(&state, |token| {
        let (id, chosen, other, zone) = (&id, &chosen, other.as_deref(), &zone);
        let api = &state.api;
        async move { api.answer(&token, id, chosen, other, skip, zone).await }
    })
    .await
}

/// "Not now" on a question: when it comes back.
#[tauri::command]
async fn put_off(id: String, state: State<'_, AppState>) -> Result<String, String> {
    authorized(&state, |token| {
        let (api, id) = (&state.api, &id);
        async move { api.later(&token, id).await }
    })
    .await
}

/// The pill's height follows what it shows: a question card needs more than the capture box.
/// Grown downward from where it was centred, it is moved up when it would pass the bottom of
/// the screen's work area (the taskbar's edge on a 768-pixel screen).
#[tauri::command]
fn fit(height: f64, app: AppHandle) {
    let Some(window) = app.get_webview_window(PILL) else {
        return;
    };
    let (low, high) = PILL_HEIGHTS;
    let height = height.clamp(low, high);
    let _ = window.set_size(tauri::LogicalSize::new(PILL_WIDTH, height));
    let (Ok(Some(screen)), Ok(at), Ok(scale)) = (
        window.current_monitor(),
        window.outer_position(),
        window.scale_factor(),
    ) else {
        return;
    };
    let area = screen.work_area();
    let tall = (height * scale).round() as u32;
    if let Some(top) = kept_on_screen(at.y, tall, area.position.y, area.size.height) {
        let _ = window.set_position(tauri::PhysicalPosition::new(at.x, top));
    }
}

/// Where the pill's top goes so that a pill `height` tall ends inside an area starting at
/// `area_top`, `area_height` tall; None when it already does. Never above the area's top.
fn kept_on_screen(top: i32, height: u32, area_top: i32, area_height: u32) -> Option<i32> {
    let bottom = i64::from(area_top) + i64::from(area_height);
    let over = i64::from(top) + i64::from(height) - bottom;
    (over > 0).then(|| (i64::from(top) - over).max(i64::from(area_top)) as i32)
}

#[tauri::command]
async fn sign_out(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    {
        let mut session = state.session.lock().await;
        // A token past its hour is refused, and the sign-in would live on at the server for
        // its refresh token's 90 days: then a fresh token from the refresh token signs out.
        let first = match session.access.take() {
            Some(token) => state.api.sign_out(&token).await,
            None => Err(ApiError::Unauthorized),
        };
        if matches!(first, Err(ApiError::Unauthorized)) {
            if let Ok(fresh) = access(&state, &mut session).await {
                let _ = state.api.sign_out(&fresh).await;
            }
            session.access = None;
        }
        forget("refresh");
        forget("adult");
        if let Some(outbox) = &state.outbox {
            let _ = outbox.clear();
        }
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
            let outbox_path = app.path().app_data_dir()?.join("outbox.bin");
            app.manage(AppState {
                api: Api::new(api_url()),
                session: Mutex::new(Session::default()),
                cancel_sign_in: Notify::new(),
                muted: AtomicBool::new(false),
                hotkey: std::sync::Mutex::new(Hotkey { shortcut, label }),
                settings_path,
                outbox: outbox_key().map(|key| Outbox::new(outbox_path, key)),
            });
            tauri::async_runtime::spawn(keep_flushing(app.handle().clone()));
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
            cancel_sign_in,
            confirm_adult,
            capture,
            upload,
            questions,
            answer,
            put_off,
            fit,
            sign_out,
            hide
        ])
        .run(tauri::generate_context!())
        .expect("Sakha's desktop app failed to start");
}

#[cfg(test)]
mod tests {
    use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
    use std::sync::{Arc, Mutex as Lock};

    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::TcpListener;

    use super::*;

    /// A stand-in API on a local port. It notes the body of each capture and answers with
    /// `status`; 0 hangs up without a word, as a lost connection does.
    async fn fake_api(status: Arc<AtomicU16>, seen: Arc<Lock<Vec<serde_json::Value>>>) -> String {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let base = format!("http://{}", listener.local_addr().unwrap());
        tokio::spawn(async move {
            while let Ok((mut stream, _)) = listener.accept().await {
                let mut request = Vec::new();
                let mut chunk = [0u8; 4096];
                let body = loop {
                    let Ok(read) = stream.read(&mut chunk).await else {
                        break None;
                    };
                    request.extend_from_slice(&chunk[..read]);
                    let text = String::from_utf8_lossy(&request).to_string();
                    let Some((head, body)) = text.split_once("\r\n\r\n") else {
                        continue;
                    };
                    let length: usize = head
                        .lines()
                        .find_map(|l| {
                            l.to_ascii_lowercase()
                                .strip_prefix("content-length: ")?
                                .parse()
                                .ok()
                        })
                        .unwrap_or(0);
                    if body.len() >= length {
                        break Some(body.to_string());
                    }
                };
                let code = status.load(Ordering::Relaxed);
                if let (Some(body), true) = (body, code != 0) {
                    seen.lock()
                        .unwrap()
                        .push(serde_json::from_str(&body).unwrap());
                    let answer = r#"{"id":"d1","status":"queued","message":"Got it."}"#;
                    let reply = format!(
                        "HTTP/1.1 {code} X\r\ncontent-type: application/json\r\n\
                         content-length: {}\r\nconnection: close\r\n\r\n{answer}",
                        answer.len()
                    );
                    let _ = stream.write_all(reply.as_bytes()).await;
                }
            }
        });
        base
    }

    fn state(base: &str, name: &str) -> AppState {
        let dir = std::env::temp_dir().join(format!("sakha-pill-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let (shortcut, label) = parse_hotkey(DEFAULT_HOTKEY).unwrap();
        AppState {
            api: Api::new(base),
            // Signed in, so no test reaches for the machine's credential store.
            session: Mutex::new(Session {
                access: Some("token".into()),
                adult: true,
            }),
            cancel_sign_in: Notify::new(),
            muted: AtomicBool::new(false),
            hotkey: std::sync::Mutex::new(Hotkey { shortcut, label }),
            settings_path: dir.join("settings.json"),
            outbox: Some(Outbox::new(dir.join("outbox.bin"), [9; KEY_BYTES])),
        }
    }

    #[tokio::test]
    async fn a_capture_nobody_answers_is_kept_and_sent_later_with_its_own_id() {
        let (status, seen) = (Arc::new(AtomicU16::new(0)), Arc::default());
        let state = state(&fake_api(status.clone(), Arc::clone(&seen)).await, "kept");
        let outbox = state.outbox.as_ref().unwrap();

        let first = keep(&state, " buy milk ").await.unwrap();
        assert_eq!(
            (first.status.as_str(), first.message.as_str()),
            ("kept", KEPT)
        );
        status.store(503, Ordering::Relaxed); // down is kept too
        assert_eq!(keep(&state, "call Sita").await.unwrap().status, "kept");
        let waiting = outbox.load();
        assert_eq!(
            waiting.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(),
            ["buy milk", "call Sita"]
        );

        // Still down: nothing is lost by trying.
        assert!(flush(&state).await.is_empty());
        assert_eq!(outbox.load(), waiting);

        status.store(202, Ordering::Relaxed);
        seen.lock().unwrap().clear();
        assert!(flush(&state).await.is_empty());
        let sent: Vec<(String, String)> = seen
            .lock()
            .unwrap()
            .iter()
            .map(|body| {
                (
                    body["id"].as_str().unwrap().into(),
                    body["text"].as_str().unwrap().into(),
                )
            })
            .collect();
        let kept: Vec<(String, String)> = waiting.into_iter().map(|k| (k.id, k.text)).collect();
        assert_eq!(sent, kept); // oldest first, each with the id it was written down with
        assert!(outbox.load().is_empty());

        // Reachable again, a capture is sent at once and nothing stays behind.
        assert_eq!(keep(&state, "pay rent").await.unwrap().message, "Got it.");
        assert!(outbox.load().is_empty());
    }

    #[tokio::test]
    async fn a_capture_is_written_down_before_anything_is_waited_on() {
        let (status, seen) = (Arc::new(AtomicU16::new(0)), Arc::default());
        let state = Arc::new(state(&fake_api(status, seen).await, "first"));
        // The minute's flush, or a sign-in, has the session while the API hangs.
        let held = state.session.lock().await;
        let keeping = {
            let state = Arc::clone(&state);
            tokio::spawn(async move { keep(&state, "call the bank").await })
        };
        tokio::time::sleep(std::time::Duration::from_millis(200)).await;
        let waiting = state.outbox.as_ref().unwrap().load();
        assert_eq!(
            waiting.iter().map(|k| k.text.as_str()).collect::<Vec<_>>(),
            ["call the bank"]
        );
        drop(held);
        assert_eq!(keeping.await.unwrap().unwrap().status, "kept");
    }

    #[tokio::test]
    async fn a_refusal_is_final_and_gives_the_words_back() {
        let (status, seen) = (Arc::new(AtomicU16::new(0)), Arc::default());
        let state = state(&fake_api(status.clone(), seen).await, "refused");
        let outbox = state.outbox.as_ref().unwrap();
        keep(&state, "too much").await.unwrap();
        status.store(422, Ordering::Relaxed);
        // Kept earlier, refused now: handed back, not dropped in silence.
        let refused = flush(&state).await;
        assert_eq!(refused, ["too much"]);
        assert!(outbox.load().is_empty());
        // Refused at once, it is not kept: the pill still has the words.
        assert!(keep(&state, "again").await.is_err());
        assert!(outbox.load().is_empty());
        assert_eq!(keep(&state, "   ").await.unwrap_err(), "Nothing to send.");
    }

    #[test]
    fn a_store_that_cannot_be_read_gives_no_key_and_makes_none() {
        let made = [9u8; KEY_BYTES];
        let kept = STANDARD.encode([5u8; KEY_BYTES]);
        assert_eq!(
            key_from(InStore::Value(kept), || panic!("a stored key is used")),
            Some([5u8; KEY_BYTES])
        );
        assert_eq!(key_from(InStore::Nothing, || Some(made)), Some(made));
        // A new key here would leave the kept captures under one that is never read again.
        assert_eq!(
            key_from(InStore::Unreadable, || panic!("no key is made")),
            None
        );
        // A stored value that is not a key is replaced: nothing can be under it.
        assert_eq!(
            key_from(InStore::Value("not a key".into()), || Some(made)),
            Some(made)
        );
    }

    #[test]
    fn a_pill_grown_for_a_card_stays_above_the_taskbar() {
        // 1366x768 with a 40-pixel taskbar: centred at 320, 128 tall, then a card.
        assert_eq!(kept_on_screen(320, 128, 0, 728), None);
        assert_eq!(kept_on_screen(320, 460, 0, 728), Some(268));
        // Taller than the area: its top stays on screen.
        assert_eq!(kept_on_screen(320, 900, 0, 728), Some(0));
        // A second screen above the first.
        assert_eq!(kept_on_screen(-500, 460, -768, 728), None); // ends at its edge
        assert_eq!(kept_on_screen(-300, 460, -768, 728), Some(-500));
    }

    #[test]
    fn a_start_with_no_connection_is_not_a_sign_out() {
        let reached: Result<String, ApiError> = Ok("token".into());
        assert_eq!(
            standing(&reached, true, || panic!("not asked")),
            (true, true)
        );
        assert_eq!(
            standing(&reached, false, || panic!("not asked")),
            (true, false)
        );
        for unreachable in [ApiError::Network("no route".into()), ApiError::Status(503)] {
            assert_eq!(standing(&Err(unreachable), false, || true), (true, true));
        }
        let never_confirmed = Err(ApiError::Network("no route".into()));
        assert_eq!(standing(&never_confirmed, false, || false), (true, false));
        // Refused for good: signed out, whatever was remembered.
        let refused = Err(ApiError::Unauthorized);
        assert_eq!(standing(&refused, true, || true), (false, false));
    }
}
