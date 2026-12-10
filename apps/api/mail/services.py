"""Connect, sync and disconnect mailboxes."""

import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from ai_gateway.crypto import decrypt, encrypt
from audit.services import record
from usage.services import check_count_limit
from workspaces.models import Workspace
from workspaces.services import membership_for

from . import google, imap, microsoft
from .errors import MailProviderError, NeedsReconnect
from .models import Mailbox, MailMessage
from .parse import message_fields

SESSION_KEY = "mail_connect"
# Providers connected through an OAuth consent screen.
PROVIDERS = {Mailbox.Provider.GMAIL: google, Mailbox.Provider.OUTLOOK: microsoft}
LABELS = {Mailbox.Provider.GMAIL: "Gmail", Mailbox.Provider.OUTLOOK: "Outlook"}
ALL_CLIENTS = {**PROVIDERS, Mailbox.Provider.IMAP: imap}


def client_for(provider: str):
    """The provider module with the shared `configured`, `send_raw` and `revoke` calls."""
    return ALL_CLIENTS[provider]


STATE_TTL = 600  # seconds the user has to finish Google's consent screen


class ConnectError(Exception):
    """Shown to the user on the Mail page."""


def mailboxes_for(workspace: Workspace, user):
    return Mailbox.objects.for_workspace(workspace).filter(user=user)


# --- connect ---------------------------------------------------------------------------------


def start_connect(request, workspace: Workspace, provider: str = Mailbox.Provider.GMAIL) -> str:
    client = PROVIDERS.get(provider)
    if client is None:
        raise ConnectError("This mail provider is not supported.")
    if not client.configured():
        raise ConnectError(f"{LABELS[provider]} is not set up on this server yet.")
    check_count_limit(
        workspace,
        field="max_mailboxes",
        current=mailboxes_for(workspace, request.user).count(),
        label="mailboxes",
    )
    verifier, challenge = google.new_pkce()
    state = secrets.token_urlsafe(32)
    # State and PKCE verifier live in the user's session, so the callback only works in the
    # same browser session that started it (CSRF protection for the OAuth flow).
    request.session[SESSION_KEY] = {
        "state": state,
        "verifier": verifier,
        "workspace_id": str(workspace.pk),
        "provider": provider,
        "created": int(time.time()),
    }
    return client.authorize_url(state=state, challenge=challenge, login_hint=request.user.email)


def finish_connect(request, *, provider: str, state: str, code: str) -> Mailbox:
    pending = request.session.pop(SESSION_KEY, None)
    if (
        not pending
        or pending.get("provider") != provider
        or not state
        or not secrets.compare_digest(str(pending.get("state", "")), state)
        or time.time() - int(pending.get("created", 0)) > STATE_TTL
    ):
        raise ConnectError("This connection link has expired. Please try again.")
    membership = membership_for(request.user, pending["workspace_id"])
    if membership is None:
        raise ConnectError("You are no longer a member of that workspace.")
    workspace = membership.workspace
    client = PROVIDERS[provider]
    token = client.exchange_code(code, pending["verifier"])
    email = client.profile_email(token["access_token"])
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        existing = mailboxes_for(workspace, request.user).filter(provider=provider, email=email)
        if not existing.exists():
            check_count_limit(
                workspace,
                field="max_mailboxes",
                current=mailboxes_for(workspace, request.user).count(),
                label="mailboxes",
            )
        mailbox, _ = Mailbox.objects.update_or_create(
            workspace=workspace,
            user=request.user,
            provider=provider,
            email=email,
            defaults={
                "refresh_token_encrypted": encrypt(token["refresh_token"]),
                "access_token_encrypted": encrypt(token["access_token"]),
                "access_token_expires_at": timezone.now()
                + timedelta(seconds=int(token.get("expires_in", 3600)) - 60),
                "scopes": str(token.get("scope", ""))[:500],
                "status": Mailbox.Status.ACTIVE,
                "last_error": "",
            },
        )
    record("mail.mailbox.connected", request=request, workspace=workspace, mailbox=str(mailbox.pk))
    return mailbox


def disconnect(mailbox: Mailbox, *, request=None) -> None:
    """Revoke access at Google and delete everything synced from this mailbox."""
    refresh = decrypt(mailbox.refresh_token_encrypted)
    workspace, pk = mailbox.workspace, str(mailbox.pk)
    provider = mailbox.provider
    mailbox.delete()  # CASCADE removes the synced messages
    ALL_CLIENTS[provider].revoke(refresh)
    record("mail.mailbox.disconnected", request=request, workspace=workspace, mailbox=pk)


