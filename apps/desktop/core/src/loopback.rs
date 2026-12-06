//! The one-shot loopback HTTP listener used by the browser handoff.

use crate::callback::{self, CallbackError};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::time::{Duration, Instant};

/// Wait until the browser delivers a valid callback (or the user denies / time runs out).
/// Stray or invalid requests get a 400 and are ignored (at most 10), so a port scanner or a
/// favicon fetch cannot break or hijack the login.
pub fn wait_for_code(listener: TcpListener, state: &str, timeout: Duration) -> Result<String, String> {
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;
    let deadline = Instant::now() + timeout;
    let mut attempts = 0;
    while Instant::now() < deadline && attempts < 10 {
        let (mut stream, _) = match listener.accept() {
            Ok(s) => s,
            Err(_) => {
                std::thread::sleep(Duration::from_millis(20));
                continue;
            }
        };
        attempts += 1;
        let _ = stream.set_nonblocking(false);
        let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
        // Read the whole request head: a client may send it in several TCP segments, and closing a
        // socket that still has unread bytes makes the kernel send RST (the browser would see a reset).
        let mut buf = [0u8; 4096];
        let mut n = 0;
        while n < buf.len() && !buf[..n].windows(4).any(|w| w == b"\r\n\r\n") {
            match stream.read(&mut buf[n..]) {
                Ok(0) | Err(_) => break,
                Ok(k) => n += k,
            }
        }
        let head = String::from_utf8_lossy(&buf[..n]);
        let result = callback::parse_request_line(head.lines().next().unwrap_or(""), state);
        let (status, text) = match &result {
            Ok(_) => ("200 OK", "Signed in. You can close this tab and return to the app."),
            Err(CallbackError::Denied) => ("200 OK", "Sign-in was cancelled. You can close this tab."),
            Err(_) => ("400 Bad Request", "Invalid sign-in response."),
        };
        let body = format!("<!doctype html><meta charset=utf-8><title>Sign-in</title><p>{text}</p>");
        let _ = write!(
            stream,
            "HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
        let _ = stream.flush();
        let _ = stream.shutdown(std::net::Shutdown::Write);
        let _ = stream.set_read_timeout(Some(Duration::from_millis(200)));
        while matches!(stream.read(&mut buf), Ok(k) if k > 0) {} // drain so close is a FIN, not an RST
        match result {
            Ok(cb) => return Ok(cb.code),
            Err(CallbackError::Denied) => return Err("Sign-in was cancelled.".into()),
            Err(_) => continue,
        }
    }
    Err("Sign-in timed out.".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpStream;

    fn hit(port: u16, line: &str) -> String {
        let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
        write!(s, "{line}\r\nHost: x\r\n\r\n").unwrap();
        let mut out = String::new();
        s.read_to_string(&mut out).unwrap();
        out
    }

    fn start(state: &'static str) -> (u16, std::thread::JoinHandle<Result<String, String>>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let port = l.local_addr().unwrap().port();
        (port, std::thread::spawn(move || wait_for_code(l, state, Duration::from_secs(5))))
    }

    #[test]
    fn returns_code_and_ignores_stray_requests_first() {
        let (port, h) = start("S1");
        assert!(hit(port, "GET /favicon.ico HTTP/1.1").starts_with("HTTP/1.1 400"));
        assert!(hit(port, "GET /callback?code=evil&state=WRONG HTTP/1.1").starts_with("HTTP/1.1 400"));
        assert!(hit(port, "GET /callback?code=good&state=S1 HTTP/1.1").starts_with("HTTP/1.1 200"));
        assert_eq!(h.join().unwrap(), Ok("good".into()));
    }

    #[test]
    fn denied_and_timeout() {
        let (port, h) = start("S1");
        hit(port, "GET /callback?error=access_denied&state=S1 HTTP/1.1");
        assert!(h.join().unwrap().is_err());
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        assert_eq!(wait_for_code(l, "S", Duration::from_millis(100)), Err("Sign-in timed out.".into()));
    }
}
