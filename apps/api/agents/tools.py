"""Tool registry. Every tool declares a risk; only `read` and `propose` run without approval."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.utils.dateparse import parse_datetime

from ai_gateway.search import web_search as _web_search
from memory import services as memory
from memory.models import MemoryStatus
from tasks.models import Note, Reminder

from . import device_actions

READ = "read"
PROPOSE = "propose"  # stages data for the user to accept; nothing durable is written
WRITE = "write"
SEND = "send"
SPEND = "spend"
DEVICE = "device"

AUTO_RUN_RISKS = {READ, PROPOSE}


@dataclass(frozen=True)
class Tool:
    name: str
    risk: str
    description: str
    handler: Callable[..., dict]
    validate: Callable[[dict], dict] | None = None

    @property
    def needs_approval(self) -> bool:
        return self.risk not in AUTO_RUN_RISKS


def _web(workspace, user, args):
    return {"results": _web_search(str(args.get("query", "")))}


def _memory_search(workspace, user, args):
    items = memory.search(workspace, str(args.get("query", "")), k=3)
    return {"memories": [m.content for m in items]}


def _memory_propose(workspace, user, args):
    item = memory.add_memory(
        workspace, str(args.get("content", ""))[:2000], status=MemoryStatus.PROPOSED, source="agent"
    )
    return {"proposed_memory_id": str(item.id)}


def _note_search(workspace, user, args):
    q = str(args.get("query", ""))
    notes = Note.objects.filter(workspace=workspace, title__icontains=q)[:5]
    return {"notes": [{"title": n.title, "body": n.body} for n in notes]}


def _note_create(workspace, user, args):
    note = Note.objects.create(
        workspace=workspace, title=str(args.get("title", ""))[:200], body=str(args.get("body", ""))
    )
    return {"note_id": str(note.id)}


def _reminder_create(workspace, user, args):
    due = parse_datetime(str(args["due_at"])) if args.get("due_at") else None
    r = Reminder.objects.create(
        workspace=workspace, user=user, text=str(args.get("text", ""))[:500], due_at=due
    )
    return {"reminder_id": str(r.id)}


def _device_action(workspace, user, args):
    # Device actions run on the user's PC only, after a local approval. Never on the server.
    raise RuntimeError("device actions are executed by the desktop client")


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool("web_search", READ, "Search the web for current information.", _web),
        Tool("memory_search", READ, "Look up saved memories.", _memory_search),
        Tool("note_search", READ, "Search the user's notes by title.", _note_search),
        Tool(
            "memory_propose", PROPOSE, "Suggest a memory; the user must accept it.", _memory_propose
        ),
        Tool("note_create", WRITE, "Create a note (needs approval).", _note_create),
        Tool(
            "device_action",
            DEVICE,
            "Open an allowlisted app or send a media key on the user's PC (approved on the PC).",
            _device_action,
            validate=device_actions.validate,
        ),
        Tool("reminder_create", WRITE, "Create a reminder (needs approval).", _reminder_create),
    ]
}
