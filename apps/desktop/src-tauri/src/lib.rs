mod api;
mod local;

use reqwest::Method;
use serde_json::{json, Value};
use shafik_desktop_core::{actions::DeviceAction, callback, pkce};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::time::{Duration, Instant};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};
use tauri_plugin_global_shortcut::{Code, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_opener::OpenerExt;

const LOGIN_TIMEOUT: Duration = Duration::from_secs(180);

fn toggle_bar(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("bar") {
        if w.is_visible().unwrap_or(false) {
            let _ = w.hide();
        } else {
            let _ = w.show();
            let _ = w.set_focus();
            let _ = app.emit("bar-shown", ());
        }
    }
}

#[tauri::command]
fn hide_bar(app: AppHandle) {
    if let Some(w) = app.get_webview_window("bar") {
        let _ = w.hide();
    }
}

#[tauri::command]
async fn status() -> Result<Value, String> {
    match api::call(Method::GET, "/api/desktop/me/", None).await {
        Ok(me) => Ok(me),
        Err(e) if e == "signed_out" => Ok(Value::Null),
        Err(e) => Err(e),
    }
}

/// Wait for the browser's single redirect on 127.0.0.1 and return the one-time code.
fn wait_for_callback(listener: TcpListener, state: String) -> Result<String, String> {
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;
    let deadline = Instant::now() + LOGIN_TIMEOUT;
    let mut attempts = 0;
    while Instant::now() < deadline && attempts < 10 {
        let (mut stream, _) = match listener.accept() {
            Ok(s) => s,
            Err(_) => {
                std::thread::sleep(Duration::from_millis(100));
                continue;
            }
        };
        attempts += 1;
        let _ = stream.set_nonblocking(false);
        let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
        let mut buf = [0u8; 4096];
        let n = stream.read(&mut buf).unwrap_or(0);
        let head = String::from_utf8_lossy(&buf[..n]);
        let line = head.lines().next().unwrap_or("");
        let result = callback::parse_request_line(line, &state);
        let (status, text) = match &result {
            Ok(_) => ("200 OK", "Signed in. You can close this tab and return to the app."),
            Err(callback::CallbackError::Denied) => ("200 OK", "Sign-in was cancelled. You can close this tab."),
            Err(_) => ("400 Bad Request", "Invalid sign-in response."),
        };
        let body = format!("<!doctype html><meta charset=utf-8><title>Sign-in</title><p>{text}</p>");
        let _ = write!(
            stream,
            "HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
        match result {
            Ok(cb) => return Ok(cb.code),
            Err(callback::CallbackError::Denied) => return Err("Sign-in was cancelled.".into()),
            Err(_) => continue, // stray request (favicon, scanner): keep waiting
        }
    }
    Err("Sign-in timed out.".into())
}

#[tauri::command]
async fn login(app: AppHandle) -> Result<Value, String> {
    let pkce = pkce::generate();
    let state = pkce::random_state();
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let url = pkce::authorize_url(&api::web_base(), port, &pkce.challenge, &state)?;
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())?;
    let st = state.clone();
    let code = tokio::task::spawn_blocking(move || wait_for_callback(listener, st))
        .await
        .map_err(|e| e.to_string())??;
    let host = std::env::var("COMPUTERNAME").unwrap_or_else(|_| "Windows PC".into());
    let granted = api::exchange(&code, &pkce.verifier, &host).await?;
    let token = granted.get("token").and_then(Value::as_str).ok_or("no token returned")?;
    api::save_token(token)?;
    status().await
}

#[tauri::command]
async fn logout() -> Result<(), String> {
    let _ = api::call(Method::POST, "/api/desktop/logout/", None).await;
    api::clear_token();
    Ok(())
}

#[tauri::command]
async fn send(content: String) -> Result<Value, String> {
    api::call(Method::POST, "/api/desktop/chat/", Some(json!({ "content": content }))).await
}

#[tauri::command]
async fn transcribe(bytes: Vec<u8>, mime: String, duration: f64) -> Result<Value, String> {
    if bytes.is_empty() || bytes.len() > 5 * 1024 * 1024 {
        return Err("recording is empty or too large".into());
    }
    api::upload_audio(bytes, &mime, duration).await
}

/// The permission step. Looks the approval up on the server (never trusts webview-supplied args),
/// re-validates it against the local allowlist, asks the user in a NATIVE dialog, and only then
/// approves on the server and runs the action.
#[tauri::command]
async fn handle_approval(app: AppHandle, id: String) -> Result<String, String> {
    let list = api::call(Method::GET, "/api/desktop/approvals/", None).await?;
    let item = list
        .as_array()
        .and_then(|a| a.iter().find(|x| x["id"] == id.as_str() && x["status"] == "pending"))
        .ok_or("that request is no longer pending")?;
    let action = match DeviceAction::from_args(&item["args"]) {
        Ok(a) => a,
        Err(e) => {
            let _ = api::call(Method::POST, &format!("/api/desktop/approvals/{id}/reject/"), None).await;
            return Err(format!("Refused: {e}"));
        }
    };
    let dialog_app = app.clone();
    let allowed = tokio::task::spawn_blocking(move || {
        dialog_app
            .dialog()
            .message(format!("Your assistant wants to: {}.\n\nAllow this once?", action.describe()))
            .title("Allow action on this PC?")
            .buttons(MessageDialogButtons::OkCancelCustom("Allow".into(), "Deny".into()))
            .blocking_show()
    })
    .await
    .map_err(|e| e.to_string())?;
    if !allowed {
        api::call(Method::POST, &format!("/api/desktop/approvals/{id}/reject/"), None).await?;
        return Ok("Cancelled. Nothing was run.".into());
    }
    api::call(Method::POST, &format!("/api/desktop/approvals/{id}/approve/"), None).await?;
    let outcome = tokio::task::spawn_blocking(move || local::run(action)).await.map_err(|e| e.to_string())?;
    let ok = outcome.is_ok();
    api::call(Method::POST, &format!("/api/desktop/approvals/{id}/result/"), Some(json!({ "ok": ok }))).await?;
    match outcome {
        Ok(()) => Ok(format!("Done: {}.", action.describe())),
        Err(e) => Err(format!("Could not complete: {e}")),
    }
}

pub fn run() {
    let hotkey = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::Space);
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_shortcut(hotkey)
                .expect("register global hotkey")
                .with_handler(move |app, shortcut, event| {
                    if shortcut == &hotkey && event.state() == ShortcutState::Pressed {
                        toggle_bar(app);
                    }
                })
                .build(),
        )
        .invoke_handler(tauri::generate_handler![
            status, login, logout, send, transcribe, handle_approval, hide_bar
        ])
        .run(tauri::generate_context!())
        .expect("error while running the desktop app");
}
