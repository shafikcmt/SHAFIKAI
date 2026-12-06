# 0006 — Windows desktop client (Tauri)

Status: accepted (M7)

## Decisions
- **Thin client.** The app only calls the cloud API (`/api/desktop/*`). All AI calls, limits, billing and memory stay server-side; the app holds no provider key. Rust (not the webview) makes every HTTP call, so the device token never enters JS and CORS is not needed for it (the API still allows the Tauri origins on `/api/desktop/` only, without credentials, for a future webview-direct mode).
- **Login = system-browser handoff (RFC 8252 + PKCE S256).** The app generates a verifier/challenge and a random `state`, binds `127.0.0.1:<ephemeral port>`, and opens `/dashboard/desktop/authorize`. The signed-in user clicks Allow; Django issues a **one-time code (2-minute TTL, stored hashed, bound to the challenge)** and the page redirects to the loopback URL. The app exchanges `code + verifier` at `/api/desktop/token/`. The server accepts **only** `http://127.0.0.1:<1024–65535>/callback` as redirect, burns a code on any exchange attempt (a wrong verifier cannot be retried), and throttles the endpoint. No password is ever typed into the app.
- **Device token.** Opaque `sdt_…` bearer token, stored only as a SHA-256 hash (high-entropy, so no slow hash needed). Held in the OS credential store (Windows Credential Manager). `DeviceTokenAuthentication` re-checks on every request that the device is not revoked, the user is active and still has a write role in the workspace. Revoke (web, admin only, or from the device) takes effect on the next request. The web session cookie is not accepted on `/api/desktop/*` and vice versa.
- **Device limit** is a plan entitlement (`billing.Plan.device_limit`, provisional 1/2/5 for Free/Starter/Pro, editable in admin). Enforced when the code is issued **and again under a workspace row lock** when exchanged, so concurrent activations cannot exceed it. Revoked devices free a slot.
- **Local actions are an allowlist, not a capability.** Only `open_app ∈ {notepad, calculator}` and `media ∈ {play_pause, next, previous, volume_up, volume_down, mute}`. There is no shell, path, URL or argument string. The allowlist exists in three places: the planner/tool validator (a disallowed request creates **no approval**), `agents/device_actions.py`, and the Rust core crate (re-validated before anything runs).
- **Approval can only happen on the PC.** A `device_action` approval cannot be approved from the web or Telegram (the endpoint returns 409 `device_approval_required`); it can be rejected from anywhere. The desktop app fetches the approval from the server itself (it ignores webview-supplied args), shows a **native** dialog, and only on "Allow" calls approve → runs the action → reports `result`. States: `pending → approved → executed|failed`, or `pending → rejected`. Every step is audited (`device.*`, `agent.approval_decided`).
- **Webview lock-down.** Strict CSP (no inline script, no remote origins), a capability that grants only `core:default`, and all server/AI text rendered with `textContent`.

## Alternatives rejected
- Custom URL scheme (`shafik://`) for the callback: can be registered by other apps. Loopback + `state` + PKCE is the standard for native apps.
- Typing email/password into the app: phishable-looking, no SSO/2FA path, and the app would handle credentials.
- Executing device actions on the server or via a remote-shell channel: violates "no arbitrary shell" and the approval-gate rule.

## Not verified
Windows build and runtime, installer, signing, WebView2 mic behaviour, hotkey registration, Credential Manager, `SendInput` media keys (see `docs/DESKTOP_PACKAGING.md`). Device-limit numbers are provisional until pricing is measured.
