"""Tool registry for the Personal Agent.

Every tool declares a risk. `read` tools run right away. Anything else (write, send, spend,
device) only creates an Approval; the tool runs after the user approves it (CLAUDE.md rule 9).
Tools call our own services, never raw SQL, and always for the requesting user's workspace.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ai_gateway.providers import ToolSpec
from memory import services as memory
from memory.models import Note
from tasks.models import Reminder
from workspaces.models import Workspace

READ, WRITE, SEND, SPEND, DEVICE = "read", "write", "send", "spend", "device"


class ToolError(Exception):
    """Bad arguments or a failed tool. The message goes back to the model and the user."""


@dataclass(frozen=True)
class ToolContext:
    workspace: Workspace
    user: object


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    risk: str
    # Returns (clean arguments, one-line summary for the approval card).
    validate: Callable[[dict], tuple[dict, str]]
    execute: Callable[[ToolContext, dict], str]

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name=self.name, description=self.description, parameters=self.parameters)


def _text(args: dict, key: str, limit: int, *, required: bool = True) -> str:
    value = str(args.get(key) or "").strip()
    if required and not value:
        raise ToolError(f"'{key}' is required.")
    if len(value) > limit:
        raise ToolError(f"'{key}' is too long (max {limit} characters).")
    return value


def _obj(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required}


# --- read tools ------------------------------------------------------------------------------


def _search_validate(args: dict) -> tuple[dict, str]:
    query = _text(args, "query", 200)
    return {"query": query}, f"Search the web for “{query}”"


def _search_execute(ctx: ToolContext, args: dict) -> str:
    backend = settings.WEB_SEARCH_BACKEND
    if backend == "mock":
        return f"Mock search results for “{args['query']}”: example.com/1, example.com/2"
    return "Web search is not set up on this server yet, so I cannot look this up."


def _notes_validate(args: dict) -> tuple[dict, str]:
    query = _text(args, "query", 200, required=False)
    return {"query": query}, "Search your notes"


def _notes_execute(ctx: ToolContext, args: dict) -> str:
    notes = memory.search_notes(workspace=ctx.workspace, user=ctx.user, query=args["query"])
    if not notes:
        return "No matching notes."
    return "\n".join(f"- {n.title}: {n.body[:200]}" for n in notes)


def _reminders_validate(args: dict) -> tuple[dict, str]:
    return {}, "List your upcoming reminders"


def _reminders_execute(ctx: ToolContext, args: dict) -> str:
    items = Reminder.objects.for_workspace(ctx.workspace).filter(
        user=ctx.user, status__in=[Reminder.Status.SCHEDULED, Reminder.Status.DUE]
    )[:10]
    if not items:
        return "No upcoming reminders."
    return "\n".join(f"- {r.due_at.isoformat()}: {r.text}" for r in items)


# --- write tools (approval required) ---------------------------------------------------------


def _note_validate(args: dict) -> tuple[dict, str]:
    title = _text(args, "title", 200)
    body = _text(args, "body", 10000, required=False)
    return {"title": title, "body": body}, f"Save a note: “{title}”"


def _note_execute(ctx: ToolContext, args: dict) -> str:
    note = Note.objects.create(workspace=ctx.workspace, user=ctx.user, **args)
    return f"Saved the note “{note.title}”."


def _reminder_validate(args: dict) -> tuple[dict, str]:
    text = _text(args, "text", 300)
    raw = _text(args, "due_at", 40)
    due = parse_datetime(raw)
    if due is None:
        raise ToolError("'due_at' must be an ISO 8601 date and time, e.g. 2026-12-11T09:00+06:00.")
    if timezone.is_naive(due):
        raise ToolError("'due_at' must include a timezone offset, e.g. +06:00.")
    if due <= timezone.now():
        raise ToolError("'due_at' must be in the future.")
    return {"text": text, "due_at": due.isoformat()}, f"Remind you “{text}” at {raw}"


def _reminder_execute(ctx: ToolContext, args: dict) -> str:
    due = datetime.fromisoformat(args["due_at"])
    if due <= timezone.now():
        raise ToolError("That time has already passed.")
    Reminder.objects.create(workspace=ctx.workspace, user=ctx.user, text=args["text"], due_at=due)
    return f"Reminder set for {args['due_at']}."


def _remember_validate(args: dict) -> tuple[dict, str]:
    content = _text(args, "content", 500)
    return {"content": content}, f"Remember: “{content}”"


def _remember_execute(ctx: ToolContext, args: dict) -> str:
    memory.save_memory(workspace=ctx.workspace, user=ctx.user, content=args["content"])
    return "Saved to memory."


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool(
            "web_search",
            "Search the web for current information.",
            _obj({"query": {"type": "string"}}, ["query"]),
            READ,
            _search_validate,
            _search_execute,
        ),
        Tool(
            "search_notes",
            "Search the user's saved notes by keyword.",
            _obj({"query": {"type": "string"}}, []),
            READ,
            _notes_validate,
            _notes_execute,
        ),
        Tool(
            "list_reminders",
            "List the user's upcoming reminders.",
            _obj({}, []),
            READ,
            _reminders_validate,
            _reminders_execute,
        ),
        Tool(
            "save_note",
            "Save a note for the user. Needs the user's approval.",
            _obj({"title": {"type": "string"}, "body": {"type": "string"}}, ["title"]),
            WRITE,
            _note_validate,
            _note_execute,
        ),
        Tool(
            "create_reminder",
            "Create a reminder. due_at is ISO 8601 with timezone. Needs the user's approval.",
            _obj({"text": {"type": "string"}, "due_at": {"type": "string"}}, ["text", "due_at"]),
            WRITE,
            _reminder_validate,
            _reminder_execute,
        ),
        Tool(
            "remember",
            "Save a lasting fact about the user to memory. Needs the user's approval.",
            _obj({"content": {"type": "string"}}, ["content"]),
            WRITE,
            _remember_validate,
            _remember_execute,
        ),
    ]
}


def specs() -> tuple[ToolSpec, ...]:
    return tuple(t.spec for t in TOOLS.values())
