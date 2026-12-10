# 0009 — Outlook / Microsoft 365 mailboxes

Status: Accepted (2026-12-10)

## Context
Office users need Outlook and Microsoft 365 mail next to Gmail, with the same privacy rules and
the same AI help (ADR 0007, 0008).

## Decision
1. One mail model for every provider. `Mailbox.provider` is `gmail` or `outlook`; provider modules
   (`mail/google.py`, `mail/microsoft.py`) share one interface: `configured`, `authorize_url`,
   `exchange_code`, `profile_email`, `access_token`, `revoke`, `send_raw`. Errors are shared
   (`mail/errors.py`), so sync, AI and sending code do not care which provider it is.
2. Microsoft identity platform, authorization code + PKCE, tenant `common` (configurable), delegated
   scopes `offline_access User.Read Mail.Read Mail.Send`. Connection is refused unless both read
   and send are granted. The OAuth state remembers the provider, so a Gmail state cannot finish an
   Outlook callback.
3. Microsoft rotates refresh tokens: a new one in a refresh answer replaces the stored one
   (encrypted). There is no revoke endpoint for this flow; disconnect deletes our tokens and mail,
   and the user can also remove the app in their Microsoft account.
4. Sync uses the Graph delta query on the inbox (first look-back `MAIL_SYNC_DAYS`), stores the
   delta/next link in `Mailbox.sync_cursor` (at most 5 pages a run), starts again when the link
   expires, then fetches each new message with a plain-text body. Graph flags map onto our labels
   (high importance → IMPORTANT, flagged → STARRED, unread → UNREAD), so importance rules apply.
5. Sending uses `POST /me/sendMail` with the same RFC 822 message built for Gmail (base64 MIME), so
   reply headers stay the same. The access token is only ever sent to `graph.microsoft.com`; a
   paging link pointing anywhere else is refused.
6. Graph ids are long, so `provider_id` and `thread_id` grow to 255 characters (additive migration).

## Consequences
- The owner registers a free app in Microsoft Entra ID and sets `MICROSOFT_OAUTH_*`.
- Work tenants may need their admin to allow the app before staff can connect.
