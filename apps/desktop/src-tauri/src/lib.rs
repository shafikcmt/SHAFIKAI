//! Shafik AI desktop companion. A thin client: the window is plain HTML, and this core talks
//! to the cloud API with a device token kept in the OS credential store. The page never sees
//! the token and has no file, shell or network access of its own.

mod api;
mod config;
mod sse;
mod store;

use std::sync::Mutex;

use futures_util::StreamExt;
use reqwest::Method;
use serde::Serialize;
use serde_json::{json, Value};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, State, WebviewWindow};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_opener::OpenerExt;

use api::{Api, SIGNED_OUT};
use store::Session;

struct Pending {
    link: String,
}

struct AppState {
    api: Api,
    session: Mutex<Option<Session>>,
    conversation: Mutex<Option<String>>,
    pending: Mutex<Option<Pending>>,
    generation: Mutex<u64>,
}

impl AppState {
    fn session(&self) -> Result<Session, String> {
        self.session
            .lock()
            .unwrap()
            .clone()
            .ok_or_else(|| SIGNED_OUT.to_string())
    }

    fn forget(&self, app: &AppHandle) {
        store::clear();
        *self.session.lock().unwrap() = None;
        *self.conversation.lock().unwrap() = None;
        let _ = app.emit("sign-in", json!({"status": "error", "code": SIGNED_OUT}));
    }

    /// Run an API call; a 401 means the device was signed out on the website.
    fn check<T>(&self, app: &AppHandle, result: Result<T, String>) -> Result<T, String> {
        if matches!(&result, Err(e) if e == SIGNED_OUT) {
            self.forget(app);
            return Err("This computer was signed out. Sign in again.".into());
        }
        result
    }

    fn ws_path(&self, session: &Session, rest: &str) -> String {
        format!("/api/workspaces/{}/{}", session.workspace_id, rest)
    }
}

#[derive(Serialize)]
struct Status {
    signed_in: bool,
    device_name: String,
    assistant_name: String,
}

#[tauri::command]
async fn session_status(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    let Ok(session) = state.session() else {
        return Ok(Status {
            signed_in: false,
            device_name: config::device_name(),
            assistant_name: String::new(),
        });
    };
    let res = state
        .api
        .request(
            Method::GET,
            &state.ws_path(&session, "persona/"),
            Some(&session.token),
        )
        .send()
        .await;
    let name = match api::json(res).await {
        Ok(persona) => persona
            .get("name")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_string(),
        Err(e) if e == SIGNED_OUT => {
            state.forget(&app);
            return Ok(Status {
                signed_in: false,
                device_name: session.device_name,
                assistant_name: String::new(),
            });
        }
        Err(_) => String::new(), // offline: still show the bar
    };
    Ok(Status {
        signed_in: true,
        device_name: session.device_name,
        assistant_name: name,
    })
}

#[derive(Serialize)]
struct SignInStart {
    user_code: String,
}

#[tauri::command]
async fn start_sign_in(app: AppHandle, state: State<'_, AppState>) -> Result<SignInStart, String> {
    let name = config::device_name();
    let res = state
        .api
        .request(Method::POST, "/api/devices/start/", None)
        .json(&json!({"name": name, "platform": config::platform()}))
        .send()
        .await;
    let body = api::json(res).await?;
    let field = |key: &str| {
        body.get(key)
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_string()
    };
    let (device_code, user_code, link) = (
        field("device_code"),
        field("user_code"),
        field("verification_uri_complete"),
    );
    // Open only a plain https page (or a local one while developing) in the browser.
    config::api_base(link.split('?').next().unwrap_or_default())
        .map_err(|_| "The server sent an unexpected sign-in link.".to_string())?;
    let interval = body
        .get("interval")
        .and_then(Value::as_u64)
        .unwrap_or(5)
        .max(1);
    let generation = {
        let mut g = state.generation.lock().unwrap();
        *g += 1;
        *g
    };
    *state.pending.lock().unwrap() = Some(Pending { link: link.clone() });
    let _ = app.opener().open_url(&link, None::<&str>);
    tauri::async_runtime::spawn(poll(app.clone(), device_code, name, interval, generation));
    Ok(SignInStart { user_code })
}

