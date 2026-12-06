//! RFC 7636 PKCE (S256) and the login URL for the browser handoff.

use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use rand::{rngs::OsRng, RngCore};
use sha2::{Digest, Sha256};
use url::Url;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Pkce {
    pub verifier: String,
    pub challenge: String,
}

fn random_b64(bytes: usize) -> String {
    let mut buf = vec![0u8; bytes];
    OsRng.fill_bytes(&mut buf);
    URL_SAFE_NO_PAD.encode(buf)
}

/// base64url(sha256(verifier)) without padding.
pub fn challenge_for(verifier: &str) -> String {
    URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()))
}

/// 48 random bytes -> 64-char verifier (RFC 7636 allows 43..=128).
pub fn generate() -> Pkce {
    let verifier = random_b64(48);
    let challenge = challenge_for(&verifier);
    Pkce { verifier, challenge }
}

/// Unguessable value tying the browser callback to this login attempt.
pub fn random_state() -> String {
    random_b64(24)
}

/// `http://127.0.0.1:<port>/callback`, the only redirect the server accepts.
pub fn redirect_uri(port: u16) -> String {
    format!("http://127.0.0.1:{port}/callback")
}

/// The page the system browser opens. `web_base` is the web app origin, e.g. https://app.example.com
pub fn authorize_url(web_base: &str, port: u16, challenge: &str, state: &str) -> Result<String, String> {
    if port < 1024 {
        return Err("loopback port must be >= 1024".into());
    }
    let mut url = Url::parse(web_base).map_err(|e| e.to_string())?;
    if !matches!(url.scheme(), "https" | "http") {
        return Err("web_base must be http(s)".into());
    }
    url.set_path("/dashboard/desktop/authorize");
    url.query_pairs_mut()
        .clear()
        .append_pair("redirect_uri", &redirect_uri(port))
        .append_pair("code_challenge", challenge)
        .append_pair("state", state);
    Ok(url.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_rfc7636_appendix_b_vector() {
        assert_eq!(
            challenge_for("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
            "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
        );
    }

    #[test]
    fn generated_pair_is_consistent_and_unique() {
        let a = generate();
        let b = generate();
        assert_eq!(a.verifier.len(), 64);
        assert_eq!(a.challenge.len(), 43); // what the server's CHALLENGE_RE requires
        assert_eq!(a.challenge, challenge_for(&a.verifier));
        assert_ne!(a.verifier, b.verifier);
        assert!(a.verifier.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
    }

    #[test]
    fn state_is_random_and_url_safe() {
        let (a, b) = (random_state(), random_state());
        assert_ne!(a, b);
        assert!(a.len() >= 8 && a.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
    }

    #[test]
    fn authorize_url_carries_loopback_redirect_challenge_and_state() {
        let u = authorize_url("https://app.example.com/", 53682, "CH", "ST").unwrap();
        let parsed = Url::parse(&u).unwrap();
        assert_eq!(parsed.path(), "/dashboard/desktop/authorize");
        let q: std::collections::HashMap<_, _> = parsed.query_pairs().into_owned().collect();
        assert_eq!(q["redirect_uri"], "http://127.0.0.1:53682/callback");
        assert_eq!(q["code_challenge"], "CH");
        assert_eq!(q["state"], "ST");
    }

    #[test]
    fn authorize_url_rejects_bad_inputs() {
        assert!(authorize_url("https://x.example", 80, "c", "s").is_err());
        assert!(authorize_url("javascript:alert(1)", 5000, "c", "s").is_err());
        assert!(authorize_url("not a url", 5000, "c", "s").is_err());
    }
}
