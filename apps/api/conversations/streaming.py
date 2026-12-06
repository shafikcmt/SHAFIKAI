"""Run one chat turn through ai_gateway: reserve -> stream -> settle (even on cancel/error)."""

from __future__ import annotations

import json
from collections.abc import Iterator

from django.conf import settings

from ai_gateway import services as gateway
from ai_gateway.base import CompletionRequest
from ai_gateway.router import Route
from usage.models import UsageReservation
from usage.services import settle

from .models import Conversation, Message


def sse(event: str, data: dict) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


def run_turn(
    *,
    conversation: Conversation,
    user,
    route: Route,
    prompt: str,
    reservation: UsageReservation | None,
) -> Iterator[bytes]:
    workspace = conversation.workspace
    request = CompletionRequest(
        model=route.spec.id, prompt=prompt, max_tokens=settings.AI_MAX_OUTPUT_TOKENS
    )
    parts: list[str] = []
    in_tokens = estimate_tokens(prompt)
    out_tokens = 0
    status = "cancelled"  # stays this if the client disconnects mid-stream (GeneratorExit)
    try:
        yield sse("start", {"model": route.spec.id, "provider": route.spec.provider})
        for chunk in gateway.stream(route, request):
            if chunk.final:
                in_tokens, out_tokens = chunk.input_tokens, chunk.output_tokens
                continue
            parts.append(chunk.text)
            yield sse("delta", {"text": chunk.text})
        status = "complete"
    except GeneratorExit:
        raise
    except Exception:
        status = "error"
        yield sse("error", {"detail": "The model call failed. Please try again."})
    finally:
        text = "".join(parts)
        if status != "complete":
            out_tokens = out_tokens or (estimate_tokens(text) if text else 0)
        msg = Message.objects.create(
            conversation=conversation,
            role="assistant",
            content=text,
            status=status,
            provider=route.spec.provider,
            model=route.spec.id,
        )
        settle(
            reservation,
            workspace=workspace,
            user=user,
            conversation_id=conversation.id,
            provider=route.spec.provider,
            model=route.spec.id,
            key_source=route.key_source,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            status="ok" if status == "complete" else status,
        )
        conversation.save(update_fields=["updated_at"])
    if status == "complete":
        yield sse(
            "done",
            {"message_id": str(msg.id), "input_tokens": in_tokens, "output_tokens": out_tokens},
        )
