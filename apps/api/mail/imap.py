"""Any other mailbox over IMAP (read) and SMTP (send), signed in with an app password.

Rules:
- TLS only: IMAP on 993 (implicit TLS); SMTP on 465 (implicit TLS) or 587 (STARTTLS). The
  server certificate is verified.
- The user types the host names, so every host is resolved and refused when it points at a
  private, loopback, link-local or reserved address (no requests into our own network).
- The app password is encrypted at rest and never returned by the API.
- Mail is read with BODY.PEEK, so syncing never marks anything as read.
"""

import contextlib
import email
import imaplib
import ipaddress
import smtplib
import socket
import ssl
from datetime import UTC, timedelta
from email.header import decode_header, make_header
from email.message import Message
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from django.conf import settings
from django.utils import timezone

from ai_gateway.crypto import decrypt

from .errors import MailProviderError, NeedsReconnect
from .parse import html_to_text

TIMEOUT = 20
MAX_BODY = 20_000
IMAP_PORTS = {993}
SMTP_PORTS = {465, 587}

# Common providers, so most people only type their address and app password.
KNOWN_HOSTS: dict[str, tuple[str, int, str, int]] = {
    "yahoo.com": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465),
    "ymail.com": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465),
    "aol.com": ("imap.aol.com", 993, "smtp.aol.com", 465),
    "icloud.com": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587),
    "me.com": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587),
    "zoho.com": ("imap.zoho.com", 993, "smtp.zoho.com", 465),
    "zohomail.com": ("imap.zoho.com", 993, "smtp.zoho.com", 465),
    "yandex.com": ("imap.yandex.com", 993, "smtp.yandex.com", 465),
    "gmx.com": ("imap.gmx.com", 993, "mail.gmx.com", 587),
    "mail.com": ("imap.mail.com", 993, "smtp.mail.com", 587),
    "fastmail.com": ("imap.fastmail.com", 993, "smtp.fastmail.com", 465),
}


def configured() -> bool:
    return bool(settings.MAIL_IMAP_ENABLED)


def guess_settings(address: str) -> dict | None:
    domain = address.rsplit("@", 1)[-1].lower()
    known = KNOWN_HOSTS.get(domain)
    if known is None:
        return None
    imap_host, imap_port, smtp_host, smtp_port = known
    return {
        "imap_host": imap_host,
        "imap_port": imap_port,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
    }


def check_host(host: str, port: int, allowed_ports: set[int]) -> None:
    """Refuse ports we do not use and hosts that resolve to non-public addresses."""
    if port not in allowed_ports:
        raise MailProviderError(f"Port {port} is not allowed. Use {sorted(allowed_ports)}.")
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise MailProviderError(f"Could not find the server “{host}”.") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise MailProviderError(f"“{host}” is not a public mail server.")


def imap_client(host: str, port: int) -> imaplib.IMAP4:
    """One place to open IMAP, so tests can swap in a fake server."""
    check_host(host, port, IMAP_PORTS)
    return imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT)


def smtp_client(host: str, port: int) -> smtplib.SMTP:
    check_host(host, port, SMTP_PORTS)
    context = ssl.create_default_context()
    if port == 465:
        return smtplib.SMTP_SSL(host, port, context=context, timeout=TIMEOUT)
    client = smtplib.SMTP(host, port, timeout=TIMEOUT)
    client.starttls(context=context)
    return client


def _login_imap(cfg: dict, password: str) -> imaplib.IMAP4:
    try:
        conn = imap_client(cfg["imap_host"], int(cfg["imap_port"]))
    except (OSError, imaplib.IMAP4.error) as exc:
        raise MailProviderError("Could not reach the IMAP server.") from exc
    try:
        conn.login(cfg["username"], password)
    except imaplib.IMAP4.error as exc:
        _close(conn)
        raise NeedsReconnect(
            "The mail server refused the sign-in. Check the app password."
        ) from exc
    return conn


def _close(conn) -> None:
    with contextlib.suppress(OSError, imaplib.IMAP4.error):
        conn.logout()


def verify(cfg: dict, password: str) -> None:
    """Sign in to IMAP and SMTP once before saving, so a wrong password is caught right away."""
    _close(_login_imap(cfg, password))
    try:
        client = smtp_client(cfg["smtp_host"], int(cfg["smtp_port"]))
    except (OSError, smtplib.SMTPException) as exc:
        raise MailProviderError("Could not reach the SMTP server.") from exc
    try:
        client.login(cfg["username"], password)
    except smtplib.SMTPAuthenticationError as exc:
        raise MailProviderError("The SMTP server refused the sign-in.") from exc
    except smtplib.SMTPException as exc:
        raise MailProviderError("The SMTP server did not accept the sign-in.") from exc
    finally:
        with contextlib.suppress(OSError, smtplib.SMTPException):
            client.quit()


# --- parsing ---------------------------------------------------------------------------------


