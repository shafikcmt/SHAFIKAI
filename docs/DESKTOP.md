# Desktop app (Windows, Tauri 2)

`apps/desktop` is a thin client of the cloud API. It does not bundle Django or a database.

## What it does now
- **Sign in with a code** (see ADR 0013). The app opens the browser at `/activate?code=…`,
  the person approves it on the **Desktop app** page, and the app finishes by itself.
- **Floating bar**: frameless, always on top, drag it by the header. **Ctrl+Shift+Space** shows
  or hides it from anywhere. **Hide** and the tray icon (Show / Quit) also work.
- **Chat** with the assistant, replies stream in.
- **Push-to-talk**: tap Speak, tap again to stop (auto-stop at 60 s). The text lands in the
  box; nothing is sent until you press Send.
- **Approvals**: anything the assistant wants to save or send shows under "Waiting for your OK"
  with Approve / Reject.
- **Sign out** revokes the device on the server and removes the token from this computer.

## How it is kept safe
- The device token lives only in the Rust core and the OS credential store (Windows Credential
  Manager). The web page never sees it.
- The page has no file, shell or network permissions (`src-tauri/capabilities/default.json`);
  it can only call the app core's commands. Strict CSP.
- The server accepts a device token only on chat, voice, approvals and read-only profile
  routes, for one workspace (`apps/api/licenses/authentication.py`).
- The server address is fixed at build time (`SHAFIK_API_URL`) and must be https
  (http only for `localhost` while developing).

## Develop
```bash
cd apps/desktop
npm ci
SHAFIK_API_URL=http://localhost:8000 npx tauri dev     # API running on :8000
npm run typecheck && npm test                          # page code
cd src-tauri && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test
```
Linux needs WebKitGTK (`libwebkit2gtk-4.1-dev` and friends); Windows needs nothing extra
(WebView2 is on Windows 10/11, and the installer fetches it if missing). On Linux the token
store is the kernel keyring, which forgets the sign-in after logout; Windows keeps it.

## Build the Windows installer
GitHub: **Actions > Desktop > Run workflow**, enter the server URL. The job builds NSIS
(`.exe`) and MSI installers and attaches them as an artifact for 14 days.

## Code signing plan
Builds are **unsigned** for now, so Windows SmartScreen shows "Unknown publisher" on first
run. That is acceptable for a small beta. Before public sale:
1. Get a signing identity. Recommended: **Azure Artifact Signing** (formerly Trusted
   Signing), a monthly subscription that needs identity validation; alternative: an OV code
   signing certificate on a hardware token or cloud HSM. Check current prices before buying.
2. Store the signing credentials as GitHub Actions secrets (never in the repo).
3. Add a signing step to the `windows-installer` job (Tauri supports a custom `signCommand`).
4. Turn on Tauri's updater with its own update-signing key, so updates are verified.
Steps 1 and 2 need the owner (account, payment, identity check).

## Not built yet (next M7 steps)
- Allowlisted local actions (open an app, media keys), each behind a permission prompt.
- User-chosen folder access, read-only by default.
- Auto-update.
