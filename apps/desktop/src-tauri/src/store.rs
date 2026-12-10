//! The device token lives in the operating system's credential store (Windows Credential
//! Manager, macOS Keychain), never in a plain file and never in the web page.

use serde::{Deserialize, Serialize};

const SERVICE: &str = "ai.shafik.desktop";
const ACCOUNT: &str = "device";

#[derive(Clone, Serialize, Deserialize)]
pub struct Session {
    pub token: String,
    pub workspace_id: String,
    pub device_name: String,
}

fn entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(SERVICE, ACCOUNT).map_err(|e| format!("Credential store: {e}"))
}

pub fn load() -> Option<Session> {
    let raw = entry().ok()?.get_password().ok()?;
    serde_json::from_str(&raw).ok()
}

pub fn save(session: &Session) -> Result<(), String> {
    let raw = serde_json::to_string(session).map_err(|e| e.to_string())?;
    entry()?
        .set_password(&raw)
        .map_err(|e| format!("Could not save the sign-in: {e}"))
}

pub fn clear() {
    if let Ok(entry) = entry() {
        let _ = entry.delete_credential();
    }
}
