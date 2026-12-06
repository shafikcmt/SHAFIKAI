# Desktop packaging and signing plan (M7)

Status: **plan + unverified proof of concept.** The Windows installer has never been built or run in this project's dev
environment (Linux container, no Windows). What *was* verified is listed at the bottom.

## Artifacts
- `NSIS` setup `.exe` (per-user install, no admin prompt) and `MSI` (for managed/enterprise rollout), produced by `tauri build` on a Windows runner.
- WebView2: Windows 10/11 ship the evergreen runtime; the installer's default bootstrapper downloads it if missing.

## Build
Manual workflow `.github/workflows/desktop.yml` (`workflow_dispatch`, `windows-latest`): installs Rust + tauri-cli, runs `cargo test` for the core crate, then `cargo tauri build`, and uploads the unsigned installers as workflow artifacts. Release builds set the endpoints at compile time:
`SHAFIK_API_URL=https://api.<domain>` and `SHAFIK_WEB_URL=https://app.<domain>` (repository **variables**, not secrets).
It does **not** publish a release and never runs on push: shipping a binary needs the owner's explicit OK.

## Code signing (Authenticode) — before any public download
Unsigned installers trigger SmartScreen warnings. Plan:
1. Buy an **EV or OV code-signing certificate**, or use a cloud signer (Azure Trusted Signing / a hardware-token service). EV gives immediate SmartScreen reputation; OV builds it over time.
2. Keep the key **out of git and out of logs**. Preferred: cloud signing with a short-lived OIDC credential; fallback: the PFX as a GitHub Actions *environment secret* gated by required reviewers.
3. In the workflow, after `tauri build`, run `signtool sign /fd SHA256 /tr <RFC3161 timestamp url> /td SHA256` on the `.exe`/`.msi` (or set `bundle.windows.signCommand`). **Always timestamp**, so signatures outlive the certificate.
4. Verify with `signtool verify /pa /v` and by downloading on a clean Windows VM.

## Auto-update (not implemented)
Use `tauri-plugin-updater`: its **own** minisign keypair (separate from Authenticode) signs update bundles; the public key is embedded in `tauri.conf.json`; the private key is a protected secret. Updates are served as a static `latest.json` + signed bundles over HTTPS. Not wired up yet: do it together with the first signed release.

## Release checklist
- [ ] Version bumped in `tauri.conf.json`, `src-tauri/Cargo.toml`, `core/Cargo.toml`
- [ ] `cargo test` (core) green; API + web CI green
- [ ] Built on `windows-latest`, **signed and timestamped**
- [ ] Installed on a clean Windows 10 and 11 VM: sign-in handoff, hotkey, push-to-talk, each local action (confirm dialog shown; Deny does nothing), revoke from the web signs the app out
- [ ] Brand/product name and icons replaced (the repo ships placeholder icons)
- [ ] Owner approves publishing

## Verified so far (Linux container)
- `cargo test` in `core/`: PKCE (RFC 7636 vector), callback parsing, allowlist.
- `cargo check` + `clippy` of `src-tauri` for the Linux target and `x86_64-pc-windows-gnu` (type-checks the Windows-only code).
- Server side: API tests and a Playwright run of the browser handoff, device list and revoke.

## NOT verified
Windows build/link, installer creation, signing, WebView2 runtime behaviour, global-hotkey registration, MediaRecorder/mic permission in WebView2, Credential Manager storage, `SendInput` media keys, launching Notepad/Calculator, SmartScreen behaviour.
