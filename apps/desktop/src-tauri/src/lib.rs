mod api;
mod local;

use reqwest::Method;
use serde_json::{json, Value};
use shafik_desktop_core::{actions::DeviceAction, loopback, pkce};
use std::net::TcpListener;
use std::time::Duration;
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

#[tauri::command]
async fn login(app: AppHandle) -> Result<Value, String> {
    let pkce = pkce::generate();
    let state = pkce::random_state();
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let url = pkce::authorize_url(&api::web_base(), port, &pkce.challenge, &state)?;
    app.opener().open_url(url, None::<&str>).map_err(|e| e.to_string())?;
    let st = state.clone();
    let code = tokio::task::spawn_blocking(move || loopback::wait_for_code(listener, &st, LOGIN_TIMEOUT))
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
