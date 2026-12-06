import json


def parse_sse(raw: bytes) -> list[tuple[str, dict]]:
    events = []
    for block in raw.decode().strip().split("\n\n"):
        if not block:
            continue
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def set_free_limits(**limits):
    """Plan entitlements live in the DB (billing.Plan); tests tune the free plan row."""
    from billing.models import Plan

    Plan.objects.filter(code="free").update(**limits)
