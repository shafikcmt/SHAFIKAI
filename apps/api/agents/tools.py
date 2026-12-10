"""Tool registry for the Personal Agent.

Every tool declares a risk. `read` tools run right away. Anything else (write, send, spend,
device) only creates an Approval; the tool runs after the user approves it (CLAUDE.md rule 9).
Tools call our own services, never raw SQL, and always for the requesting user's workspace.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ai_gateway.providers import ToolSpec
from calendars import services as calendar
from knowledge import services as knowledge
from memory import services as memory
from memory.models import Note
from search import backends as web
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
    try:
        results = web.search(args["query"], workspace_id=ctx.workspace.pk)
    except web.SearchError as exc:
        return str(exc)
    return web.format_results(results)


def _notes_validate(args: dict) -> tuple[dict, str]:
    query = _text(args, "query", 200, required=False)
    return {"query": query}, "Search your notes"


def _notes_execute(ctx: ToolContext, args: dict) -> str:
    notes = memory.search_notes(workspace=ctx.workspace, user=ctx.user, query=args["query"])
    if not notes:
        return "No matching notes."
    return "\n".join(f"- {n.title}: {n.body[:200]}" for n in notes)


def _knowledge_validate(args: dict) -> tuple[dict, str]:
    query = _text(args, "query", 200)
    return {"query": query}, f"Search your documents for “{query}”"


def _knowledge_execute(ctx: ToolContext, args: dict) -> str:
    chunks = knowledge.search(workspace=ctx.workspace, query=args["query"])
    if not chunks:
        return "Nothing relevant was found in the uploaded documents."
    return "\n\n".join(f"[{c.document.title}]\n{c.text[:1200]}" for c in chunks)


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


def _events_validate(args: dict) -> tuple[dict, str]:
    try:
        days = int(args.get("days") or 7)
    except (TypeError, ValueError) as exc:
        raise ToolError("'days' must be a number from 1 to 14.") from exc
    days = max(1, min(days, 14))
    return {"days": days}, f"Read your calendar for the next {days} days"


def _events_execute(ctx: ToolContext, args: dict) -> str:
    events, problems = calendar.upcoming(ctx.workspace, ctx.user, days=args["days"])
    if not events:
        lines = ["No events in that period." if not problems else "Could not read the calendar."]
    else:
        lines = [
            f"- {e.start}{' (all day)' if e.all_day else f' to {e.end}'}: {e.title}"
            + (f" @ {e.location}" if e.location else "")
            for e in events
        ]
    return "\n".join(lines + [f"Note: {p}" for p in problems])


def _event_validate(args: dict) -> tuple[dict, str]:
    title = _text(args, "title", 300)
    try:
        start = calendar.parse_when(_text(args, "start", 40), "start")
        end = calendar.parse_when(_text(args, "end", 40), "end")
    except calendar.CalendarError as exc:
        raise ToolError(str(exc)) from exc
    if end <= start:
        raise ToolError("The event must end after it starts.")
    if start <= timezone.now():
        raise ToolError("The event must start in the future.")
    location = _text(args, "location", 300, required=False)
    clean = {
        "title": title,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "location": location,
    }
    return clean, f"Add “{title}” to your calendar, {start.isoformat()} to {end.isoformat()}"


def _event_execute(ctx: ToolContext, args: dict) -> str:
    try:
        account = calendar.first_account(ctx.workspace, ctx.user)
        event = calendar.create_event(
            account,
            title=args["title"],
            start=datetime.fromisoformat(args["start"]),
            end=datetime.fromisoformat(args["end"]),
            location=args.get("location", ""),
        )
    except calendar.CalendarError as exc:
        raise ToolError(str(exc)) from exc
    return f"Added “{event.title}” to {account.email}."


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
            "search_knowledge",
            "Search the workspace's uploaded documents (PDF, Word, Excel, text).",
            _obj({"query": {"type": "string"}}, ["query"]),
            READ,
            _knowledge_validate,
            _knowledge_execute,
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
            "list_events",
            "List the user's calendar events for the next `days` days (1-14).",
            _obj({"days": {"type": "integer"}}, []),
            READ,
            _events_validate,
            _events_execute,
        ),
        Tool(
            "create_event",
            "Add an event to the user's calendar. start/end are ISO 8601 with timezone. "
            "Needs the user's approval.",
            _obj(
                {
                    "title": {"type": "string"},
                    "start": {"type": "string"},
                    "end": {"type": "string"},
                    "location": {"type": "string"},
                },
                ["title", "start", "end"],
            ),
            WRITE,
            _event_validate,
            _event_execute,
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


def specs(names: frozenset[str] | None = None) -> tuple[ToolSpec, ...]:
    """All tool specs, or only the named ones (a skill's allowed tools)."""
    return tuple(t.spec for t in TOOLS.values() if names is None or t.name in names)
