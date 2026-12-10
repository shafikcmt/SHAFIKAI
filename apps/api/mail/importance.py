"""Which mail looks important, and why. Simple rules, no AI call, so it is free and instant.

The reason is shown to the user next to the mail, so the flag is never a mystery.
"""

from django.db.models import Q

# Words that usually mean someone needs an answer or money is involved (English and Bangla).
KEYWORDS = (
    "urgent",
    "asap",
    "deadline",
    "action required",
    "overdue",
    "invoice",
    "payment",
    "জরুরি",
    "জরুরী",
    "পেমেন্ট",
    "বকেয়া",
)


def reason(labels: list[str], subject: str) -> str:
    """A short, user-facing reason, or "" when the mail does not look important."""
    if "STARRED" in labels:
        return "You starred it"
    if "IMPORTANT" in labels:
        return "Gmail marked it important"
    lowered = subject.lower()
    for word in KEYWORDS:
        if word in lowered:
            return f"Subject mentions “{word}”"
    return ""


def important_q() -> Q:
    """The same rules as `reason`, as a database filter."""
    q = Q(labels__contains=["STARRED"]) | Q(labels__contains=["IMPORTANT"])
    for word in KEYWORDS:
        q |= Q(subject__icontains=word)
    return q
