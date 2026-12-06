"""Handles one Telegram update. Same agent, same plan limits, same approval gate as the web app."""

from __future__ import annotations

from django.conf import settings

from agents.models import RunStatus
from agents.services import run_agent
from ai_gateway.router import RoutingError, resolve
from audit.services import record
from conversations.models import Conversation
from usage.services import LimitExceeded, usage_summary
from workspaces.models import Membership, Role

from . import linking, telegram
from .models import TelegramLink

HELP = (
    "Link your account: open the web app -> Channels -> Generate code, then send /link CODE here.\n"
    "Commands: /status (usage), /unlink, /help. Any other message goes to your agent."
)
WRITE_ROLES = {Role.OWNER, Role.ADMIN, Role.MEMBER}


def _reply(chat_id: int, text: str) -> None:
    telegram.send_message(chat_id, text)


def handle_update(update: dict) -> None:
    msg = update.get("message")
    if not msg or "text" not in msg:
        return  # ignore edits, media, callbacks, etc.
    chat = msg.get("chat", {})
    sender = msg.get("from", {})
    if chat.get("type") != "private" or sender.get("is_bot") or "id" not in sender:
        return  # private chats only: never answer in groups
    chat_id, user_id, text = (
        chat["id"],
        sender["id"],
        msg["text"].strip()[: settings.TELEGRAM_MAX_INPUT_CHARS],
    )
    link = (
        TelegramLink.objects.select_related("workspace", "user")
        .filter(telegram_user_id=user_id)
        .first()
    )
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()  # "/link@my_bot"

    if cmd in {"/start", "/link"} and arg.strip():
        try:
            new = linking.redeem(
                arg, telegram_user_id=user_id, chat_id=chat_id, username=sender.get("username", "")
            )
        except linking.LinkError as exc:
            return _reply(chat_id, str(exc))
        record("telegram.linked", actor=new.user, workspace=new.workspace)
        return _reply(chat_id, f"Linked to workspace “{new.workspace.name}”. Say hello!")
    if cmd in {"/start", "/help"} or (cmd == "/link" and not arg):
        return _reply(chat_id, HELP)
    if link is None:
        return _reply(chat_id, "This Telegram account is not linked yet.\n" + HELP)
    if cmd == "/unlink":
        record("telegram.unlinked", actor=link.user, workspace=link.workspace)
        link.delete()
        return _reply(chat_id, "Unlinked. Your messages will no longer reach the agent.")
    if cmd == "/status":
        s = usage_summary(link.workspace)
        return _reply(
            chat_id,
            f"Plan: {s['plan']}\nToday: {s['daily_messages']['used']}/{s['daily_messages']['limit']} "
            f"messages, {s['daily_tokens']['used']}/{s['daily_tokens']['limit']} tokens",
        )
    if text.startswith("/"):
        return _reply(chat_id, HELP)
    _chat_with_agent(link, text)


def _chat_with_agent(link: TelegramLink, text: str) -> None:
    ws, user = link.workspace, link.user
    role = Membership.objects.filter(workspace=ws, user=user).values_list("role", flat=True).first()
    if role not in WRITE_ROLES:
        return _reply(link.chat_id, "Your role in this workspace is read-only.")
    if link.conversation_id is None:
        link.conversation = Conversation.objects.create(
            workspace=ws, created_by=user, title="Telegram"
        )
        link.save(update_fields=["conversation"])
    try:
        run = run_agent(
            workspace=ws,
            user=user,
            conversation=link.conversation,
            content=text,
            route=resolve(ws, None),
        )
    except LimitExceeded as exc:
        return _reply(link.chat_id, str(exc))  # same plan limits as the web app
    except RoutingError as exc:
        return _reply(link.chat_id, str(exc))
    reply = run.conversation.messages.filter(role="assistant").last().content
    if run.status == RunStatus.WAITING_APPROVAL:
        reply += (
            "\n\nOpen the web app to approve or reject this action."  # approvals stay in the app
        )
    _reply(link.chat_id, reply)
