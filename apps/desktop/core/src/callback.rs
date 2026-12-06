//! Parses the single HTTP request the browser sends to our loopback listener.

use url::Url;

#[derive(Debug, PartialEq, Eq)]
pub struct Callback {
    pub code: String,
    pub state: String,
}

#[derive(Debug, PartialEq, Eq)]
pub enum CallbackError {
    Malformed,
    WrongPath,
    Denied,
    MissingParam,
    StateMismatch,
}

/// `request_line` is e.g. `GET /callback?code=abc&state=xyz HTTP/1.1`. The state is compared in
/// constant time against the one we generated; a mismatch means someone else's redirect.
pub fn parse_request_line(request_line: &str, expected_state: &str) -> Result<Callback, CallbackError> {
    let mut parts = request_line.trim().split(' ');
    let (method, target, version) = (parts.next(), parts.next(), parts.next());
    if method != Some("GET") || !version.is_some_and(|v| v.starts_with("HTTP/")) || parts.next().is_some() {
        return Err(CallbackError::Malformed);
    }
    let target = target.ok_or(CallbackError::Malformed)?;
    let url = Url::parse(&format!("http://127.0.0.1{target}")).map_err(|_| CallbackError::Malformed)?;
    if url.path() != "/callback" {
        return Err(CallbackError::WrongPath);
    }
    let get = |k: &str| url.query_pairs().find(|(n, _)| n == k).map(|(_, v)| v.into_owned());
    let state = get("state").ok_or(CallbackError::MissingParam)?;
    if !ct_eq(state.as_bytes(), expected_state.as_bytes()) {
        return Err(CallbackError::StateMismatch);
    }
    if get("error").is_some() {
        return Err(CallbackError::Denied);
    }
    let code = get("code").filter(|c| !c.is_empty()).ok_or(CallbackError::MissingParam)?;
    Ok(Callback { code, state })
}

fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_a_valid_callback() {
        let cb = parse_request_line("GET /callback?code=abc123&state=S1 HTTP/1.1", "S1").unwrap();
        assert_eq!(cb, Callback { code: "abc123".into(), state: "S1".into() });
    }

    #[test]
    fn rejects_state_mismatch() {
        assert_eq!(
            parse_request_line("GET /callback?code=abc&state=OTHER HTTP/1.1", "S1"),
            Err(CallbackError::StateMismatch)
        );
        assert_eq!(parse_request_line("GET /callback?code=abc HTTP/1.1", "S1"), Err(CallbackError::MissingParam));
    }

    #[test]
    fn rejects_wrong_path_method_and_garbage() {
        assert_eq!(parse_request_line("GET /other?code=a&state=S1 HTTP/1.1", "S1"), Err(CallbackError::WrongPath));
        assert_eq!(parse_request_line("POST /callback?code=a&state=S1 HTTP/1.1", "S1"), Err(CallbackError::Malformed));
        assert_eq!(parse_request_line("", "S1"), Err(CallbackError::Malformed));
        assert_eq!(parse_request_line("GET", "S1"), Err(CallbackError::Malformed));
        assert_eq!(parse_request_line("GET /callback?code=a&state=S1", "S1"), Err(CallbackError::Malformed));
        assert_eq!(parse_request_line("GET //evil.example/callback HTTP/1.1", "S1"), Err(CallbackError::WrongPath));
    }

    #[test]
    fn rejects_error_and_empty_code() {
        assert_eq!(
            parse_request_line("GET /callback?error=access_denied&state=S1 HTTP/1.1", "S1"),
            Err(CallbackError::Denied)
        );
        assert_eq!(parse_request_line("GET /callback?code=&state=S1 HTTP/1.1", "S1"), Err(CallbackError::MissingParam));
    }

    #[test]
    fn percent_decodes_values() {
        let cb = parse_request_line("GET /callback?code=a%2Bb&state=S1 HTTP/1.1", "S1").unwrap();
        assert_eq!(cb.code, "a+b");
    }
}