def _header(msg: Message, name: str) -> str:
    raw = msg.get(name)
    if raw is None:
        return ""
    try:
        return str(make_header(decode_header(str(raw))))
    except (UnicodeError, LookupError, ValueError):
        return str(raw)


def _body(msg: Message) -> str:
    plain, markup = None, None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        payload = part.get_payload(decode=True) or b""
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/plain" and plain is None:
            plain = text
        elif ctype == "text/html" and markup is None:
            markup = text
    if plain is not None:
        return plain.strip()[:MAX_BODY]
    return html_to_text(markup)[:MAX_BODY] if markup else ""


def message_fields(raw: bytes, flags: set[str]) -> dict:
    msg = email.message_from_bytes(raw)
    name, addr = parseaddr(_header(msg, "From"))
    labels = ["INBOX"]
    if "\\Seen" not in flags:
        labels.append("UNREAD")
    if "\\Flagged" in flags:
        labels.append("STARRED")
    try:
        received = parsedate_to_datetime(_header(msg, "Date"))
        if received.tzinfo is None:
            received = received.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        received = timezone.now()
    body = _body(msg)
    return {
        "thread_id": "",
        "rfc_message_id": _header(msg, "Message-ID")[:500],
        "from_name": name[:200],
        "from_email": addr[:320],
        "to": ", ".join(a for _, a in getaddresses([_header(msg, "To")]) if a),
        "cc": ", ".join(a for _, a in getaddresses([_header(msg, "Cc")]) if a),
        "subject": _header(msg, "Subject")[:500],
        "snippet": " ".join(body.split())[:200],
        "body_text": body,
        "received_at": received,
        "labels": labels,
        "is_unread": "UNREAD" in labels,
    }


# --- sync and send ---------------------------------------------------------------------------


def _flags(meta: bytes) -> set[str]:
    text = meta.decode(errors="replace")
    start = text.find("FLAGS (")
    if start < 0:
        return set()
    end = text.find(")", start)
    return set(text[start + 7 : end].split())


def fetch_new(mailbox) -> tuple[list[tuple[str, dict]], str]:
    """New inbox messages since the cursor (`uidvalidity:last_uid`) and the next cursor."""
    cfg = mailbox.server_settings
    conn = _login_imap(cfg, decrypt(mailbox.refresh_token_encrypted))
    try:
        status, _ = conn.select("INBOX", readonly=True)
        if status != "OK":
            raise MailProviderError("Could not open the inbox.")
        validity = str((conn.response("UIDVALIDITY")[1] or [b""])[0], "ascii", "replace")
        last_validity, _, last_uid = mailbox.sync_cursor.partition(":")
        if mailbox.sync_cursor and last_validity == validity and last_uid.isdigit():
            criteria = f"UID {int(last_uid) + 1}:*"
        else:
            since = (timezone.now() - timedelta(days=settings.MAIL_SYNC_DAYS)).strftime("%d-%b-%Y")
            criteria = f"SINCE {since}"
            last_uid = "0"
        status, data = conn.uid("SEARCH", None, criteria)
        if status != "OK":
            raise MailProviderError("Could not search the inbox.")
        uids = [int(u) for u in (data[0] or b"").split() if int(u) > int(last_uid or 0)]
        newest = sorted(uids)[-settings.MAIL_SYNC_MAX :]
        found: list[tuple[str, dict]] = []
        for uid in newest:
            status, parts = conn.uid("FETCH", str(uid), "(FLAGS BODY.PEEK[])")
            if status != "OK":
                continue
            for part in parts:
                if isinstance(part, tuple) and len(part) == 2:
                    found.append((f"{validity}:{uid}", message_fields(part[1], _flags(part[0]))))
        top = max(uids) if uids else int(last_uid or 0)
        return found, f"{validity}:{top}"
    except imaplib.IMAP4.error as exc:
        raise MailProviderError("The mail server answered with an error.") from exc
    except OSError as exc:
        raise MailProviderError("The mail server did not answer. Please try again.") from exc
    finally:
        _close(conn)


def send_raw(mailbox, raw: bytes, thread_id: str = "") -> str:
    cfg = mailbox.server_settings
    try:
        client = smtp_client(cfg["smtp_host"], int(cfg["smtp_port"]))
    except (OSError, smtplib.SMTPException) as exc:
        raise MailProviderError("Could not reach the SMTP server. The mail was not sent.") from exc
    try:
        client.login(cfg["username"], decrypt(mailbox.refresh_token_encrypted))
        msg = email.message_from_bytes(raw)
        client.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise NeedsReconnect(
            "The mail server refused the sign-in. Check the app password."
        ) from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise MailProviderError("The mail server refused to send the mail.") from exc
    finally:
        with contextlib.suppress(OSError, smtplib.SMTPException):
            client.quit()
    return ""


def revoke(secret: str) -> None:
    """Nothing to revoke: the user deletes the app password at their provider if they wish."""


__all__ = ["configured", "fetch_new", "guess_settings", "send_raw", "verify"]