async fn poll(
    app: AppHandle,
    device_code: String,
    name: String,
    mut interval: u64,
    generation: u64,
) {
    let state = app.state::<AppState>();
    loop {
        tokio::time::sleep(std::time::Duration::from_secs(interval)).await;
        if *state.generation.lock().unwrap() != generation {
            return; // cancelled or restarted
        }
        let res = state
            .api
            .request(Method::POST, "/api/devices/token/", None)
            .json(&json!({"device_code": device_code}))
            .send()
            .await;
        let Ok(res) = res else { continue }; // offline for a moment: keep trying
        let ok = res.status().is_success();
        let body: Value = res.json().await.unwrap_or(Value::Null);
        if ok {
            let session = Session {
                token: body
                    .get("access_token")
                    .and_then(Value::as_str)
                    .unwrap_or_default()
                    .to_string(),
                workspace_id: body
                    .get("workspace_id")
                    .and_then(Value::as_str)
                    .unwrap_or_default()
                    .to_string(),
                device_name: name,
            };
            if let Err(e) = store::save(&session) {
                // Keep it for this run only, and say so.
                let _ = app.emit(
                    "sign-in",
                    json!({"status": "error", "code": "store", "detail": e}),
                );
            }
            *state.session.lock().unwrap() = Some(session);
            *state.pending.lock().unwrap() = None;
            let _ = app.emit("sign-in", json!({"status": "done"}));
            return;
        }
        match body.get("error").and_then(Value::as_str).unwrap_or("") {
            "authorization_pending" => {}
            "slow_down" => interval += 5,
            code => {
                *state.pending.lock().unwrap() = None;
                let _ = app.emit("sign-in", json!({"status": "error", "code": code}));
                return;
            }
        }
    }
}

#[tauri::command]
fn open_sign_in_page(app: AppHandle, state: State<'_, AppState>) -> Result<(), String> {
    if let Some(p) = state.pending.lock().unwrap().as_ref() {
        app.opener()
            .open_url(&p.link, None::<&str>)
            .map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn cancel_sign_in(state: State<'_, AppState>) {
    // A new generation stops the polling task at its next turn.
    *state.generation.lock().unwrap() += 1;
    state.pending.lock().unwrap().take();
}

#[tauri::command]
async fn sign_out(state: State<'_, AppState>) -> Result<(), String> {
    if let Ok(session) = state.session() {
        // Best effort: revoke on the server, then forget locally either way.
        let _ = state
            .api
            .request(Method::DELETE, "/api/devices/self/", Some(&session.token))
            .send()
            .await;
    }
    store::clear();
    *state.session.lock().unwrap() = None;
    *state.conversation.lock().unwrap() = None;
    Ok(())
}

async fn conversation_id(state: &AppState, session: &Session) -> Result<String, String> {
    if let Some(id) = state.conversation.lock().unwrap().clone() {
        return Ok(id);
    }
    let res = state
        .api
        .request(
            Method::POST,
            &state.ws_path(session, "conversations/"),
            Some(&session.token),
        )
        .json(&json!({"title": "Desktop"}))
        .send()
        .await;
    let body = api::json(res).await?;
    let id = body
        .get("id")
        .and_then(Value::as_str)
        .ok_or("No conversation id.")?
        .to_string();
    *state.conversation.lock().unwrap() = Some(id.clone());
    Ok(id)
}

#[tauri::command]
async fn send_message(
    app: AppHandle,
    state: State<'_, AppState>,
    text: String,
) -> Result<(), String> {
    let result = stream_reply(&app, &state, text).await;
    state.check(&app, result)
}

async fn stream_reply(app: &AppHandle, state: &AppState, text: String) -> Result<(), String> {
    let session = state.session()?;
    let text: String = text.trim().chars().take(8000).collect();
    if text.is_empty() {
        return Ok(());
    }
    let chat = conversation_id(state, &session).await?;
    let res = state
        .api
        .request(
            Method::POST,
            &state.ws_path(&session, &format!("conversations/{chat}/messages/")),
            Some(&session.token),
        )
        .header("Accept", "text/event-stream, application/json;q=0.9")
        .json(&json!({"content": text}))
        .send()
        .await
        .map_err(|_| "Cannot reach Shafik AI. Check the internet connection.".to_string())?;
    if res.status() == reqwest::StatusCode::NOT_FOUND {
        *state.conversation.lock().unwrap() = None; // deleted on the web: start a new one next time
    }
    if !res.status().is_success() {
        return Err(api::error_text(res).await);
    }
    let mut parser = sse::SseParser::default();
    let mut body = res.bytes_stream();
    let mut pending = Vec::new();
    while let Some(chunk) = body.next().await {
        let chunk = chunk.map_err(|_| "The connection dropped.".to_string())?;
        pending.extend_from_slice(&chunk);
        // Only hand complete UTF-8 to the parser (Bangla is multi-byte).
        let valid = match std::str::from_utf8(&pending) {
            Ok(_) => pending.len(),
            Err(e) => e.valid_up_to(),
        };
        let text = String::from_utf8(pending.drain(..valid).collect()).unwrap_or_default();
        for event in parser.push(&text) {
            let data: Value = serde_json::from_str(&event.data).unwrap_or(Value::Null);
            match event.event.as_str() {
                "delta" => {
                    let delta = data.get("text").and_then(Value::as_str).unwrap_or_default();
                    let _ = app.emit("chat", json!({"kind": "delta", "text": delta}));
                }
                "done" => {
                    let content = data
                        .pointer("/message/content")
                        .and_then(Value::as_str)
                        .unwrap_or_default();
                    let _ = app.emit("chat", json!({"kind": "done", "text": content}));
                }
                "error" => {
                    let detail = data
                        .get("detail")
                        .and_then(Value::as_str)
                        .unwrap_or("Something went wrong.");
                    let _ = app.emit("chat", json!({"kind": "error", "detail": detail}));
                }
                _ => {}
            }
        }
    }
    Ok(())
}

#[tauri::command]
async fn transcribe(
    app: AppHandle,
    state: State<'_, AppState>,
    request: tauri::ipc::Request<'_>,
) -> Result<String, String> {
    let tauri::ipc::InvokeBody::Raw(audio) = request.body() else {
        return Err("No audio.".into());
    };
    if audio.is_empty() || audio.len() > 3 * 1024 * 1024 {
        return Err("The recording is empty or too long.".into());
    }
    let duration = request
        .headers()
        .get("x-duration-ms")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.parse::<u64>().ok())
        .unwrap_or(0);
    let audio = audio.clone();
    let result = async {
        let session = state.session()?;
        let form = reqwest::multipart::Form::new()
            .part(
                "audio",
                reqwest::multipart::Part::bytes(audio).file_name("voice"),
            )
            .text("duration_ms", duration.to_string())
            .text("language", "");
        let res = state
            .api
            .request(
                Method::POST,
                &state.ws_path(&session, "voice/transcribe/"),
                Some(&session.token),
            )
            .multipart(form)
            .send()
            .await;
        let body = api::json(res).await?;
        Ok(body
            .get("text")
            .and_then(Value::as_str)
            .unwrap_or_default()
            .to_string())
    }
    .await;
    state.check(&app, result)
}

#[tauri::command]
async fn pending_approvals(app: AppHandle, state: State<'_, AppState>) -> Result<Value, String> {
    let result = async {
        let session = state.session()?;
        let res = state
            .api
            .request(
                Method::GET,
                &state.ws_path(&session, "approvals/?status=pending"),
                Some(&session.token),
            )
            .send()
            .await;
        api::json(res).await
    }
    .await;
    state.check(&app, result)
}

#[tauri::command]
async fn decide_approval(
    app: AppHandle,
    state: State<'_, AppState>,
    id: String,
    approve: bool,
) -> Result<Value, String> {
    // The id goes into a URL path, so accept only a UUID.
    if id.len() != 36 || !id.chars().all(|c| c.is_ascii_hexdigit() || c == '-') {
        return Err("Unknown approval.".into());
    }
    let action = if approve { "approve" } else { "reject" };
    let result = async {
        let session = state.session()?;
        let res = state
            .api
            .request(
                Method::POST,
                &state.ws_path(&session, &format!("approvals/{id}/{action}/")),
                Some(&session.token),
            )
            .send()
            .await;
        api::json(res).await
    }
    .await;
    state.check(&app, result)
}

#[tauri::command]
fn hide_bar(window: WebviewWindow) {
    let _ = window.hide();
}

fn toggle_bar(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        if window.is_visible().unwrap_or(false) && window.is_focused().unwrap_or(false) {
            let _ = window.hide();
        } else {
            let _ = window.show();
            let _ = window.unminimize();
            let _ = window.set_focus();
            let _ = app.emit("focus-input", ());
        }
    }
}

