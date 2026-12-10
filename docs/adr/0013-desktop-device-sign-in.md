# 0013 — Desktop app sign-in with a device code

Status: Accepted (2026-12-10)

## Context
The Windows app (Tauri, M7) is a thin client of the cloud API. It must sign in without ever
handling the user's password, must be easy to sign out remotely, and must not get more power
than it needs. Plans limit how many desktop devices a person can use.

## Decision
- **OAuth 2.0 device authorization flow (RFC 8628).**
  1. The app calls `POST /api/devices/start/` with a name and platform and gets a secret
     `device_code`, a short `user_code` (`XXXX-XXXX`, consonants only) and a link
     (`/activate?code=…`). Codes live 10 minutes.
  2. The app opens the link in the normal browser. `/activate` sends the person through
     login if needed (keeping the code) to **Desktop app** (`/app/devices`), which shows
     "Office PC (Windows) wants to sign in as you" with Approve / Deny.
  3. The app polls `POST /api/devices/token/` every 5 s and gets `authorization_pending`,
     `slow_down`, `access_denied`, `expired_token`, `invalid_grant` or `device_limit`, or,
     once approved, a device token. A code gives out a token only once.
- **Device tokens** (`sad_…`) are random, shown once, and stored only as SHA-256 hashes.
  They are bound to one person and one workspace and sent as `Authorization: Device <token>`.
  Browsers never attach them on their own, so no CSRF is needed for them.
- **Least privilege.** A device token only works on an allowlist of routes: chat,
  conversations, models, persona (read), approvals (list, approve, reject), voice, `me`,
  usage and `devices/self`. Mail, calendar, billing, settings, members and device management
  stay web-only. A call to another workspace returns 404.
- **Revoke** from the web (Sign out on each device) or from the app (`DELETE
  /api/devices/self/`). A revoked or disabled user's token fails at once with 401.
- **Plan limit** `Plan.max_devices` (default 1, set per plan in the admin), counted per person
  per workspace, checked under a workspace row lock at approval and again when the token is
  issued.
- Every approval, denial, sign-in and revoke is written to the audit log.

## Consequences
- The desktop app needs no password field and no embedded web view for login.
- Anything the app wants beyond the allowlist must be added deliberately in
  `licenses/authentication.py`, with a test.
- Local PC actions (hotkey, floating bar, allowlisted actions) come in the next M7 step.