# --- IMAP (app password) --------------------------------------------------------------------


def connect_imap(
    request, workspace: Workspace, *, email: str, password: str, server: dict
) -> Mailbox:
    """Check the sign-in on both servers, then save the mailbox with the password encrypted."""
    if not imap.configured():
        raise ConnectError("Other mail is turned off on this server.")
    email = email.strip().lower()
    cfg = {**(imap.guess_settings(email) or {}), **{k: v for k, v in server.items() if v}}
    if not cfg.get("imap_host") or not cfg.get("smtp_host"):
        raise ConnectError("Enter the IMAP and SMTP server names from your mail provider.")
    cfg.setdefault("imap_port", 993)
    cfg.setdefault("smtp_port", 465)
    cfg["username"] = str(server.get("username") or email)
    cfg = {
        "imap_host": str(cfg["imap_host"]).strip().lower(),
        "imap_port": int(cfg["imap_port"]),
        "smtp_host": str(cfg["smtp_host"]).strip().lower(),
        "smtp_port": int(cfg["smtp_port"]),
        "username": cfg["username"].strip(),
    }
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        if (
            not mailboxes_for(workspace, request.user)
            .filter(provider=Mailbox.Provider.IMAP, email=email)
            .exists()
        ):
            check_count_limit(
                workspace,
                field="max_mailboxes",
                current=mailboxes_for(workspace, request.user).count(),
                label="mailboxes",
            )
    imap.verify(cfg, password)  # network: outside the transaction
    mailbox, _ = Mailbox.objects.update_or_create(
        workspace=workspace,
        user=request.user,
        provider=Mailbox.Provider.IMAP,
        email=email,
        defaults={
            "refresh_token_encrypted": encrypt(password),
            "server_settings": cfg,
            "status": Mailbox.Status.ACTIVE,
            "last_error": "",
            "sync_cursor": "",
        },
    )
    record(
        "mail.mailbox.connected",
        request=request,
        workspace=workspace,
        mailbox=str(mailbox.pk),
        provider="imap",
    )
    return mailbox


# --- sync ------------------------------------------------------------------------------------


def _store(mailbox: Mailbox, provider_id: str, fields: dict) -> bool:
    try:
        with transaction.atomic():
            MailMessage.objects.create(
                workspace_id=mailbox.workspace_id,
                mailbox=mailbox,
                provider_id=provider_id[:255],
                **fields,
            )
    except IntegrityError:
        return False  # already synced
    return True


def _fetch(mailbox: Mailbox, ids: list[str]) -> int:
    known = set(
        MailMessage.objects.filter(mailbox=mailbox, provider_id__in=ids).values_list(
            "provider_id", flat=True
        )
    )
    added = 0
    for mid in ids:
        if mid in known:
            continue
        try:
            msg = google.api_get(mailbox, f"/messages/{mid}", {"format": "full"})
        except LookupError:
            continue  # deleted between list and fetch
        added += _store(mailbox, str(msg["id"]), message_fields(msg))
    return added


def _full_sync(mailbox: Mailbox) -> int:
    listing = google.api_get(
        mailbox,
        "/messages",
        {
            "labelIds": "INBOX",
            "q": f"newer_than:{settings.MAIL_SYNC_DAYS}d",
            "maxResults": settings.MAIL_SYNC_MAX,
        },
    )
    ids = [m["id"] for m in listing.get("messages") or []]
    added = _fetch(mailbox, ids)
    mailbox.history_id = str(google.api_get(mailbox, "/profile").get("historyId", ""))[:32]
    return added


def _incremental(mailbox: Mailbox) -> int:
    ids: list[str] = []
    params = {
        "startHistoryId": mailbox.history_id,
        "historyTypes": "messageAdded",
        "labelId": "INBOX",
    }
    latest = mailbox.history_id
    for _ in range(5):  # at most 5 pages per run; the next run continues
        page = google.api_get(mailbox, "/history", params)
        latest = str(page.get("historyId", latest))
        for item in page.get("history") or []:
            ids += [m["message"]["id"] for m in item.get("messagesAdded") or []]
        if not page.get("nextPageToken"):
            break
        params = {**params, "pageToken": page["nextPageToken"]}
    added = _fetch(mailbox, list(dict.fromkeys(ids))[: settings.MAIL_SYNC_MAX])
    mailbox.history_id = latest[:32]
    return added