pub fn run() {
    let base =
        std::env::var("SHAFIK_API_URL").unwrap_or_else(|_| config::DEFAULT_API_URL.to_string());
    let base = config::api_base(&base).expect("SHAFIK_API_URL must be https (or http://localhost)");
    let hotkey = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::Space);

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |app, shortcut, event| {
                    if shortcut == &hotkey && event.state() == ShortcutState::Pressed {
                        toggle_bar(app);
                    }
                })
                .build(),
        )
        .manage(AppState {
            api: Api::new(base),
            session: Mutex::new(store::load()),
            conversation: Mutex::new(None),
            pending: Mutex::new(None),
            generation: Mutex::new(0),
        })
        .setup(move |app| {
            // Another app may own the hotkey; the bar still works from the tray.
            let _ = app.global_shortcut().register(hotkey);
            let show = MenuItem::with_id(app, "show", "Show Shafik AI", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show, &quit])?;
            let mut tray = TrayIconBuilder::new()
                .menu(&menu)
                .tooltip("Shafik AI")
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => toggle_bar(app),
                    "quit" => app.exit(0),
                    _ => {}
                });
            if let Some(icon) = app.default_window_icon() {
                tray = tray.icon(icon.clone());
            }
            tray.build(app)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            session_status,
            start_sign_in,
            open_sign_in_page,
            cancel_sign_in,
            sign_out,
            send_message,
            transcribe,
            pending_approvals,
            decide_approval,
            hide_bar
        ])
        .run(tauri::generate_context!())
        .expect("error while running Shafik AI");
}
