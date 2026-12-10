"""Turn a Gmail API message (format=full) into plain fields. No network here."""

import base64
import html
import re
from datetime import UTC, datetime
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser

MAX_BODY = 20_000


class _Text(HTMLParser):
    SKIP = {"script", "style", "head"}
    BREAK = {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    parser = _Text()
    parser.feed(markup)
    text = html.unescape("".join(parser.parts))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _decode(data: str) -> str:
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    return raw.decode("utf-8", errors="replace")


def _find(part: dict, mime: str) -> str | None:
    if part.get("mimeType") == mime and (part.get("body") or {}).get("data"):
        return _decode(part["body"]["data"])
    for child in part.get("parts") or []:
        found = _find(child, mime)
        if found is not None:
            return found
    return None


def body_text(payload: dict) -> str:
    plain = _find(payload, "text/plain")
    if plain is not None:
        return plain.strip()[:MAX_BODY]
    markup = _find(payload, "text/html")
    return html_to_text(markup)[:MAX_BODY] if markup else ""


def message_fields(msg: dict) -> dict:
    payload = msg.get("payload") or {}
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers") or []}
    name, addr = parseaddr(headers.get("from", ""))
    labels = list(msg.get("labelIds") or [])
    ms = int(msg.get("internalDate") or 0)
    return {
        "thread_id": msg.get("threadId", "")[:64],
        "rfc_message_id": headers.get("message-id", "")[:500],
        "from_name": name[:200],
        "from_email": addr[:320],
        "to": ", ".join(a for _, a in getaddresses([headers.get("to", "")]) if a),
        "cc": ", ".join(a for _, a in getaddresses([headers.get("cc", "")]) if a),
        "subject": headers.get("subject", "")[:500],
        "snippet": html.unescape(msg.get("snippet", ""))[:500],
        "body_text": body_text(payload),
        "received_at": datetime.fromtimestamp(ms / 1000, tz=UTC),
        "labels": labels,
        "is_unread": "UNREAD" in labels,
    }