def _gmail_sync(mailbox: Mailbox) -> int:
    if mailbox.history_id:
        try:
            return _incremental(mailbox)
        except LookupError:  # history too old: start again
            pass
    return _full_sync(mailbox)


# --- Outlook (Microsoft Graph delta query) ---------------------------------------------------


def _outlook_first_link() -> tuple[str, dict]:
    since = (timezone.now() - timedelta(days=settings.MAIL_SYNC_DAYS)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    return "/me/mailFolders/inbox/messages/delta", {
        "$select": "id,receivedDateTime",
        "$filter": f"receivedDateTime ge {since}",
    }


def _outlook_sync(mailbox: Mailbox) -> int:
    """Walk the inbox delta. The delta (or next) link is the cursor for the next run."""
    if mailbox.sync_cursor:
        url, params = mailbox.sync_cursor, None
    else:
        url, params = _outlook_first_link()
    ids: list[str] = []
    for _ in range(5):  # at most 5 pages per run; the saved link continues next time
        try:
            page = microsoft.api_get(mailbox, url, params)
        except LookupError:
            if not mailbox.sync_cursor:
                raise
            mailbox.sync_cursor = ""  # link expired: start again
            url, params = _outlook_first_link()
            page = microsoft.api_get(mailbox, url, params)
        params = None
        ids += [m["id"] for m in page.get("value") or [] if "@removed" not in m and m.get("id")]
        if page.get("@odata.deltaLink"):
            mailbox.sync_cursor = page["@odata.deltaLink"]
            break
        url = page.get("@odata.nextLink") or ""
        mailbox.sync_cursor = url
        if not url:
            break
    ids = list(dict.fromkeys(ids))
    known = set(
        MailMessage.objects.filter(mailbox=mailbox, provider_id__in=ids).values_list(
            "provider_id", flat=True
        )
    )
    added = 0
    for mid in [i for i in ids if i not in known][: settings.MAIL_SYNC_MAX]:
        try:
            msg = microsoft.api_get(mailbox, f"/me/messages/{mid}", {"$select": microsoft.SELECT})
        except LookupError:
            continue  # deleted between delta and fetch
        added += _store(mailbox, mid, microsoft.message_fields(msg))
    return added


def _imap_sync(mailbox: Mailbox) -> int:
    found, cursor = imap.fetch_new(mailbox)
    added = sum(_store(mailbox, pid, fields) for pid, fields in found)
    mailbox.sync_cursor = cursor
    return added


SYNCERS = {
    Mailbox.Provider.GMAIL: _gmail_sync,
    Mailbox.Provider.OUTLOOK: _outlook_sync,
    Mailbox.Provider.IMAP: _imap_sync,
}


def sync_mailbox(mailbox: Mailbox) -> int:
    """Fetch new inbox mail. Returns how many messages were added."""
    try:
        added = SYNCERS[mailbox.provider](mailbox)
    except NeedsReconnect as exc:
        mailbox.status, mailbox.last_error = Mailbox.Status.NEEDS_RECONNECT, str(exc)[:200]
        mailbox.save(update_fields=["status", "last_error", "updated_at"])
        return 0
    except (MailProviderError, LookupError) as exc:
        # A LookupError carries a URL, not a user message.
        message = str(exc) if isinstance(exc, MailProviderError) else "The inbox could not be read."
        mailbox.last_error = message[:200]
        mailbox.save(update_fields=["last_error", "updated_at"])
        return 0
    # Keep only recent mail: less stored personal data, same usefulness for a daily assistant.
    cutoff = timezone.now() - timedelta(days=settings.MAIL_KEEP_DAYS)
    MailMessage.objects.filter(mailbox=mailbox, received_at__lt=cutoff).delete()
    mailbox.last_synced_at = timezone.now()
    mailbox.last_error = ""
    mailbox.save(
        update_fields=["history_id", "sync_cursor", "last_synced_at", "last_error", "updated_at"]
    )
    return added


def sync_all() -> int:
    total = 0
    for mailbox in Mailbox.objects.filter(status=Mailbox.Status.ACTIVE):
        total += sync_mailbox(mailbox)
    return total
