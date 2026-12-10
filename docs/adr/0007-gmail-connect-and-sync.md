# ADR 0007: Gmail connect and sync (G1a)

- Status: Accepted (G1a)
- Date: 2026-12-10

## Decision
1. **OAuth**: authorization code flow with PKCE (S256), `access_type=offline`. The `state` and
   PKCE verifier are kept in the user's server session for 10 minutes, so a callback only works
   in the browser session that started it. Both scopes (`gmail.readonly`, `gmail.send`) must be
   granted or the connection is refused. The app stays in Google "Testing" mode until Google
   verification and the CASA assessment are done.
2. **Tokens** (refresh and access) are Fernet-encrypted at rest and never returned by the API or
   shown in admin. A refused refresh (`invalid_grant`) marks the mailbox "needs reconnecting".
3. **Mail is personal**: a mailbox and its messages belong to one user in one workspace. Other
   members, admins included, get 404. Staff admin shows no mail.
4. **Sync** (Celery beat every 5 minutes, and on demand): the first run lists INBOX mail from the
   last `MAIL_SYNC_DAYS`; later runs use the Gmail history API from the stored `historyId`, and
   fall back to a full sync when the history is too old. Bodies are stored as plain text
   (HTML stripped, scripts and styles dropped, 20,000 characters max). Mail older than
   `MAIL_KEEP_DAYS` (30) is deleted to keep less personal data.
5. **Disconnect** deletes the mailbox and all synced mail, then revokes the token at Google.
6. Mailboxes count against `Plan.max_mailboxes`.

## Next (G1b)
AI summary and important-mail detection, AI drafts with send-after-approval, learning style from
sent mail, metering. Mail content will only go to models that do not train on it: the Gemini
free tier is excluded for mail (ADR 0004).
