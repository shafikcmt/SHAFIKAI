"""Google OAuth (with PKCE) and the Gmail API calls we use.

Scopes: `gmail.readonly` (restricted) and `gmail.send` (sensitive). Until Google verification and
the CASA assessment pass, the OAuth app stays in "Testing" mode with listed test users.
"""

import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.utils import timezone

from ai_gateway.crypto import decrypt, encrypt

from .errors import MailProviderError, NeedsReconnect

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 (a URL, not a secret)
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]
TIMEOUT = httpx.Timeout(20.0, connect=5.0)


# Kept as names so callers can say `google.GoogleError`; they are the shared mail errors.
GoogleError = MailProviderError


def http_client() -> httpx.Client:
    """One place to build the HTTP client, so tests can swap in a mock transport."""
    return httpx.Client(timeout=TIMEOUT)


def configured() -> bool:
    return bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET)


def new_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


def authorize_url(
    *,
    state: str,
    challenge: str,
    login_hint: str = "",
    scopes: list[str] | None = None,
    redirect_uri: str | None = None,
) -> str:
    """Consent URL. Calendar reuses this with its own scopes and callback."""
    params = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": redirect_uri or settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(scopes or SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{AUTH_URL}?{urlencode(params)}"


def exchange_code(
    code: str,
    verifier: str,
    *,
    scopes: list[str] | None = None,
    redirect_uri: str | None = None,
    refused: str = "Please allow both reading and sending mail to connect Gmail.",
) -> dict:
    data = {
        "code": code,
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
        "redirect_uri": redirect_uri or settings.GOOGLE_OAUTH_REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    try:
        with http_client() as client:
            res = client.post(TOKEN_URL, data=data)
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleError("Google did not answer. Please try again.") from exc
    if res.status_code != 200 or "access_token" not in body:
        raise GoogleError("Google did not allow the connection.")
    if "refresh_token" not in body:
        raise GoogleError("Google did not give offline access. Please try connecting again.")
    granted = set(str(body.get("scope", "")).split())
    if not set(scopes or SCOPES) <= granted:
        raise GoogleError(refused)
    return body


def _store_access(mailbox, token: dict) -> str:
    mailbox.access_token_encrypted = encrypt(token["access_token"])
    mailbox.access_token_expires_at = timezone.now() + timedelta(
        seconds=int(token.get("expires_in", 3600)) - 60
    )
    mailbox.save(update_fields=["access_token_encrypted", "access_token_expires_at", "updated_at"])
    return token["access_token"]


def access_token(mailbox) -> str:
    """A valid access token, refreshed when it is about to expire.

    Works for any model with the same token fields (Mailbox, CalendarAccount).
    """
    label = getattr(mailbox, "service_label", "Gmail")
    if (
        mailbox.access_token_encrypted
        and mailbox.access_token_expires_at
        and mailbox.access_token_expires_at > timezone.now()
    ):
        return decrypt(mailbox.access_token_encrypted)
    data = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
        "refresh_token": decrypt(mailbox.refresh_token_encrypted),
        "grant_type": "refresh_token",
    }
    try:
        with http_client() as client:
            res = client.post(TOKEN_URL, data=data)
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleError("Google did not answer. Please try again.") from exc
    if res.status_code in (400, 401) and body.get("error") == "invalid_grant":
        raise NeedsReconnect(f"{label} access was removed. Please connect it again.")
    if res.status_code != 200 or "access_token" not in body:
        raise GoogleError(f"Could not refresh {label} access.")
    return _store_access(mailbox, body)


def api_get(mailbox, path: str, params: dict | None = None) -> dict:
    token = access_token(mailbox)
    try:
        with http_client() as client:
            res = client.get(
                f"{GMAIL}{path}", params=params, headers={"Authorization": f"Bearer {token}"}
            )
    except httpx.HTTPError as exc:
        raise GoogleError("Gmail did not answer. Please try again.") from exc
    if res.status_code == 401:
        raise NeedsReconnect("Gmail access was removed. Please connect the mailbox again.")
    if res.status_code == 404:
        raise LookupError(path)
    if res.status_code != 200:
        raise GoogleError(f"Gmail answered with an error ({res.status_code}).")
    return res.json()


def send_raw(mailbox, raw: bytes, thread_id: str = "") -> str:
    """Send an RFC 822 message from this mailbox. Returns Gmail's message id."""
    token = access_token(mailbox)
    payload: dict = {"raw": base64.urlsafe_b64encode(raw).decode()}
    if thread_id:
        payload["threadId"] = thread_id
    try:
        with http_client() as client:
            res = client.post(
                f"{GMAIL}/messages/send",
                json=payload,
                headers={"Authorization": f"Bearer {token}"},
            )
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleError("Gmail did not answer. The mail was not sent.") from exc
    if res.status_code == 401:
        raise NeedsReconnect("Gmail access was removed. Please connect the mailbox again.")
    if res.status_code != 200 or not body.get("id"):
        raise GoogleError(f"Gmail refused to send the mail ({res.status_code}).")
    return str(body["id"])[:64]


def profile_email(token: str) -> str:
    try:
        with http_client() as client:
            res = client.get(f"{GMAIL}/profile", headers={"Authorization": f"Bearer {token}"})
        body = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleError("Gmail did not answer. Please try again.") from exc
    if res.status_code != 200 or not body.get("emailAddress"):
        raise GoogleError("Could not read the Gmail address.")
    return str(body["emailAddress"]).lower()


def revoke(refresh_token: str) -> None:
    """Best effort: the user can also remove access in their Google account."""
    try:
        with http_client() as client:
            client.post(REVOKE_URL, data={"token": refresh_token})
    except httpx.HTTPError:
        pass
