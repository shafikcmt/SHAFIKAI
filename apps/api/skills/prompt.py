"""Prompt pieces from skills and sample replies. No agent imports here (avoids a cycle)."""

from pgvector.django import CosineDistance

from memory.embeddings import embed
from workspaces.models import Workspace

from .models import SampleReply, Skill

SAMPLE_MAX_DISTANCE = 0.8


def match_skill(workspace: Workspace, text: str) -> Skill | None:
    """The enabled skill whose trigger phrase appears in the message (longest phrase wins)."""
    lowered = text.casefold()
    best: tuple[int, Skill] | None = None
    for skill in Skill.objects.for_workspace(workspace).filter(enabled=True):
        for phrase in skill.triggers:
            p = str(phrase).casefold().strip()
            if p and p in lowered and (best is None or len(p) > best[0]):
                best = (len(p), skill)
    return best[1] if best else None


def skill_lines(skill: Skill) -> list[str]:
    tools = ", ".join(skill.allowed_tools) or "none"
    return [
        f"The user started the skill “{skill.name}”. Follow these steps:",
        skill.steps,
        f"Only these tools are available for this skill: {tools}.",
    ]


def sample_lines(workspace: Workspace, user, query: str, limit: int = 2) -> list[str]:
    if not query.strip():
        return []
    samples = list(
        SampleReply.objects.for_workspace(workspace)
        .filter(user=user)
        .annotate(distance=CosineDistance("embedding", embed(query)))
        .filter(distance__lt=SAMPLE_MAX_DISTANCE)
        .order_by("distance")[:limit]
    )
    if not samples:
        return []
    lines = ["When you write for the user, match their style. Examples they gave:"]
    for s in samples:
        lines.append(f"- Situation: {s.situation}\n  Their reply: {s.reply}")
    return lines
