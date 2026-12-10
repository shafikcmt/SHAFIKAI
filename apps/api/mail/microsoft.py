"""Microsoft identity platform OAuth (with PKCE) and the Microsoft Graph mail calls we use.

Delegated permissions: `offline_access User.Read Mail.Read Mail.Send`. Works for Outlook.com and
Microsoft 365 work accounts (tenant "common"). A work tenant's admin may have to allow the app.
"""

import base64
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.utils import timezone

from ai_gateway.crypto import decrypt, encrypt

from .errors import MailProviderError, NeedsReconnect
from .parse import html_to_text

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["offline_access", "User.Read", "Mail.Read", "Mail.Send"]
TIMEOUT = httpx.Timeout(20.0, connect=5.0)
MAX_BODY = 20_000
SELECT = (
    "id,conversationId,internetMessageId,from,toRecipients,ccRecipients,subject,bodyPreview,"
    "body,receivedDateTime,isRead,importance,flag"
)


def http_client() -> httpx.Client:
    """One place to build the HTTP client, so tests can swap in a mock transport."""
    return httpx.Client(timeout=TIMEOUT)


def _authority() -> str:
    return f"https://login.microsoftonline.com/{settings.MICROSOFT_OAUTH_TENANT}/oauth2/v2.0"


def configured() -> bool:
    return bool(settings.MICROSOFT_OAUTH_CLIENT_ID and settings.MICROSOFT_OAUTH_CLIENT_SECRET)


def authorize_url(*, state: str, challenge: str, login_hint: str = "") -> str:
    params = {
        "client_id": settings.MICROSOFT_OAUTH_CLIENT_ID,
        "redirect_uri": settings.MICROSOFT_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "response_mode": "query",
        "scope": " ".join(SCOPES),
        "prompt": "select_account",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{_authority()}/authorize?{urlencode(params)}"


def _token(data: dict) -> tuple[httpx.Response, dict]:
    data = {
        "client_id": settings.MICROSOFT_OAUTH_CLIENT_ID,
        "client_secret": settings.MICROSOFT_OAUTH_CLIENT_SECRET,
        **data,
    }
    try:
        with http_client() as client:
            res = client.post(f"{_authority()}/token", data=data)
        return res, res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MailProviderError("Microsoft did not answer. Please try again.") from exc


def exchange_code(code: str, verifier: str) -> dict:
    res, body = _token(
        {
            "code": code,
            "redirect_uri": settings.MICROSOFT_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
            "scope": " ".join(SCOPES),
        }
    )
    if res.status_code != 200 or "access_token" not in body:
        raise MailProviderError("Microsoft did not allow the connection.")
    if "refresh_token" not in body:
        raise MailProviderError("Microsoft did not give offline access. Please try again.")
    granted = {s.rsplit("/", 1)[-1].lower() for s in str(body.get("scope", "")).split()}
    if not {"mail.read", "mail.send"} <= granted:
        raise MailProviderError("Please allow both reading and sending mail to connect Outlook.")
    return body


def access_token(mailbox) -> str:
    """A valid access token, refreshed when it is about to expire.

    Microsoft rotates refresh tokens, so a new one in the answer replaces the stored one.
    """
    if (
        mailbox.access_token_encrypted
        and mailbox.access_token_expires_at
        and mailbox.access_token_expires_at > timezone.now()
    ):
        return decrypt(mailbox.access_token_encrypted)
    res, body = _token(
        {
            "refresh_token": decrypt(mailbox.refresh_token_encrypted),
            "grant_type": "refresh_token",
            "scope": " ".join(SCOPES),
        }
    )
    if res.status_code in (400, 401) and body.get("error") in (
        "invalid_grant",
        "interaction_required",
    ):
        raise NeedsReconnect("Outlook access was removed. Please connect the mailbox again.")
    if res.status_code != 200 or "access_token" not in body:
        raise MailProviderError("Could not refresh Outlook access.")
    mailbox.access_token_encrypted = encrypt(body["access_token"])
    mailbox.access_token_expires_at = timezone.now() + timedelta(
        seconds=int(body.get("expires_in", 3600)) - 60
    )
    fields = ["access_token_encrypted", "access_token_expires_at", "updated_at"]
    if body.get("refresh_token"):
        mailbox.refresh_token_encrypted = encrypt(body["refresh_token"])
        fields.append("refresh_token_encrypted")
    mailbox.save(update_fields=fields)
    return body["access_token"]


def _check(res: httpx.Response) -> None:
    if res.status_code == 401:
        raise NeedsReconnect("Outlook access was removed. Please connect the mailbox again.")
    if res.status_code in (404, 410):
        raise LookupError(str(res.url))
    if res.status_code not in (200, 202):
        raise MailProviderError(f"Outlook answered with an error ({res.status_code}).")


def api_get(mailbox, url: str, params: dict | None = None) -> dict:
    """GET a Graph path (or a full nextLink / deltaLink URL)."""
    token = access_token(mailbox)
    full = url if url.startswith("https://") else f"{GRAPH}{url}"
    if not full.startswith(f"{GRAPH}/"):
        raise MailProviderError("Unexpected Outlook link.")  # never send the token elsewhere
    headers = {
        "Authorization": f"Bearer {token}",
        "Prefer": 'outlook.body-content-type="text", odata.maxpagesize=50',
    }
    try:
        with http_client() as client:
            res = client.get(full, params=params, headers=headers)
    except httpx.HTTPError as exc:
        raise MailProviderError("Outlook did not answer. Please try again.") from exc
    _check(res)
    return res.json()


def profile_email(token: str) -> str:
    try:
        with http_client() as client:
            res = client.get(
                f"{GRAPH}/me",
                params={"$select": "mail,userPrincipalName"},
                headers={"Authorization": f"Bearer {token}"},
            )
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MailProviderError("Outlook did not answer. Please try again.") from exc
    email = body.get("mail") or body.get("userPrincipalName") if res.status_code == 200 else None
    if not email or "@" not in str(email):
        raise MailProviderError("Could not read the Outlook address.")
    return str(email).lower()


def revoke(refresh_token: str) -> None:
    """Microsoft has no token-revoke endpoint for this flow; we delete our copy. The user can
    also remove the app at https://myapps.microsoft.com (shown on the Mail page)."""


def send_raw(mailbox, raw: bytes, thread_id: str = "") -> str:
    """Send an RFC 822 message (Graph sendMail with MIME). Graph returns no id for it."""
    token = access_token(mailbox)
    try:
        with http_client() as client:
            res = client.post(
                f"{GRAPH}/me/sendMail",
                content=base64.b64encode(raw),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "text/plain"},
            )
    except httpx.HTTPError as exc:
        raise MailProviderError("Outlook did not answer. The mail was not sent.") from exc
    if res.status_code == 401:
        raise NeedsReconnect("Outlook access was removed. Please connect the mailbox again.")
    if res.status_code != 202:
        raise MailProviderError(f"Outlook refused to send the mail ({res.status_code}).")
    return ""


