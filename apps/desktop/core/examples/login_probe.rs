//! Test harness for the REAL login primitives (no mocks): PKCE + loopback listener.
//! Prints one JSON line with the browser URL and the verifier, waits for the browser callback,
//! then prints one JSON line with the received code. Used by apps/web/e2e/desktop-real-listener.spec.ts.
use shafik_desktop_core::{loopback, pkce};
use std::net::TcpListener;
use std::time::Duration;

fn main() {
    let web = std::env::args().nth(1).unwrap_or_else(|| "http://127.0.0.1:3000".into());
    let p = pkce::generate();
    let state = pkce::random_state();
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let port = listener.local_addr().unwrap().port();
    let url = pkce::authorize_url(&web, port, &p.challenge, &state).expect("url");
    println!("{{\"url\":\"{url}\",\"verifier\":\"{}\"}}", p.verifier);
    match loopback::wait_for_code(listener, &state, Duration::from_secs(60)) {
        Ok(code) => println!("{{\"code\":\"{code}\"}}"),
        Err(e) => println!("{{\"error\":\"{e}\"}}"),
    }
}
