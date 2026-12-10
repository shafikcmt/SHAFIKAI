//! Where the cloud API lives. Only HTTPS, except a local server while developing.

use url::Url;

pub const DEFAULT_API_URL: &str = match option_env!("SHAFIK_API_URL") {
    Some(url) => url,
    None => "http://localhost:8000",
};

pub fn api_base(raw: &str) -> Result<String, String> {
    let url =
        Url::parse(raw.trim()).map_err(|_| "The server address is not a valid URL.".to_string())?;
    let local = matches!(
        url.host_str(),
        Some("localhost") | Some("127.0.0.1") | Some("[::1]")
    );
    if url.scheme() != "https" && !(url.scheme() == "http" && local) {
        return Err("The server must use https.".into());
    }
    if !url.username().is_empty() || url.password().is_some() || url.query().is_some() {
        return Err("The server address must not carry a login or query.".into());
    }
    Ok(url.as_str().trim_end_matches('/').to_string())
}

pub fn device_name() -> String {
    let name = std::env::var("COMPUTERNAME")
        .or_else(|_| std::env::var("HOSTNAME"))
        .ok()
        .or_else(|| std::fs::read_to_string("/etc/hostname").ok())
        .map(|n| {
            n.trim()
                .chars()
                .filter(|c| !c.is_control())
                .take(64)
                .collect::<String>()
        })
        .unwrap_or_default();
    if name.is_empty() {
        "Desktop".into()
    } else {
        name
    }
}

pub fn platform() -> &'static str {
    if cfg!(target_os = "windows") {
        "windows"
    } else if cfg!(target_os = "macos") {
        "macos"
    } else {
        "linux"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_https_and_local_http_only() {
        assert_eq!(api_base("https://shafik.ai/").unwrap(), "https://shafik.ai");
        assert_eq!(
            api_base("http://localhost:8000").unwrap(),
            "http://localhost:8000"
        );
        assert!(api_base("http://shafik.ai").is_err());
        assert!(api_base("https://user:pw@shafik.ai").is_err());
        assert!(api_base("https://shafik.ai/?x=1").is_err());
        assert!(api_base("file:///etc/passwd").is_err());
        assert!(api_base("not a url").is_err());
    }

    #[test]
    fn platform_is_known() {
        assert!(["windows", "macos", "linux"].contains(&platform()));
        assert!(!device_name().is_empty());
    }
}
