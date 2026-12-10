//! Calls to the cloud API with the device token. Every call goes to one configured server.

use std::time::Duration;

use reqwest::{Client, Method, RequestBuilder, Response, StatusCode};
use serde_json::Value;

pub const SIGNED_OUT: &str = "signed_out";

pub struct Api {
    pub base: String,
    http: Client,
}

impl Api {
    pub fn new(base: String) -> Self {
        let http = Client::builder()
            .connect_timeout(Duration::from_secs(10))
            .user_agent(concat!("ShafikAI-Desktop/", env!("CARGO_PKG_VERSION")))
            .https_only(!base.starts_with("http://"))
            .build()
            .expect("HTTP client");
        Self { base, http }
    }

    pub fn request(&self, method: Method, path: &str, token: Option<&str>) -> RequestBuilder {
        let builder = self.http.request(method, format!("{}{}", self.base, path));
        match token {
            Some(token) => builder.header("Authorization", format!("Device {token}")),
            None => builder,
        }
    }
}

/// Turn an error response into a short message for the person (or SIGNED_OUT on 401).
pub async fn error_text(res: Response) -> String {
    if res.status() == StatusCode::UNAUTHORIZED {
        return SIGNED_OUT.into();
    }
    let status = res.status();
    let body: Value = res.json().await.unwrap_or(Value::Null);
    body.get("detail")
        .and_then(Value::as_str)
        .map(|s| s.chars().take(280).collect())
        .unwrap_or_else(|| format!("The server answered {status}."))
}

pub async fn json(res: Result<Response, reqwest::Error>) -> Result<Value, String> {
    let res =
        res.map_err(|_| "Cannot reach Shafik AI. Check the internet connection.".to_string())?;
    if !res.status().is_success() {
        return Err(error_text(res).await);
    }
    if res.status() == StatusCode::NO_CONTENT {
        return Ok(Value::Null);
    }
    res.json()
        .await
        .map_err(|_| "The server sent an unexpected answer.".into())
}
