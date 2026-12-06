//! Security-relevant logic of the desktop client, kept free of Tauri/OS code so it is unit-tested
//! on any platform. The server (Django) re-validates everything; this is the second wall.

pub mod actions;
pub mod callback;
pub mod loopback;
pub mod pkce;
