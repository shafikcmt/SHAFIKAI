from django.utils import timezone

from .models import Note, Reminder


def build_digest(persona) -> str:
    ws = persona.workspace
    due = Reminder.objects.filter(workspace=ws, done=False).order_by("due_at", "created_at")[:10]
    notes = Note.objects.filter(workspace=ws)[:3]
    greet = "শুভ সকাল" if persona.language == "bn" else "Good morning"
    lines = [f"{greet} — {persona.name} here. {timezone.now():%Y-%m-%d}"]
    lines.append("Reminders:" if due else "No open reminders.")
    lines += [f"- {r.text}" for r in due]
    if notes:
        lines.append("Recent notes:")
        lines += [f"- {n.title}" for n in notes]
    return "\n".join(lines)