# --- parsing ---------------------------------------------------------------------------------


def _address(item: dict | None) -> tuple[str, str]:
    addr = (item or {}).get("emailAddress") or {}
    return str(addr.get("name", "")), str(addr.get("address", ""))


def message_fields(msg: dict) -> dict:
    """Graph message → MailMessage fields. Flags map onto the Gmail-style labels we use."""
    name, addr = _address(msg.get("from"))
    labels = ["INBOX"]
    if not msg.get("isRead", True):
        labels.append("UNREAD")
    if msg.get("importance") == "high":
        labels.append("IMPORTANT")
    if (msg.get("flag") or {}).get("flagStatus") == "flagged":
        labels.append("STARRED")
    body = msg.get("body") or {}
    text = str(body.get("content", ""))
    if body.get("contentType") == "html":
        text = html_to_text(text)
    received = str(msg.get("receivedDateTime", "")).replace("Z", "+00:00")
    try:
        received_at = datetime.fromisoformat(received)
    except ValueError:
        received_at = datetime.now(tz=UTC)
    return {
        "thread_id": str(msg.get("conversationId", ""))[:255],
        "rfc_message_id": str(msg.get("internetMessageId", ""))[:500],
        "from_name": name[:200],
        "from_email": addr[:320],
        "to": ", ".join(a for _, a in map(_address, msg.get("toRecipients") or []) if a),
        "cc": ", ".join(a for _, a in map(_address, msg.get("ccRecipients") or []) if a),
        "subject": str(msg.get("subject") or "")[:500],
        "snippet": str(msg.get("bodyPreview") or "")[:500],
        "body_text": text.strip()[:MAX_BODY],
        "received_at": received_at,
        "labels": labels,
        "is_unread": "UNREAD" in labels,
    }
