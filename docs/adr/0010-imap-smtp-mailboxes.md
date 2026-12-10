# 0010 — Other mail over IMAP/SMTP with an app password

Status: Accepted (2026-12-10)

## Context
Many offices use Yahoo, Zoho, iCloud or their own mail server. These have no OAuth app we can
register for everyone, but they all offer IMAP and SMTP with an app password.

## Decision
1. `Mailbox.provider = "imap"`. The app password is stored encrypted (Fernet) in the same field
   that holds OAuth refresh tokens; host names, ports and the user name live in
   `Mailbox.server_settings` (no secrets). The API never returns the password.
2. Common domains fill in the servers (`KNOWN_HOSTS`); anything else asks for them.
3. TLS only: IMAP on 993; SMTP on 465 (implicit TLS) or 587 (STARTTLS). Certificates are verified
   with the system trust store.
4. User-typed hosts are resolved and refused when any address is not public (private, loopback,
   link-local, reserved), so the server cannot be used to reach our own network. Ports outside the
   list above are refused. Residual risk: a DNS answer that changes between the check and the
   connection; acceptable because only mail ports are reachable and the check runs on every connect.
5. The sign-in is tested on both IMAP and SMTP before saving, so a wrong password is reported at
   once and nothing is stored.
6. Sync selects INBOX read-only and fetches with `BODY.PEEK[]`, so nothing is marked read. The
   cursor is `uidvalidity:last_uid`; a UIDVALIDITY change starts again from `MAIL_SYNC_DAYS`.
   `\Seen` and `\Flagged` map onto our UNREAD and STARRED labels.
7. Replies are sent over SMTP with the same RFC 822 message as Gmail and Outlook.
8. `MAIL_IMAP_ENABLED=false` turns the option off for servers that must not open outbound
   IMAP/SMTP connections.

## Consequences
- No owner setup is needed: this works without any developer account.
- An app password gives full mailbox access at the provider; users can revoke it there at any time.
