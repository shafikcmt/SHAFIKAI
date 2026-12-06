//! Thin client of the cloud API. The device token lives in the OS credential store and never
//! reaches the webview. The browser/webview never talks to an AI provider.

use serde_json::{json, Value};
use std::sync::OnceLock;
use std::time::Duration;

const SERVICE: &str = "ai.shafik.desktop";
const ACCOUNT: &str = "device-token";

pub fn api_base() -> String {
    std::env::var("SHAFIK_API_URL")
        .ok()
        .or_else(|| option_env!("SHAFIK_API_URL").map(String::from))
        .unwrap_or_else(|| "http://127.0.0.1:8000".into())
        .trim_end_matches('/')
        .to_string()
}

pub fn web_base() -> String {
    std::env::var("SHAFIK_WEB_URL")
        .ok()
        .or_else(|| option_env!("SHAFIK_WEB_URL").map(String::from))
        .unwrap_or_else(|| "http://127.0.0.1:3000".into())
}

fn client() -> &'static reqwest::Client {
    static C: OnceLock<reqwest::Client> = OnceLock::new();
    C.get_or_init(|| {
        reqwest::Client::builder()
            .timeout(Duration::from_secs(60))
            .user_agent(concat!("shafik-desktop/", env!("CARGO_PKG_VERSION")))
            .build()
            .expect("http client")
    })
}

fn entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(SERVICE, ACCOUNT).map_err(|e| e.to_string())
}

pub fn token() -> Option<String> {
    entry().ok()?.get_password().ok()
}

pub fn save_token(token: &str) -> Result<(), String> {
    entry()?.set_password(token).map_err(|e| e.to_string())
}

pub fn clear_token() {
    if let Ok(e) = entry() {
        let _ = e.delete_credential();
    }
}

async fn read(resp: reqwest::Response) -> Result<Value, String> {
    let status = resp.status();
    let body: Value = resp.json().await.unwrap_or(Value::Null);
    if status.is_success() {
        return Ok(body);
    }
    if status == reqwest::StatusCode::UNAUTHORIZED {
        clear_token(); // revoked or expired: the user must sign in again
        return Err("signed_out".into());
    }
    Err(body.get("detail").and_then(Value::as_str).unwrap_or("request failed").to_string())
}

pub async fn call(method: reqwest::Method, path: &str, body: Option<Value>) -> Result<Value, String> {
    let token = token().ok_or("signed_out")?;
    let mut req = client().request(method, format!("{}{}", api_base(), path)).bearer_auth(token);
    if let Some(b) = body {
        req = req.json(&b);
    }
    read(req.send().await.map_err(|_| "cannot reach the server")?).await
}

pub async fn upload_audio(bytes: Vec<u8>, mime: &str, duration: f64) -> Result<Value, String> {
    let token = token().ok_or("signed_out")?;
    let part = reqwest::multipart::Part::bytes(bytes)
        .file_name("speech.webm")
        .mime_str(mime)
        .map_err(|e| e.to_string())?;
    let form = reqwest::multipart::Form::new()
        .part("audio", part)
        .text("duration", duration.to_string())
        .text("language", "en");
    let resp = client()
        .post(format!("{}/api/desktop/transcribe/", api_base()))
        .bearer_auth(token)
        .multipart(form)
        .send()
        .await
        .map_err(|_| "cannot reach the server")?;
    read(resp).await
}

/// Exchange the one-time code (+ PKCE verifier) for a device token. Public endpoint: no bearer.
pub async fn exchange(code: &str, verifier: &str, device_name: &str) -> Result<Value, String> {
    let resp = client()
        .post(format!("{}/api/desktop/token/", api_base()))
        .json(&json!({"code": code, "code_verifier": verifier, "device_name": device_name, "platform": std::env::consts::OS}))
        .send()
        .await
        .map_err(|_| "cannot reach the server")?;
    let status = resp.status();
    let body: Value = resp.json().await.unwrap_or(Value::Null);
    if status.is_success() {
        Ok(body)
    } else {
        Err(body.get("detail").and_then(Value::as_str).unwrap_or("sign-in failed").to_string())
    }
}
