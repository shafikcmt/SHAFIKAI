# apps/desktop — Windows thin client (Tauri 2)

A small always-available assistant bar. It is a **thin client of the cloud API**: it does not bundle Django, Postgres or any AI key.

| Path | What |
| --- | --- |
| `core/` | Pure Rust crate: PKCE, loopback callback parsing, **allowlisted device actions**. Unit-tested on any OS: `cd core && cargo test` |
| `src-tauri/` | Tauri shell: hotkey (Ctrl+Alt+Space), floating bar window, keychain token, API client, native confirmation dialog, Windows-only executor |
| `ui/` | Dependency-free HTML/JS for the bar (no bundler; all server text via `textContent`) |

Build/sign/release: see [`docs/DESKTOP_PACKAGING.md`](../../docs/DESKTOP_PACKAGING.md). Design: [ADR 0006](../../docs/adr/0006-desktop-client.md).

## Dev
```bash
cd apps/desktop/core && cargo test            # any OS
cd apps/desktop/src-tauri && cargo check      # Linux needs libwebkit2gtk-4.1-dev etc.
# On Windows (WebView2 present):
SHAFIK_API_URL=http://127.0.0.1:8000 SHAFIK_WEB_URL=http://127.0.0.1:3000 cargo tauri dev
```
`SHAFIK_API_URL` / `SHAFIK_WEB_URL` are read at runtime, with a compile-time fallback (`option_env!`) for release builds.
