"""The ONLY local-PC actions an agent may ever request. No shell, no arbitrary paths or URLs."""

from __future__ import annotations

ALLOWED: dict[str, frozenset[str]] = {
    "open_app": frozenset({"notepad", "calculator"}),
    "media": frozenset({"play_pause", "next", "previous", "volume_up", "volume_down", "mute"}),
}


def validate(args: dict) -> dict:
    """Return normalized {action, target} or raise ValueError. Extra keys are rejected."""
    if not isinstance(args, dict) or set(args) != {"action", "target"}:
        raise ValueError("A device action needs exactly an action and a target.")
    action, target = args["action"], args["target"]
    if not isinstance(action, str) or not isinstance(target, str):
        raise ValueError("Invalid device action.")
    if target not in ALLOWED.get(action, frozenset()):
        raise ValueError("That device action is not allowed.")
    return {"action": action, "target": target}
